from __future__ import annotations

from typing import Optional, Dict, Any, List

from .database_service import DatabaseService
from .repository_store import RepositoryStore


class DocumentStore:
    @staticmethod
    def get_generated_documents(
        repository_id: str,
        doc_type: Optional[str] = None,
        output_format: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """Fetch generated documents by repository with optional filters."""
        resolved_repository_id = RepositoryStore.resolve_repository_id(repository_id)
        if not resolved_repository_id:
            return []

        query = (
            DatabaseService.table("generated_documents")
            .select("*")
            .eq("repository_id", resolved_repository_id)
            .order("generated_at", desc=True)
            .limit(limit)
        )
        if doc_type:
            query = query.eq("doc_type", doc_type)
        if output_format:
            query = query.eq("output_format", output_format)

        response = query.execute()
        return response.data if getattr(response, "data", None) else []

    @staticmethod
    def get_latest_generated_document(
        repository_id: str,
        doc_type: str,
        file_path: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Fetch the latest generated document row for a type/path."""
        resolved_repository_id = RepositoryStore.resolve_repository_id(repository_id)
        if not resolved_repository_id:
            return None

        query = (
            DatabaseService.table("generated_documents")
            .select("*")
            .eq("repository_id", resolved_repository_id)
            .eq("doc_type", doc_type)
            .order("generated_at", desc=True)
            .limit(1)
        )
        if file_path:
            query = query.eq("file_path", file_path)

        response = query.execute()
        if getattr(response, "data", None) and len(response.data) > 0:
            return response.data[0]
        return None

    @staticmethod
    def get_latest_project_document(
        project_id: str,
        doc_type: str,
    ) -> Optional[Dict[str, Any]]:
        """
        Fetch the latest project-scoped document for debounce checks and
        snapshot retrieval. Returns None if not found.
        
        This method looks for documents stored against the main repository
        of the project (where is_main=True) with file_path='PROJECT_README.md'
        to distinguish project-level READMEs from repo-level READMEs.
        """
        repos_response = (
            DatabaseService.table("repositories")
            .select("id")
            .eq("project_id", project_id)
            .eq("is_main", True)
            .execute()
        )
        
        repo_data = getattr(repos_response, "data", [])
        if not repo_data:
            return None
            
        repo_id = repo_data[0]["id"]
        
        # Query for project README specifically by file_path
        query = (
            DatabaseService.table("generated_documents")
            .select("*")
            .eq("repository_id", repo_id)
            .eq("doc_type", doc_type)
            .eq("file_path", "PROJECT_README.md")
            .order("generated_at", desc=True)
            .limit(1)
        )

        response = query.execute()
        if getattr(response, "data", None) and len(response.data) > 0:
            return response.data[0]
        return None

