from typing import Optional, Dict, Any
from .database_service import DatabaseService

class DocumentStore:
    @staticmethod
    def save_generated_document(
        repository_id: str, 
        doc_type: str, 
        output_format: str, 
        file_path: Optional[str] = None,
        content_hash: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Record a newly generated document in the database.
        """
        repo_name = repository_id.removeprefix("repo://")
        
        # If it looks like a full name, fetch the UUID first
        if "/" in repo_name and len(repository_id) > 30 and "-" not in repository_id:
            # simple heuristic, or just query it
            pass
            
        if "/" in repo_name:
            repo_res = DatabaseService.table("repositories").select("id").eq("full_name", repo_name).execute()
            if getattr(repo_res, 'data', None) and len(repo_res.data) > 0:
                repository_id = repo_res.data[0]["id"]
                
