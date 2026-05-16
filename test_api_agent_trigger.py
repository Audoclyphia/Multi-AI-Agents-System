import sys
import os
import asyncio
from typing import List

# Add the project root to sys.path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.agents.DocSynthesizer.apiAgent.api_agent import ApiDocumentationAgent
from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
from app.agents.DocSynthesizer.apiAgent.state import EndpointData
from app.agents.DocSynthesizer.apiAgent.tools import KnowledgeGraphTool

# Mock KnowledgeGraphTool to simulate stale KG returning the deleted endpoint
class MockKGTool(KnowledgeGraphTool):
    def __init__(self):
        pass
    def get_endpoints_data(self, limit: int = 25) -> List[EndpointData]:
        return [
            EndpointData(
                uri="mock_uri",
                endpoint="/old/endpoint",
                summary="Old endpoint",
                codeSnippets="",
                method="GET"
            )
        ]
    def get_kg(self):
        return None

async def run_test():
    existing_yaml = """openapi: 3.0.3
info:
  title: API Documentation
  version: 1.0.0
paths:
  /old/endpoint:
    get:
      summary: Old endpoint
"""

    api_agent = ApiDocumentationAgent(llm=None, knowledge_graph=None)
    doc_synth = DocSynthesizerAgent(llm=None, sub_agents={"api": api_agent})

    # Override the kg_tool inside the agent's tool registry after initialization
    # Wait, api_agent uses _initialize_tools() internally?
    # Yes, it is registered in _tool_registry. 
    # Let's mock it inside _get_run_config by subclassing or just overriding it.
    api_agent._tool_registry = {
        "kg_tool": MockKGTool(),
        "doc_generator": api_agent._tool_registry.get("doc_generator"),
        "formatter": api_agent._tool_registry.get("formatter"),
        "yaml_tool": api_agent._tool_registry.get("yaml_tool"),
    }

    state = {
        "repository_id": "repo://test-org/test-repo",
        "task_id": "test-task",
        "user_id": "test-user",
        "agent_configs": {
            "api": {
                "endpoint": "/old/endpoint",
                "output_format": "openapi_yaml",
                "endpoint_operations": [
                    {
                        "operation": "delete",
                        "endpoint": "/old/endpoint",
                        "method": "GET"
                    }
                ]
            }
        },
        "existing_docs": {
            "api_documentation.yaml": existing_yaml
        }
    }

    print("Invoking doc_synthesizer _invoke_api for DELETE...")
    
    # We must ensure tools are overridden
    api_agent._initialize_tools = lambda: list(api_agent._tool_registry.values())

    result = await doc_synth._invoke_api(api_agent, state)
    content = result.get("content", "")
    
    print("\n--- Resulting Content ---")
    print(content)
    
    if "/old/endpoint" in content:
        print("\n[!] BUG STILL PRESENT: /old/endpoint was NOT deleted. It was re-added!")
    else:
        print("\n[+] SUCCESS! BUG FIXED: /old/endpoint was deleted successfully.")

if __name__ == "__main__":
    asyncio.run(run_test())
