import asyncio
import os
import logging
from dotenv import load_dotenv

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("test_supabase_live")

# Load environment variables from the specific env file path
env_path = r"i:\Audoclyphia\envs\multiagents.env"
logger.info(f"Loading environment variables from: {env_path}")
load_dotenv(dotenv_path=env_path)

from app.infrastructure.persistence.supabase_memory_store import SupabaseMemoryStore

async def main():
    # Load DATABASE_URL directly from the environment
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        logger.error("DATABASE_URL environment variable is not set!")
        return
        
    logger.info(f"Using DATABASE_URL: {database_url}")
    logger.info("Initializing SupabaseMemoryStore...")
    # Instantiate the store
    store = SupabaseMemoryStore(database_url)

    # Perform table migrations / index setup
    logger.info("Executing SupabaseMemoryStore.setup()...")
    await store.setup()

    # Define a unique mock namespace and key
    namespace = ("audoclyphia", "proj-live-test", "repo-live-test", "episodic")
    key = "mock-feedback-key-1"
    value = {
        "content": "Live test entry verifying memory integration with Supabase",
        "timestamp": "2026-06-07T21:35:00Z",
        "verifier": "Antigravity Agent",
        "status": "success"
    }

    logger.info(f"Writing mock memory entry to namespace: {namespace}, key: {key}...")
    await store.put(namespace, key, value)

    logger.info("Entry written successfully! Reading it back to verify...")
    item = await store.get(namespace, key)
    
    if item and item.value == value:
        logger.info("Successfully read back the expected mock entry from Supabase!")
        print("\n" + "="*80)
        print(" SUCCESS: Memory is fully linked and working with your live Supabase database!")
        print("="*80)
        print("A test entry has been written to the public.memory_store table.")
        print("You can verify this in your Supabase SQL editor by running:")
        print("  SELECT * FROM public.memory_store WHERE key = 'mock-feedback-key-1';")
        print("="*80 + "\n")
    else:
        logger.error("Failed to read back the written entry or value mismatch.")

if __name__ == "__main__":
    asyncio.run(main())
