import os
import sys

# Add app to Python path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.infrastructure.persistence.relational_db.database_service import DatabaseService

def cleanup_database():
    client = DatabaseService.get_client()
    
    target_repos = [
        "AbanobEssam19/Test_LMS",
        "AbanobEssam19/Test_fuzzy_logic",
        "AbanobEssam19/Test_genetic_algorithm",
        "AbanobEssam19/Test_ml",
        "AbanobEssam19/Test_nn"
    ]
    
    print("Fetching existing repositories...")
    response = client.table("repositories").select("id, project_id, installation_id, full_name").execute()
    all_repos = response.data
    
    repos_to_keep = [r for r in all_repos if r.get("full_name") in target_repos]
    
    keep_repo_ids = {r["id"] for r in repos_to_keep}
    keep_project_ids = {r["project_id"] for r in repos_to_keep if r.get("project_id")}
    
    # Fetch projects to figure out which users own the projects we want to keep
    if keep_project_ids:
        projects_response = client.table("projects").select("id, owner_id").in_("id", list(keep_project_ids)).execute()
        keep_user_ids = {p["owner_id"] for p in projects_response.data if p.get("owner_id")}
    else:
        keep_user_ids = set()
        
    print(f"Entities to keep: {len(keep_repo_ids)} repositories, {len(keep_project_ids)} projects, {len(keep_user_ids)} users.")
    
    # ---------------------------------------------------------
    # DELETE ORPHANED DOCUMENTATION CONFIGS
    # ---------------------------------------------------------
    print("\n--- Cleaning up documentation_configs ---")
    all_configs = client.table("documentation_configs").select("id, repository_id").execute().data
    delete_config_ids = [c["id"] for c in all_configs if c.get("repository_id") not in keep_repo_ids]
    if delete_config_ids:
        client.table("documentation_configs").delete().in_("id", delete_config_ids).execute()
        print(f"Deleted {len(delete_config_ids)} unused documentation_configs.")
    else:
        print("No orphaned documentation_configs found.")

    # ---------------------------------------------------------
    # DELETE ORPHANED DOCUMENTS (If table exists and is populated)
    # ---------------------------------------------------------
    try:
        all_docs = client.table("generated_documents").select("id, repository_id").execute().data
        delete_doc_ids = [d["id"] for d in all_docs if d.get("repository_id") not in keep_repo_ids]
        if delete_doc_ids:
            client.table("generated_documents").delete().in_("id", delete_doc_ids).execute()
            print(f"Deleted {len(delete_doc_ids)} unused generated_documents.")
    except Exception:
        # Table might not exist or error during fetch, safely ignore
        pass

    # ---------------------------------------------------------
    # DELETE UNUSED REPOSITORIES
    # ---------------------------------------------------------
    print("\n--- Cleaning up repositories ---")
    delete_repo_ids = [r["id"] for r in all_repos if r["id"] not in keep_repo_ids]
    if delete_repo_ids:
        client.table("repositories").delete().in_("id", delete_repo_ids).execute()
        print(f"Deleted {len(delete_repo_ids)} unused repositories.")
    else:
        print("No orphaned repositories found.")
        
    # ---------------------------------------------------------
    # DELETE UNUSED PROJECTS
    # ---------------------------------------------------------
    print("\n--- Cleaning up projects ---")
    all_projects = client.table("projects").select("id").execute().data
    delete_project_ids = [p["id"] for p in all_projects if p["id"] not in keep_project_ids]
    if delete_project_ids:
        client.table("projects").delete().in_("id", delete_project_ids).execute()
        print(f"Deleted {len(delete_project_ids)} unused projects.")
    else:
        print("No orphaned projects found.")
        
    # ---------------------------------------------------------
    # DELETE UNUSED INSTALLATIONS
    # ---------------------------------------------------------
    print("\n--- Cleaning up github_installations ---")
    all_installations = client.table("github_installations").select("installation_id, user_id").execute().data
    delete_inst_ids = [i["installation_id"] for i in all_installations if i.get("user_id") not in keep_user_ids]
    if delete_inst_ids:
        client.table("github_installations").delete().in_("installation_id", delete_inst_ids).execute()
        print(f"Deleted {len(delete_inst_ids)} unused github_installations.")
    else:
        print("No orphaned github_installations found.")
        
    # ---------------------------------------------------------
    # DELETE UNUSED USERS
    # ---------------------------------------------------------
    print("\n--- Cleaning up users ---")
    all_users = client.table("users").select("id").execute().data
    delete_user_ids = [u["id"] for u in all_users if u["id"] not in keep_user_ids]
    if delete_user_ids:
        client.table("users").delete().in_("id", delete_user_ids).execute()
        print(f"Deleted {len(delete_user_ids)} unused users.")
    else:
        print("No orphaned users found.")

    print("\nCleanup completed successfully.")

if __name__ == "__main__":
    try:
        cleanup_database()
    except Exception as e:
        print(f"Error during cleanup: {e}")
        print("\nNote: Foreign key constraints might require dropping dependent rows first.")
        print("This script attempts deletions in safe reverse order (configs/docs -> repos -> projects -> installations -> users).")
