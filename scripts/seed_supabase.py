import os
import uuid
import sys
import random

# Add app to Python path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.infrastructure.persistence.relational_db.database_service import DatabaseService

def seed_database():
    client = DatabaseService.get_client()
    
    # 1. Insert a mock user
    user_id = str(uuid.uuid4())
    user_data = {
        "id": user_id,
        "email": "testuser_" + str(uuid.uuid4())[:8] + "@example.com",
        "display_name": "Test Agent User",
    }
    print(f"Seeding user: {user_id}")
    client.table("users").insert(user_data).execute()
    
    # 2. Insert GitHub App Installation
    installation_id = random.randint(100000000, 999999999)
    install_data = {
        "user_id": user_id,
        "installation_id": installation_id,
        "account_login": "AbanobEssam19",
        "account_type": "User"
    }
    client.table("github_installations").insert(install_data).execute()
    
    # 3. Insert Project
    project_id = str(uuid.uuid4())
    project_data = {
        "id": project_id,
        "owner_id": user_id,
        "name": "AI Agent Test Project",
        "description": "Mock project for testing the multi-agent system"
    }
    client.table("projects").insert(project_data).execute()
    
    # 4. Insert Real Repositories with Varying Agent State Configurations
    repos_with_configs = [
        {
            "name": "AbanobEssam19/Test_LMS",
            "github_id": 99911,
            "config": {
                "format": "MARKDOWN",
                "doc_types": ["README", "API_REFERENCE", "CHANGELOG"],
                "readme": {
                    "audience": "developer",
                    "goal": "reference",
                    "verbosity": "detailed",
                    "tone": "professional",
                    "sections": ["project_overview", "architecture", "api", "contributing"]
                },
                "uml": [
                    {"type": "architecture", "syntax": "plantuml", "title": "LMS Architecture", "include_in_readme": True},
                    {"type": "class", "syntax": "mermaid", "title": "Core Domain Model", "include_legend": True}
                ],
                "comments": {"verbosity": "detailed", "complexity_threshold": 3, "comment_public_only": False},
                "changelog": {"format_style": "keepachangelog"},
                "api": {"output_format": "openapi", "max_regenerations": 3}
            }
        },
        {
            "name": "AbanobEssam19/Test_fuzzy_logic",
            "github_id": 99912,
            "config": {
                "format": "RST",
                "doc_types": ["README", "API_REFERENCE"],
                "readme": {
                    "audience": "user",
                    "goal": "quickstart",
                    "verbosity": "brief",
                    "tone": "casual",
                    "sections": ["title_description", "usage", "installation"]
                },
                "uml": [
                    {"type": "use_case", "syntax": "mermaid", "title": "Fuzzy Logic Use Cases", "include_in_readme": True}
                ],
                "comments": {"verbosity": "standard", "complexity_threshold": 5, "comment_public_only": True}
            }
        },
        {
            "name": "AbanobEssam19/Test_genetic_algorithm",
            "github_id": 99913,
            "config": {
                "format": "MARKDOWN",
                "doc_types": ["README", "API_REFERENCE", "CHANGELOG"],
                "readme": {"verbosity": "detailed", "project_scope": True, "mode": "generate"},
                "changelog": {"format_style": "conventional"},
                "api": {"output_format": "markdown", "max_regenerations": 2}
            }
        },
        {
            "name": "AbanobEssam19/Test_ml",
            "github_id": 99914,
            "config": {
                "format": "MARKDOWN",
                "doc_types": ["README", "API_REFERENCE"],
                "readme": {"audience": "contributor", "goal": "onboarding", "tone": "professional"},
                "uml": [
                    {"type": "sequence", "syntax": "mermaid", "title": "Pipeline Execution", "style": "detailed sequence diagram"}
                ],
                "comments": {"verbosity": "minimal", "language": "python"}
            }
        },
        {
            "name": "AbanobEssam19/Test_nn",
            "github_id": 99915,
            "config": {
                "format": "MARKDOWN",
                "doc_types": ["README", "API_REFERENCE", "CHANGELOG"],
                "readme": {"sections": ["features", "requirements", "quickstart", "license"]},
                "comments": {"verbosity": "detailed", "check_grammar": True, "batch_size": 20},
                "api": {"output_format": "openapi"}
            }
        }
    ]
    
    for repo in repos_with_configs:
        repo_id = str(uuid.uuid4())
        repo_data = {
            "id": repo_id,
            "project_id": project_id,
            "installation_id": installation_id,
            "github_repo_id": repo["github_id"],
            "full_name": repo["name"],
            "status": "active"
        }
        client.table("repositories").insert(repo_data).execute()
        
        # 5. Insert properly varying states configuration map dynamically matched to the system
        config_data = {
            "repository_id": repo_id,
            "config": repo["config"]
        }
        client.table("documentation_configs").insert(config_data).execute()
        print(f"Seeded real repo target '{repo['name']}' with specific dynamic agent configs...")
        
if __name__ == "__main__":
    try:
        seed_database()
        print("Database seeding completed.")
    except Exception as e:
        print(f"Error seeding database: {e}")
        print("\nNote: If you encounter a 'new row violates row-level security policy' error,")
        print("it's because your Supabase table has RLS enabled and you are using the SUPABASE_ANON_KEY.")
        print("To fix this for local seeding, either:")
        print("1. Add SUPABASE_SERVICE_ROLE_KEY to your .env and use that in database_service.py")
        print("2. Temporarily disable RLS for 'users', 'projects', 'repositories' in Supabase.")