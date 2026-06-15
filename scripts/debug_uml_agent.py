"""
Debug script to test UML Diagram Agent with real KG and LLM.
Tests the diagram generation flow to identify context pollution issues.

Usage:
    python debug_uml_agent.py
"""

import asyncio
import logging
import sys
from typing import Any, Dict

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Repository data from the user
REPO_DATA = {
    "idx": 14,
    "id": "dadc22ff-9dbc-43c0-a470-f1dc676bef04",
    "project_id": "f751a6c7-21b6-46fb-a558-25c8c7a51638",
    "installation_id": 139668269,
    "github_repo_id": 1179156605,
    "full_name": "AbanobEssam19/Test_Shape_Manager",
    "status": "indexed",
    "default_branch": "main",
    "is_private": True,
    "last_synced_at": None,
    "created_at": "2026-06-11 17:49:31.13402",
    "updated_at": "2026-06-15 14:32:42.614937",
    "is_supported": True,
    "is_main": True
}

async def main():
    """Run the UML Diagram Agent with real KG and LLM."""
    
    # Import after setting up logging
    from app.agents.DocSynthesizer.UMLDiagramAgent.uml_agent import UMLDiagramAgent
    from app.infrastructure.knowledge_graph.neo4j import Neo4jKG
    from app.infrastructure.persistence.relational_db.repository_store import RepositoryStore
    from app.config.settings import get_settings
    
    repo_id = REPO_DATA["full_name"]
    task_id = "debug-uml-test-001"
    
    logger.info("=" * 80)
    logger.info("DEBUG: Testing UML Diagram Agent")
    logger.info(f"Repository: {repo_id}")
    logger.info(f"Repository ID: {REPO_DATA['id']}")
    logger.info("=" * 80)
    
    # Step 1: Fetch repository configuration from DB
    logger.info("\n--- Step 1: Fetching repository config from DB ---")
    try:
        db_config = RepositoryStore.get_repository_config(REPO_DATA['id'])
        logger.info(f"DB Config keys: {list(db_config.keys())}")
        logger.info(f"Diagrams config: {db_config.get('diagrams', {})}")
        
        diagrams_config = db_config.get('diagrams', {})
    except Exception as e:
        logger.error(f"Failed to fetch DB config: {e}")
        db_config = {}
        diagrams_config = {}
    
    # Step 2: Build diagram configuration
    logger.info("\n--- Step 2: Building diagram configuration ---")
    if not diagrams_config:
        logger.info("No diagram config in DB, using default architecture diagram...")
        from app.agents.DocSynthesizer.UMLDiagramAgent.state import DiagramType
        diagrams_config = {
            "diagrams": {
                "architecture_overview": {
                    "type": DiagramType.ARCHITECTURE,
                    "title": "Architecture Overview",
                    "description": "High-level architecture of the repository",
                    "include_in_readme": True,
                    "include_legend": True,
                    "scope": "whole repository",
                }
            }
        }
    
    logger.info(f"Diagram specs: {list(diagrams_config.get('diagrams', {}).keys())}")
    
    # Step 3: Fetch context from KG
    logger.info("\n--- Step 3: Fetching context from Knowledge Graph ---")
    try:
        kg = Neo4jKG(repo_id)
        from app.infrastructure.knowledge_graph import queries as kg_queries
        
        # Fetch repository overview
        overview_rows = await kg.execute_query(
            kg_queries.repository_overview(), 
            {"repo_id": repo_id}
        )
        logger.info(f"Fetched overview: {len(overview_rows)} rows")
        
        if overview_rows:
            overview = dict(overview_rows[0])
            logger.info(f"Repository: {overview.get('name')}")
            logger.info(f"Languages: {overview.get('languages')}")
            logger.info(f"Dependencies: {overview.get('deps')}")
        
        # Build retrieved_context
        retrieved_context = [{
            "source": "get_repository_overview",
            "query": "get_repository_overview(repo_id)",
            "data": str(overview_rows),
            "relevant_sections": [],
        }]
        
        # Build repository_context
        repository_context = {
            "name": overview.get("name", repo_id.split("/")[-1]) if overview_rows else repo_id.split("/")[-1],
            "language": overview.get("languages", ["Python"])[0] if overview_rows and overview.get("languages") else "Python",
            "tech_stack": overview.get("deps", []) if overview_rows else [],
            "full_name": repo_id,
            "project_id": REPO_DATA["project_id"],
            "is_main": REPO_DATA["is_main"]
        }
        
    except Exception as e:
        logger.error(f"Failed to fetch KG context: {e}", exc_info=True)
        retrieved_context = []
        repository_context = {
            "name": repo_id.split("/")[-1],
            "language": "Python",
            "tech_stack": [],
            "full_name": repo_id,
            "project_id": REPO_DATA["project_id"],
            "is_main": REPO_DATA["is_main"]
        }
    
    # Step 4: Initialize UML Diagram agent
    logger.info("\n--- Step 4: Initializing UML Diagram Agent ---")
    try:
        # Get LLM from settings
        from app.infrastructure.llm.provider import get_chat_model
        llm = get_chat_model()
        logger.info(f"LLM created: {type(llm).__name__}")
        
        # Initialize the agent with proper parameters
        uml_agent = UMLDiagramAgent(
            llm=llm,
            knowledge_graph=kg,
        )
        logger.info(f"UML Diagram Agent initialized successfully")
        
        # Check the initial state
        initial_state = uml_agent.create_initial_state(
            repository_id=repo_id,
            task_id=task_id,
            config=diagrams_config,
            retrieved_context=retrieved_context,
            repository_context=repository_context,
        )
        
        logger.info(f"\nInitial state keys: {list(initial_state.keys())}")
        logger.info(f"Diagrams to generate: {list(diagrams_config.get('diagrams', {}).keys())}")
        
    except Exception as e:
        logger.error(f"Failed to initialize UML Diagram agent: {e}", exc_info=True)
        return 1
    
    # Step 5: Execute UML Diagram generation
    logger.info("\n--- Step 5: Executing UML Diagram Agent ---")
    logger.info("WATCH FOR CONTEXT POLLUTION:")
    logger.info("  - Check if prompts mention 'get_repository_overview', 'batch:', 'type_specific:' as entities")
    logger.info("  - Check if diagrams include system tools as components")
    logger.info("=" * 80)
    
    try:
        result = await uml_agent.execute(initial_state=initial_state)
        
        logger.info("\n" + "=" * 80)
        logger.info("UML DIAGRAM GENERATION COMPLETE")
        logger.info("=" * 80)
        
        # Check the result
        content = result.content if hasattr(result, "content") else str(result)
        metadata = result.metadata if hasattr(result, "metadata") else {}
        
        logger.info(f"\nGenerated diagrams: {metadata.get('diagrams_generated', [])}")
        logger.info(f"Metadata keys: {list(metadata.keys())}")
        
        # Parse the diagram content
        import json
        try:
            diagrams = json.loads(content)
            logger.info(f"\nDiagram keys in result: {list(diagrams.keys())}")
            
            for diagram_key, diagram_code in diagrams.items():
                logger.info(f"\n--- Diagram: {diagram_key} ---")
                logger.info(f"Length: {len(diagram_code)} characters")
                logger.info("\n--- Preview (first 1000 chars) ---")
                logger.info(diagram_code[:1000])
                logger.info("...")
                
                # Check for system tool names in the diagram
                system_indicators = [
                    "get_repository_overview",
                    "get_cluster_summaries",
                    "batch:",
                    "type_specific:",
                    "cypher_query",
                    "added_nodes",
                    "modified_nodes",
                    "deleted_nodes",
                ]
                
                found_indicators = [ind for ind in system_indicators if ind in diagram_code]
                if found_indicators:
                    logger.error("\n!!! CONTEXT POLLUTION DETECTED !!!")
                    logger.error(f"Found system tool references in diagram: {found_indicators}")
                    logger.error("The LLM is diagramming the documentation system instead of the user's code!")
                else:
                    logger.info("\n✓ No obvious system tool pollution detected in diagram")
                
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse diagram JSON: {e}")
        
        # Check intermediate steps for context issues
        logger.info("\n--- Analyzing Intermediate Steps ---")
        intermediate_steps = metadata.get("intermediate_steps", [])
        logger.info(f"Total intermediate steps: {len(intermediate_steps)}")
        
        # Look for messages to the LLM
        for i, step in enumerate(intermediate_steps[:10]):  # Check first 10 steps
            if hasattr(step, "content"):
                step_content = str(step.content)
                logger.info(f"\nStep {i+1} type: {type(step).__name__}")
                logger.info(f"Content preview: {step_content[:300]}...")
                
                # Check for system indicators in messages
                system_indicators = [
                    "get_repository_overview",
                    "batch:",
                    "type_specific:",
                ]
                found = [ind for ind in system_indicators if ind in step_content]
                if found:
                    logger.warning(f"  ⚠ Found system indicators in step {i+1}: {found}")
        
        # Check context chunks
        logger.info("\n--- Analyzing Retrieved Context ---")
        context_chunks = metadata.get("context_chunks_data", [])
        logger.info(f"Total context chunks: {len(context_chunks)}")
        
        for i, chunk in enumerate(context_chunks):
            source = chunk.get("source", "unknown")
            query = chunk.get("query", "")
            logger.info(f"\nChunk {i+1}:")
            logger.info(f"  Source: {source}")
            logger.info(f"  Query: {query}")
            
            # Check if these internal names are being exposed to the LLM
            if "batch:" in query or "type_specific:" in query:
                logger.warning(f"  ⚠ Internal query label detected: {query}")
                logger.warning("  This should be humanized before showing to LLM!")
        
        logger.info("\n" + "=" * 80)
        logger.info("DEBUG TEST COMPLETE")
        logger.info("=" * 80)
        
        return 0
        
    except Exception as e:
        logger.error(f"Failed to execute UML Diagram agent: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
