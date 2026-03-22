from typing import Optional, Dict, Any
from .database_service import DatabaseService

class RepositoryStore:
    @staticmethod
    def get_repository_config(repository_id: str) -> Dict[str, Any]:
        """
        Fetch the documentation config for a given repository.
        Accepts either the UUID from the DB or the full name (e.g. AbanobEssam19/Test_LMS).
        Returns a default config if not found.
        """
        repo_name = repository_id.removeprefix("repo://")

        # If it looks like a full name, fetch the UUID first
        if "/" in repo_name:
            repo_res = DatabaseService.table("repositories").select("id").eq("full_name", repo_name).execute()
            if getattr(repo_res, 'data', None) and len(repo_res.data) > 0:
                repository_id = repo_res.data[0]["id"]
            else:
                # If repository not found by name, fallback to a sensible default
                return {
                    "format": "MARKDOWN",
                    "doc_types": ["README", "API_REFERENCE"]
                }
                
        # Actually fetch the configuration from the database
        res = DatabaseService.table("documentation_configs").select("config").eq("repository_id", repository_id).execute()
        if getattr(res, 'data', None) and len(res.data) > 0:
            return res.data[0].get("config", {})

        # Fallback if no config row exists
        return {
            "format": "MARKDOWN",
            "doc_types": ["README", "API_REFERENCE"]
        }

    @staticmethod
    def get_repository(repository_id: str) -> Optional[Dict[str, Any]]:
        """
        Fetch basic repository metadata.
        """
        response = DatabaseService.table("repositories").select("*").eq("id", repository_id).execute()
        if getattr(response, 'data', None) and len(response.data) > 0:
            return response.data[0]
        return None
