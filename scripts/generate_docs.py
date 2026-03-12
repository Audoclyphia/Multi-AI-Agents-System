"""Standalone script to generate API documentation using the ApiDocumentationAgent."""

import asyncio
import sys
import os
from dotenv import load_dotenv

load_dotenv()

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.infrastructure.knowledge_graph.neo4j import Neo4jKG
from app.infrastructure.llm.provider import get_chat_model
from app.agents.DocSynthesizer.apiAgent.api_agent import ApiDocumentationAgent


async def main():
    # Initialize KG and LLM
    kg = Neo4jKG()
    llm = get_chat_model(provider="openrouter", model="xiaomi/mimo-v2-flash")

    # Create agent
    agent = ApiDocumentationAgent(llm=llm, knowledge_graph=kg)

    # Run the full workflow - queries KG and generates docs for all endpoints
    result = await agent.document_endpoint(
        endpoint="",  # Empty - will query all endpoints from KG
        repository="kg-repository",
        output_format="openapi_yaml"
    )

    print("\n--- Generated Documentation ---")
    print(result)


if __name__ == "__main__":
    asyncio.run(main())
