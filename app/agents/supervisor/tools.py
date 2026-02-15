from typing import Dict, Any, List, Optional, Type
from abc import abstractmethod
import logging

from pydantic import BaseModel, Field
from langchain.tools import BaseTool

from ..base.agent import BaseAgent, AgentResult
from ..base.tools import BaseAgentTool
from ...infrastructure.persistence.knowledge_graph.neo4j_service import Neo4jService


logger = logging.getLogger(__name__)


# ============== Input Schemas ==============

class DocSynthesizerInput(BaseModel):
    """Input schema for DocSynthesizer agent tool."""
    task_description: str = Field(description="Description of the documentation task")
    doc_types: List[str] = Field(default=["readme"], description="Types: readme, api, architecture")
    focus_areas: Optional[List[str]] = Field(default=None, description="Specific files/areas to focus on")


class ChangelogComposerInput(BaseModel):
    """Input schema for ChangelogComposer agent tool."""
    version: Optional[str] = Field(default=None, description="Version number for changelog entry")
    format_style: str = Field(default="keepachangelog", description="Format: keepachangelog, conventional")
    include_breaking_changes: bool = Field(default=True)


class FinishInput(BaseModel):
    """Input schema for finish tool."""
    summary: str = Field(description="Summary of work completed")
    final_output: str = Field(description="Final aggregated documentation output")


# ============== Base Agent Tool Wrapper ==============

class AgentAsTool(BaseAgentTool):
    """
    Base class for wrapping agents as supervisor tools.
    
    Each agent tool:
    - Receives repository_id to query KG as needed
    - Executes the wrapped agent
    - Returns result to supervisor
    """
    
    def __init__(
        self,
        agent: BaseAgent,
        tool_name: str,
        tool_description: str,
        input_schema: Type[BaseModel],
        knowledge_graph: Optional[Neo4jService] = None
    ):
        self.agent = agent
        self._input_schema = input_schema
        self.knowledge_graph = knowledge_graph
        
        super().__init__(
            tool_name=tool_name,
            tool_description=tool_description,
            category="agent"
        )
    
    def _get_args_schema(self) -> Type[BaseModel]:
        return self._input_schema
    
    @abstractmethod
    async def execute(self, **kwargs) -> Dict[str, Any]:
        pass
    
    def _format_result(self, result: AgentResult) -> Dict[str, Any]:
        """Format agent result for supervisor."""
        return {
            "status": result.status,
            "content": result.content,
            "error": result.error_message,
            "summary": result.content[:200] + "..." if len(result.content) > 200 else result.content
        }


# ============== DocSynthesizer Tool ==============

class DocSynthesizerTool(AgentAsTool):
    """DocSynthesizer agent as a tool. Queries KG internally for context."""
    
    def __init__(self, agent: BaseAgent, knowledge_graph: Optional[Neo4jService] = None):
        super().__init__(
            agent=agent,
            tool_name="doc_synthesizer",
            tool_description="""Generate documentation (README, API docs, architecture).
The agent will query the knowledge graph for code structure and context.
Use when you need to create or update documentation.""",
            input_schema=DocSynthesizerInput,
            knowledge_graph=knowledge_graph
        )
    
    async def execute(
        self,
        task_description: str,
        doc_types: List[str] = None,
        focus_areas: Optional[List[str]] = None,
        # Passed from state
        repository_id: Optional[str] = None,
        task_id: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """Execute DocSynthesizer - it will query KG for what it needs."""
        logger.info(f"DocSynthesizerTool: Executing for repo '{repository_id}'")
        
        try:
            result = await self.agent.execute(
                task_description=task_description,
                doc_types=doc_types or ["readme"],
                focus_areas=focus_areas,
                repository_id=repository_id,
                task_id=task_id
            )
            return self._format_result(result)
        except Exception as e:
            logger.error(f"DocSynthesizerTool failed: {e}")
            return {"status": "failed", "content": "", "error": str(e)}


# ============== ChangelogComposer Tool ==============

class ChangelogComposerTool(AgentAsTool):
    """ChangelogComposer agent as a tool. Queries KG for file changes."""
    
    def __init__(self, agent: BaseAgent, knowledge_graph: Optional[Neo4jService] = None):
        super().__init__(
            agent=agent,
            tool_name="changelog_composer",
            tool_description="""Generate or update CHANGELOG from file changes.
The agent will query the knowledge graph for changed files and their impact.
Use when you need to document changes in a changelog.""",
            input_schema=ChangelogComposerInput,
            knowledge_graph=knowledge_graph
        )
    
    async def execute(
        self,
        version: Optional[str] = None,
        format_style: str = "keepachangelog",
        include_breaking_changes: bool = True,
        # Passed from state
        repository_id: Optional[str] = None,
        task_id: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """Execute ChangelogComposer - it will query KG for changes."""
        logger.info(f"ChangelogComposerTool: Executing for repo '{repository_id}'")
        
        try:
            result = await self.agent.execute(
                version=version,
                format_style=format_style,
                include_breaking_changes=include_breaking_changes,
                repository_id=repository_id,
                task_id=task_id
            )
            return self._format_result(result)
        except Exception as e:
            logger.error(f"ChangelogComposerTool failed: {e}")
            return {"status": "failed", "content": "", "error": str(e)}


# ============== Finish Tool ==============

class FinishTool(BaseAgentTool):
    """Signal workflow completion."""
    
    def __init__(self):
        super().__init__(
            tool_name="finish",
            tool_description="Signal that documentation is complete. Call when all required docs are generated.",
            category="control"
        )
    
    def _get_args_schema(self) -> Type[BaseModel]:
        return FinishInput
    
    async def execute(self, summary: str, final_output: str, **kwargs) -> Dict[str, Any]:
        logger.info("FinishTool: Workflow complete")
        return {"status": "complete", "summary": summary, "final_output": final_output}


# ============== Factory ==============

class SupervisorToolFactory:
    """Factory for creating supervisor tools."""
    
    @staticmethod
    def create_all_tools(
        doc_synthesizer_agent: Optional[BaseAgent] = None,
        changelog_composer_agent: Optional[BaseAgent] = None,
        knowledge_graph: Optional[Neo4jService] = None
    ) -> List[BaseAgentTool]:
        tools = []
        
        if doc_synthesizer_agent:
            tools.append(DocSynthesizerTool(doc_synthesizer_agent, knowledge_graph))
        
        if changelog_composer_agent:
            tools.append(ChangelogComposerTool(changelog_composer_agent, knowledge_graph))
        
        tools.append(FinishTool())
        return tools