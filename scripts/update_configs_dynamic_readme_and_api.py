import os
import sys

# Add app to Python path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.infrastructure.persistence.relational_db.database_service import DatabaseService

def update_configs():
    client = DatabaseService.get_client()
    
    # Fetch all repositories
    print("Fetching repositories...")
    repos_response = client.table("repositories").select("id, full_name").execute()
    repos = {r["id"]: r["full_name"] for r in repos_response.data}
    
    if not repos:
        print("No repositories found.")
        return

    # Fetch all configs
    print("Fetching documentation configs...")
    configs_response = client.table("documentation_configs").select("id, repository_id, config").execute()
    configs = configs_response.data
    
    updated_count = 0
    
    for row in configs:
        repo_name = repos.get(row.get("repository_id"))
        if not repo_name:
            continue
            
        config = row.get("config", {})
        if not config:
            continue
            
        modified = False
        
        # 1. Dynamic README Sections: Remove hardcoded 'sections'
        readme_cfg = config.get("readme", {})
        if "sections" in readme_cfg:
            del readme_cfg["sections"]
            modified = True
            
        # 2. Enforce API Docs ONLY for Test_LMS
        if repo_name == "AbanobEssam19/Test_LMS":
            pass # Keep API if already present (based on seed data)
        else:
            # Remove API from doc_types
            doc_types = config.get("doc_types", [])
            if "API_REFERENCE" in doc_types:
                doc_types.remove("API_REFERENCE")
                config["doc_types"] = doc_types
                modified = True
                
            # Remove 'api' config block
            if "api" in config:
                del config["api"]
                modified = True
                
        if modified:
            # Update the row in Supabase
            client.table("documentation_configs").update({"config": config}).eq("id", row["id"]).execute()
            print(f"Updated config for {repo_name}")
            updated_count += 1
            
    print(f"\nSuccessfully updated {updated_count} configs.")

if __name__ == "__main__":
    try:
        update_configs()
    except Exception as e:
        print(f"Error during config update: {e}")
