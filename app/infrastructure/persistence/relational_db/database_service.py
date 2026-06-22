import os
from supabase import create_client, Client
from dotenv import load_dotenv

load_dotenv()


class DatabaseService:
    """
    Shared singleton provider for the Supabase (PostgREST) client.
    
    Security note: If SUPABASE_SERVICE_ROLE_KEY is provided, all operations
    bypass Row-Level Security (RLS). This is intended for cross-repository
    backend administrative queries. If only SUPABASE_ANON_KEY is available,
    operations are subject to the project's RLS policies and might fail if
    reading/writing protected tables.
    """
    _instance: Client = None

    @classmethod
    def get_client(cls) -> Client:
        if cls._instance is None:
            url = os.getenv("SUPABASE_POSTGRES_PROJECT_URL")
            service_role_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
            anon_key = os.getenv("SUPABASE_ANON_KEY")

            url = url.strip() if url else None
            service_role_key = service_role_key.strip() if service_role_key else None
            anon_key = anon_key.strip() if anon_key else None

            if not url:
                raise ValueError(
                    "Missing required Supabase configuration: "
                    "SUPABASE_POSTGRES_PROJECT_URL must be set."
                )

            # Prefer service role key for backend tasks if present, else fallback to anon key
            key = service_role_key or anon_key
            if not key:
                raise ValueError(
                    "Missing required Supabase configuration: set either "
                    "SUPABASE_SERVICE_ROLE_KEY or SUPABASE_ANON_KEY."
                )
            from supabase.client import ClientOptions
            options = ClientOptions(postgrest_client_timeout=15.0, storage_client_timeout=15.0)
            cls._instance = create_client(url, key, options=options)
        return cls._instance

    @classmethod
    def execute_query(cls, query: str, params: dict = None):
        client = cls.get_client()
        return client.postgrest.rpc(query, params or {}).execute()

    @classmethod
    def table(cls, table_name: str):
        client = cls.get_client()
        return client.table(table_name)
