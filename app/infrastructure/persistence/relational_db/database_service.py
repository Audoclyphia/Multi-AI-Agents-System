import os
from supabase import create_client, Client
from dotenv import load_dotenv

load_dotenv()


class DatabaseService:
    _instance: Client = None

    @classmethod
    def get_client(cls) -> Client:
        if cls._instance is None:
            url = os.getenv("SUPABASE_POSTGRES_PROJECT_URL")
            # Prefer service role key for backend tasks if present, else fallback to anon key
            key = os.getenv("SUPABASE_SERVICE_ROLE_KEY") or os.getenv("SUPABASE_ANON_KEY")
            cls._instance = create_client(url, key)
        return cls._instance

    @classmethod
    def execute_query(cls, query: str, params: dict = None):
        client = cls.get_client()
        return client.postgrest.rpc(query, params or {}).execute()

    @classmethod
    def table(cls, table_name: str):
        client = cls.get_client()
        return client.table(table_name)
