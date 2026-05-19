import sys
import logging
from typing import List
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, SystemMessage, HumanMessage
from langchain_core.outputs import ChatResult, ChatGeneration

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

_CHARS_PER_TOKEN = 4

def _enforce_context_budget(messages: List[BaseMessage], max_tokens: int) -> List[BaseMessage]:
    budget = max_tokens * _CHARS_PER_TOKEN
    total = sum(len(str(m.content)) for m in messages)
    if total <= budget:
        return messages
    
    system_msgs = [m for m in messages if isinstance(m, SystemMessage)]
    history = [m for m in messages if not isinstance(m, SystemMessage)]
    
    system_size = sum(len(str(m.content)) for m in system_msgs)
    allowed = budget - system_size
    
    # Drop oldest messages first
    while history and sum(len(str(m.content)) for m in history) > allowed:
        history.pop(0)
    
    logger.warning("Context budget exceeded - truncated %d messages", len(messages) - len(system_msgs) - len(history))
    return system_msgs + history

class ContextBudgetedLLM(BaseChatModel):
    wrapped: BaseChatModel
    max_input_tokens: int

    @property
    def _llm_type(self) -> str:
        return f"budgeted-{self.wrapped._llm_type}"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        messages = _enforce_context_budget(messages, self.max_input_tokens)
        return self.wrapped._generate(messages, stop=stop, run_manager=run_manager, **kwargs)

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs):
        messages = _enforce_context_budget(messages, self.max_input_tokens)
        return await self.wrapped._agenerate(messages, stop=stop, run_manager=run_manager, **kwargs)

# Let's mock a simple BaseChatModel
class MockLLM(BaseChatModel):
    @property
    def _llm_type(self) -> str:
        return "mock"
    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        # returns the count of messages received
        return ChatResult(generations=[ChatGeneration(message=HumanMessage(content=str(len(messages))))])

mock = MockLLM()
budgeted = ContextBudgetedLLM(wrapped=mock, max_input_tokens=10) # 40 chars limit

msgs = [
    SystemMessage(content="system_prompt"), # 13 chars
    HumanMessage(content="msg1_very_long_content_here_abc"), # 31 chars
    HumanMessage(content="msg2_very_long_content_here_xyz"), # 31 chars
]

res = budgeted.invoke(msgs)
print("Result message count:", res.content)
