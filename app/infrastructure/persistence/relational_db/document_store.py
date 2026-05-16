from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional, Dict, Any, List

from .database_service import DatabaseService
from .repository_store import RepositoryStore


class DocumentStore:
    @staticmethod
    def save_generated_document(
        repository_id: str,
        doc_type: str,
        output_format: str,
        file_path: Optional[str] = None,
        content_hash: Optional[str] = None,
        commit_sha: Optional[str] = None,
        storage_url: Optional[str] = None,
        generation_started_at: Optional[str] = None,
        generation_completed_at: Optional[str] = None,
        content: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Record a generated document row in `generated_documents`."""
        resolved_repository_id = RepositoryStore.resolve_repository_id(repository_id)
        if not resolved_repository_id:
            return None

        now_iso = datetime.now(timezone.utc).isoformat()
        payload: Dict[str, Any] = {
            "repository_id": resolved_repository_id,
            "doc_type": doc_type,
            "output_format": output_format,
            "file_path": file_path,
            "commit_sha": commit_sha,
            "content_hash": content_hash,
            "storage_url": storage_url,
            "generation_started_at": generation_started_at,
            "generation_completed_at": generation_completed_at or now_iso,
            "content": content,
            "metadata": metadata,
        }

        # Drop None values for cleaner inserts.
        payload = {k: v for k, v in payload.items() if v is not None}

        response = DatabaseService.table("generated_documents").insert(payload).execute()
        if getattr(response, "data", None) and len(response.data) > 0:
            return response.data[0]
        return None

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
    def save_project_document(
        project_id: str,
        doc_type: str,
        output_format: str,
        content_hash: Optional[str] = None,
        storage_url: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        generation_started_at: Optional[str] = None,
        generation_completed_at: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Record a project-scoped generated document. repository_id is NULL."""
        now_iso = datetime.now(timezone.utc).isoformat()
        payload: Dict[str, Any] = {
            "project_id": project_id,
            "doc_type": doc_type,
            "output_format": output_format,
            "content_hash": content_hash,
            "storage_url": storage_url,
            "metadata": metadata,
            "generation_started_at": generation_started_at,
            "generation_completed_at": generation_completed_at or now_iso,
        }

        # Drop None values for cleaner inserts.
        payload = {k: v for k, v in payload.items() if v is not None}

        response = DatabaseService.table("generated_documents").insert(payload).execute()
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
        """
        query = (
            DatabaseService.table("generated_documents")
            .select("*")
            .eq("project_id", project_id)
            .filter("repository_id", "is", "null")
            .eq("doc_type", doc_type)
            .order("generated_at", desc=True)
            .limit(1)
        )

        response = query.execute()
        if getattr(response, "data", None) and len(response.data) > 0:
            return response.data[0]
        return None

