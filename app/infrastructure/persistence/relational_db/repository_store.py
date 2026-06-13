from __future__ import annotations
import json

from copy import deepcopy
from datetime import datetime, timezone
from typing import Optional, Dict, Any
from .database_service import DatabaseService


def _default_documentation_config() -> Dict[str, Any]:
    """Return the default documentation configuration for a repository."""
    return {
        "readme": {
            "audience": "developers",
            "goal": "get_started_fast",
            "verbosity": "standard",
            "tone": "neutral",
            "include_badges": True,
            "sections": [
                "title_description",
                "project_overview",
                "features",
                "requirements",
                "installation",
                "quickstart",
                "usage",
            ],
            "custom_markdowns": [],
        },
        "uml": None,
        "comments": {
            "comment_style": "auto",
            "verbosity": "standard",
            "comment_public_only": False,
        },
        "changelog": {
            "format_style": "keepachangelog",
            "version": "Unreleased",
        },
        "api": {
            "output_format": "openapi_yaml",
        },
        "user_prompt": "",
    }


class RepositoryStore:
    @staticmethod
    def resolve_repository_id(repository_id: str) -> Optional[str]:
        """Resolve `repo://owner/name` or `owner/name` to repository UUID."""
        repo_name = repository_id.removeprefix("repo://")

        # Already looks like a UUID.
        if "/" not in repo_name:
            return repository_id

        repo_res = (
            DatabaseService.table("repositories")
            .select("id")
            .eq("full_name", repo_name)
            .execute()
        )
        if getattr(repo_res, "data", None) and len(repo_res.data) > 0:
            return repo_res.data[0]["id"]
        return None

    @staticmethod
    def _normalize_config(config: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        """Merge user config over defaults and keep required lifecycle keys."""
        normalized = deepcopy(_default_documentation_config())
        if isinstance(config, dict):
            for key, value in config.items():
                if key in ("readme", "comments", "changelog", "api") and isinstance(value, dict):
                    normalized[key].update(value)
                else:
                    normalized[key] = value
        return normalized

    @staticmethod
    def get_repository_config(repository_id: str) -> Dict[str, Any]:
        """
        Fetch the documentation config for a given repository.
        Accepts either the UUID from the DB or the full name (e.g. AbanobEssam19/Test_LMS).
        Returns a default config if not found.
        """
        resolved_repository_id = RepositoryStore.resolve_repository_id(repository_id)
        if not resolved_repository_id:
            return _default_documentation_config()

        # Actually fetch the configuration from the database
        res = (
            DatabaseService.table("documentation_configs")
            .select("config")
            .eq("repository_id", resolved_repository_id)
            .execute()
        )
        if getattr(res, "data", None) and len(res.data) > 0:
            config_data = res.data[0].get("config", {})
            # Config might be stored as dict or JSON string - handle both
            if isinstance(config_data, str):
                config_data = json.loads(config_data)
            return RepositoryStore._normalize_config(config_data)

        return _default_documentation_config()

    @staticmethod
    def upsert_repository_config(repository_id: str, config: Dict[str, Any]) -> bool:
        """Insert or update documentation config by repository_id."""
        resolved_repository_id = RepositoryStore.resolve_repository_id(repository_id)
        if not resolved_repository_id:
            return False

        normalized_config = RepositoryStore._normalize_config(config)
        normalized_config.setdefault("updated_at", datetime.now(timezone.utc).isoformat())

        payload = {
            "repository_id": resolved_repository_id,
            "config": normalized_config,
        }
        try:
            # Supabase/PostgREST upsert on unique repository_id.
            DatabaseService.table("documentation_configs").upsert(
                payload,
                on_conflict="repository_id",
            ).execute()
            return True
        except (TypeError, AttributeError, NotImplementedError) as exc:
            error_message = str(exc).lower()
            if (
                "on_conflict" not in error_message
                and "unexpected keyword argument" not in error_message
                and "not supported" not in error_message
            ):
                raise
            # Conservative fallback for clients that do not support on_conflict.
            existing = (
                DatabaseService.table("documentation_configs")
                .select("id")
                .eq("repository_id", resolved_repository_id)
                .execute()
            )
            if getattr(existing, "data", None) and len(existing.data) > 0:
                DatabaseService.table("documentation_configs").update(
                    {"config": normalized_config}
                ).eq("repository_id", resolved_repository_id).execute()
                return True

            DatabaseService.table("documentation_configs").insert(payload).execute()
            return True

    @staticmethod
    def merge_repository_config(repository_id: str, partial_config: Dict[str, Any]) -> Dict[str, Any]:
        """Merge a partial config into the persisted config and save it."""
        current = RepositoryStore.get_repository_config(repository_id)
        merged = RepositoryStore._normalize_config(current)

        for key, value in (partial_config or {}).items():
            if key in ("readme", "comments", "changelog", "api") and isinstance(value, dict):
                merged[key].update(value)
            else:
                merged[key] = value

        RepositoryStore.upsert_repository_config(repository_id, merged)
        return merged

    @staticmethod
    def get_repository(repository_id: str) -> Optional[Dict[str, Any]]:
        """
        Fetch basic repository metadata.
        """
        resolved_repository_id = RepositoryStore.resolve_repository_id(repository_id)
        if not resolved_repository_id:
            return None

        response = (
            DatabaseService.table("repositories")
            .select("*")
            .eq("id", resolved_repository_id)
            .execute()
        )
        if getattr(response, "data", None) and len(response.data) > 0:
            return response.data[0]
        return None

    @staticmethod
    def get_project_repositories(project_id: str) -> list[Dict[str, Any]]:
        """
        Fetch all repositories belonging to a project.
        Returns list of repository rows (id, full_name, is_main, status, etc.)
        Returns empty list if project not found or has no repos.
        """
        response = (
            DatabaseService.table("repositories")
            .select("*")
            .eq("project_id", project_id)
            .execute()
        )
        return response.data if getattr(response, "data", None) else []

    @staticmethod
    def get_project(project_id: str) -> Optional[Dict[str, Any]]:
        """
        Fetch basic project metadata (id, name, description) from the projects table.
        Returns None if the project is not found.
        """
        response = (
            DatabaseService.table("projects")
            .select("id, name, description")
            .eq("id", project_id)
            .execute()
        )
        if getattr(response, "data", None) and len(response.data) > 0:
            return response.data[0]
        return None
