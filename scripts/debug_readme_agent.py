"""
Debug script to test README agent with real KG and LLM.
Tests the markdown_references flow.

Usage:
    python debug_readme_agent.py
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
    """Run the README agent with real KG and LLM."""
    
    # Import after setting up logging
    from app.agents.DocSynthesizer.readmeAgent.readme_agent import ReadmeAgent
    from app.infrastructure.knowledge_graph.neo4j import Neo4jKG
    from app.infrastructure.persistence.relational_db.repository_store import RepositoryStore
    from app.config.settings import get_settings
    
    repo_id = REPO_DATA["full_name"]
    task_id = "debug-test-001"
    
    logger.info("=" * 80)
    logger.info("DEBUG: Testing README Agent")
    logger.info(f"Repository: {repo_id}")
    logger.info(f"Repository ID: {REPO_DATA['id']}")
    logger.info("=" * 80)
    
    # Step 1: Fetch repository configuration from DB
    logger.info("\n--- Step 1: Fetching repository config from DB ---")
    try:
        db_config = RepositoryStore.get_repository_config(REPO_DATA['id'])
        logger.info(f"DB Config keys: {list(db_config.keys())}")
        logger.info(f"README config: {db_config.get('readme', {})}")
        
        # Check for custom_markdowns in the config
        readme_config = db_config.get('readme', {})
        custom_markdowns = readme_config.get('custom_markdowns', [])
        logger.info(f"Custom markdowns from DB: {custom_markdowns}")
    except Exception as e:
        logger.error(f"Failed to fetch DB config: {e}")
        db_config = {}
        custom_markdowns = []
    
    # Step 2: Build markdown_references from custom_markdowns
    logger.info("\n--- Step 2: Building markdown_references ---")
    markdown_references = []
    
    # If custom_markdowns is empty, simulate what the LLM would suggest
    if not custom_markdowns:
        logger.info("No custom_markdowns in DB, simulating LLM suggestions...")
        custom_markdowns = [
            {
                "path": "docs/ARCHITECTURE.md",
                "title": "Architecture",
                "description": "System architecture and design decisions",
                "sections": ["title_description", "architecture", "project_structure"]
            },
            {
                "path": "docs/CONTRIBUTING.md",
                "title": "Contributing Guide",
                "description": "Guidelines for contributors",
                "sections": ["title_description", "development", "testing", "contributing"]
            }
        ]
    
    for md in custom_markdowns:
        if isinstance(md, dict):
            markdown_references.append({
                "file_path": md.get("path", ""),
                "title": md.get("title", ""),
                "description": md.get("description", ""),
                "sections": md.get("sections", [])
            })
    
    logger.info(f"Built {len(markdown_references)} markdown references:")
    for ref in markdown_references:
        logger.info(f"  - {ref['file_path']}: {ref['title']}")
    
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
            "relevant_sections": ["title_description", "architecture", "project_structure"],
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
    
    # Step 4: Initialize README agent
    logger.info("\n--- Step 4: Initializing README Agent ---")
    try:
        # Get LLM from settings
        from app.infrastructure.llm.provider import get_chat_model
        llm = get_chat_model()
        logger.info(f"LLM created: {type(llm).__name__}")
        
        # Initialize the agent with proper parameters
        readme_agent = ReadmeAgent(
            llm=llm,
            knowledge_graph=kg,
        )
        logger.info(f"README Agent initialized successfully")
        
        # Check the initial state - use create_initial_state properly
        initial_state = readme_agent.create_initial_state(
            repository_id=repo_id,
            task_id=task_id,
            config=readme_config,
            retrieved_context=retrieved_context,
            repository_context=repository_context,
            markdown_references=markdown_references,  # THIS IS THE KEY PARAMETER WE'RE TESTING
        )
        
        logger.info(f"\nInitial state keys: {list(initial_state.keys())}")
        state_markdown_refs = initial_state.get("markdown_references", [])
        logger.info(f"markdown_references in initial state: {len(state_markdown_refs)} items")
        for ref in state_markdown_refs:
            logger.info(f"  - {ref.get('file_path')}: {ref.get('title')}")
        
    except Exception as e:
        logger.error(f"Failed to initialize README agent: {e}", exc_info=True)
        return 1
    
    # Step 5: Execute README generation
    logger.info("\n--- Step 5: Executing README Agent ---")
    try:
        result = await readme_agent.execute(initial_state=initial_state)
        
        logger.info("\n" + "=" * 80)
        logger.info("README GENERATION COMPLETE")
        logger.info("=" * 80)
        
        # Check the result
        content = result.content if hasattr(result, "content") else str(result)
        metadata = result.metadata if hasattr(result, "metadata") else {}
        
        logger.info(f"\nGenerated README length: {len(content)} characters")
        logger.info(f"Metadata keys: {list(metadata.keys())}")
        
        # Check if markdown_references were used
        readme_outputs = metadata.get("readme_outputs", [])
        logger.info(f"\nGenerated {len(readme_outputs)} markdown files:")
        for output in readme_outputs:
            file_path = output.get("file_path", "")
            title = output.get("title", "")
            content_len = len(output.get("content", ""))
            logger.info(f"  - {file_path}: {title} ({content_len} chars)")
        
        # Show a preview of the README
        logger.info("\n--- README Preview (first 1000 chars) ---")
        logger.info(content[:1000])
        logger.info("...")
        
        # Show the end of the README (where Additional Documentation section should be)
        logger.info("\n--- README End (last 500 chars) ---")
        logger.info(content[-500:])
        logger.info("...")
        
        # Check for references to other markdown files
        if markdown_references:
            logger.info("\n--- Checking for cross-references in README ---")
            for ref in markdown_references:
                file_path = ref['file_path']
                if file_path in content:
                    logger.info(f"✓ Found reference to: {file_path}")
                else:
                    logger.warning(f"✗ Missing reference to: {file_path}")
                    
            # Check for "Additional Documentation" or "Documentation" section
            if "Additional Documentation" in content or "## Documentation" in content or "## 📚 Documentation" in content:
                logger.info("✓ Found Additional Documentation section")
            else:
                logger.warning("✗ Missing 'Additional Documentation' section header")
        
        logger.info("\n" + "=" * 80)
        logger.info("DEBUG TEST COMPLETE")
        logger.info("=" * 80)
        
        return 0
        
    except Exception as e:
        logger.error(f"Failed to execute README agent: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
