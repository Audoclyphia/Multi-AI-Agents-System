from __future__ import annotations

import os
from typing import TYPE_CHECKING, Any

from dotenv import load_dotenv

if TYPE_CHECKING:
    from supabase import Client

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
    _instance: Any = None

    @classmethod
    def get_client(cls) -> Any:
        if cls._instance is None:
            try:
                from supabase import create_client
            except ImportError as exc:
                raise ImportError(
                    "The 'supabase' package is required for DatabaseService. "
                    "Install project dependencies with: pip install -r requirements.txt"
                ) from exc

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
