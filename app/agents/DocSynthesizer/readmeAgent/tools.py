"""Tools for README Agent workflow."""

from typing import Dict, Any, List, Optional


# ============================================================================
# Knowledge Graph Tool
# ============================================================================

class KnowledgeGraphTool:
    """Tool for querying the knowledge graph."""
    
    def __init__(self, kg_client: Optional[Any] = None):
        """
        Initialize with knowledge graph client.
        
        Args:
            kg_client: Neo4j or other KG client instance
        """
        self.kg_client = kg_client
    
    async def execute(self, query: str, repository_id: str) -> Dict[str, Any]:
        """
        Execute a Cypher query against the knowledge graph.
        
        Args:
            query: Cypher query string
            repository_id: Repository to query
            
        Returns:
            Query results as dictionary
        """
        if self.kg_client is None:
            return self._get_mock_data(repository_id)
        
        try:
            result = await self.kg_client.execute_query(query)
            return result
        except Exception as e:
            return {"error": str(e), "data": {}}
    
    async def get_repository_structure(self, repository_id: str) -> Dict[str, Any]:
        """Get the full repository structure."""
        query = f"""
        MATCH (r:Repository {{id: '{repository_id}'}})
        OPTIONAL MATCH (r)-[:CONTAINS]->(f:File)
        OPTIONAL MATCH (f)-[:USES_LANGUAGE]->(l:Language)
        OPTIONAL MATCH (r)-[:HAS_DEPENDENCY]->(d:Dependency)
        RETURN r.name as name,
               r.description as description,
               r.license as license,
               collect(DISTINCT f.path) as files,
               collect(DISTINCT l.name) as languages,
               collect(DISTINCT d.name) as dependencies
        """
        return await self.execute(query, repository_id)
    
    async def get_entry_points(self, repository_id: str) -> List[str]:
        """Get main entry point files."""
        query = f"""
        MATCH (r:Repository {{id: '{repository_id}'}})-[:CONTAINS]->(f:File)
        WHERE f.path CONTAINS 'main' 
           OR f.path CONTAINS 'index'
           OR f.path CONTAINS 'app'
           OR f.path CONTAINS 'cli'
           OR f.path ENDS WITH '__main__.py'
        RETURN collect(f.path) as entry_points
        """
        result = await self.execute(query, repository_id)
        return result.get("entry_points", [])
    
    async def get_config_files(self, repository_id: str) -> List[str]:
        """Get configuration files."""
        query = f"""
        MATCH (r:Repository {{id: '{repository_id}'}})-[:CONTAINS]->(f:File)
        WHERE f.path CONTAINS 'config'
           OR f.path ENDS WITH '.env'
           OR f.path ENDS WITH '.env.example'
           OR f.path ENDS WITH 'settings.py'
           OR f.path ENDS WITH 'config.json'
           OR f.path ENDS WITH 'config.yaml'
           OR f.path ENDS WITH 'config.yml'
        RETURN collect(f.path) as config_files
        """
        result = await self.execute(query, repository_id)
        return result.get("config_files", [])
    
    async def get_test_info(self, repository_id: str) -> Dict[str, Any]:
        """Get testing information."""
        query = f"""
        MATCH (r:Repository {{id: '{repository_id}'}})-[:CONTAINS]->(f:File)
        WHERE f.path CONTAINS 'test' OR f.path CONTAINS 'spec'
        RETURN count(f) as test_count,
               collect(DISTINCT f.path)[..10] as sample_tests
        """
        result = await self.execute(query, repository_id)
        return {
            "has_tests": result.get("test_count", 0) > 0,
            "test_count": result.get("test_count", 0),
            "sample_tests": result.get("sample_tests", [])
        }
    
    async def get_api_info(self, repository_id: str) -> Dict[str, Any]:
        """Get API-related information."""
        query = f"""
        MATCH (r:Repository {{id: '{repository_id}'}})-[:CONTAINS]->(f:File)
        WHERE f.path CONTAINS 'api' 
           OR f.path CONTAINS 'routes'
           OR f.path CONTAINS 'endpoints'
           OR f.path CONTAINS 'views'
           OR f.path CONTAINS 'controllers'
        RETURN count(f) as api_file_count,
               collect(DISTINCT f.path)[..10] as api_files
        """
        result = await self.execute(query, repository_id)
        return {
            "has_api": result.get("api_file_count", 0) > 0,
            "api_files": result.get("api_files", [])
        }
    
    async def get_cli_info(self, repository_id: str) -> Dict[str, Any]:
        """Get CLI-related information."""
        query = f"""
        MATCH (r:Repository {{id: '{repository_id}'}})-[:CONTAINS]->(f:File)
        WHERE f.path CONTAINS 'cli' 
           OR f.path CONTAINS 'command'
           OR f.path CONTAINS '__main__'
        RETURN count(f) as cli_file_count,
               collect(DISTINCT f.path)[..10] as cli_files
        """
        result = await self.execute(query, repository_id)
        return {
            "has_cli": result.get("cli_file_count", 0) > 0,
            "cli_files": result.get("cli_files", [])
        }
    
    async def get_dependencies(self, repository_id: str) -> List[str]:
        """Get project dependencies from KG."""
        query = f"""
        MATCH (r:Repository {{id: '{repository_id}'}})-[:HAS_DEPENDENCY]->(d:Dependency)
        RETURN collect(DISTINCT d.name) as dependencies
        """
        result = await self.execute(query, repository_id)
        return result.get("dependencies", [])
    
    async def get_package_manager(self, repository_id: str) -> str:
        """Detect package manager from files in KG."""
        query = f"""
        MATCH (r:Repository {{id: '{repository_id}'}})-[:CONTAINS]->(f:File)
        WHERE f.path ENDS WITH 'requirements.txt'
           OR f.path ENDS WITH 'setup.py'
           OR f.path ENDS WITH 'pyproject.toml'
           OR f.path ENDS WITH 'Pipfile'
           OR f.path ENDS WITH 'package.json'
           OR f.path ENDS WITH 'yarn.lock'
           OR f.path ENDS WITH 'pnpm-lock.yaml'
           OR f.path ENDS WITH 'Cargo.toml'
           OR f.path ENDS WITH 'go.mod'
           OR f.path ENDS WITH 'Gemfile'
           OR f.path ENDS WITH 'composer.json'
        RETURN collect(f.path) as package_files
        """
        result = await self.execute(query, repository_id)
        package_files = result.get("package_files", [])
        
        # Determine package manager from detected files
        for file_path in package_files:
            file_name = file_path.split("/")[-1]
            if file_name in ["requirements.txt", "setup.py"]:
                return "pip"
            elif file_name == "pyproject.toml":
                return "poetry"
            elif file_name == "Pipfile":
                return "pipenv"
            elif file_name == "package.json":
                return "npm"
            elif file_name == "yarn.lock":
                return "yarn"
            elif file_name == "pnpm-lock.yaml":
                return "pnpm"
            elif file_name == "Cargo.toml":
                return "cargo"
            elif file_name == "go.mod":
                return "go"
            elif file_name == "Gemfile":
                return "bundler"
            elif file_name == "composer.json":
                return "composer"
        
        return "pip"  # Default
    
    async def get_scripts(self, repository_id: str) -> Dict[str, str]:
        """Get available scripts from Makefile or similar in KG."""
        query = f"""
        MATCH (r:Repository {{id: '{repository_id}'}})-[:CONTAINS]->(f:File)
        WHERE f.path ENDS WITH 'Makefile'
           OR f.path ENDS WITH 'package.json'
        RETURN f.path as path, f.content as content
        """
        result = await self.execute(query, repository_id)
        
        # Return empty if no content available
        # Scripts extraction would require file content which may not be in KG
        return {}
    
    def _get_mock_data(self, repository_id: str) -> Dict[str, Any]:
        """Return mock data for testing without KG connection."""
        return {
            "name": "sample-project",
            "description": "A sample project for testing",
            "license": "MIT",
            "files": ["src/main.py", "src/utils.py", "tests/test_main.py"],
            "languages": ["Python"],
            "dependencies": ["fastapi", "pydantic", "pytest"]
        }


# ============================================================================
# Project Detector Tool
# ============================================================================
 

class ProjectDetectorTool:
    """Tool for detecting project characteristics."""
    
    def __init__(self, kg_tool: KnowledgeGraphTool):
        """
        Initialize with KG tool.
        
        Args:
            kg_tool: Knowledge graph tool
        """
        self.kg_tool = kg_tool
    
    async def detect_project_types(self, repository_id: str) -> List[str]:
        """
        Detect the type(s) of project.
        
        Returns:
            List of project types (can include multiple: api, cli, library)
        """
        api_info = await self.kg_tool.get_api_info(repository_id)
        cli_info = await self.kg_tool.get_cli_info(repository_id)
        
        project_types = []
        
        if api_info.get("has_api"):
            project_types.append("api")
        
        if cli_info.get("has_cli"):
            project_types.append("cli")
        
        if not project_types:
            project_types.append("library")
        
        return project_types
    
    async def gather_full_context(self, repository_id: str) -> Dict[str, Any]:
        """Gather complete repository context for README generation."""
        # Gather all information from KG
        structure = await self.kg_tool.get_repository_structure(repository_id)
        entry_points = await self.kg_tool.get_entry_points(repository_id)
        config_files = await self.kg_tool.get_config_files(repository_id)
        test_info = await self.kg_tool.get_test_info(repository_id)
        api_info = await self.kg_tool.get_api_info(repository_id)
        cli_info = await self.kg_tool.get_cli_info(repository_id)
        package_manager = await self.kg_tool.get_package_manager(repository_id)
        scripts = await self.kg_tool.get_scripts(repository_id)
        
        # Get dependencies from structure or dedicated query
        dependencies = structure.get("dependencies", [])
        if not dependencies:
            dependencies = await self.kg_tool.get_dependencies(repository_id)
        
        project_types = await self.detect_project_types(repository_id)
        
        # Get file paths directly from KG
        files = structure.get("files", [])
        
        return {
            "name": structure.get("name", "Unknown"),
            "description": structure.get("description"),
            "license_type": structure.get("license"),
            "main_languages": structure.get("languages", []),
            "tech_stack": list(set(dependencies)),
            "dependencies": dependencies,
            "entry_points": entry_points,
            "config_files": config_files,
            "files": files,  # Just pass the file paths list
            "has_tests": test_info.get("has_tests", False),
            "has_api": api_info.get("has_api", False),
            "has_cli": cli_info.get("has_cli", False),
            "package_manager": package_manager,
            "scripts": scripts,
            "project_types": project_types,
            "key_features": []
        }

 
# ============================================================================
# Badge Detector Tool
# ============================================================================

class BadgeDetectorTool:
    """Tool for detecting and generating badges."""
    
    BADGE_TEMPLATES = {
        "license": "![License](https://img.shields.io/badge/license-{value}-blue.svg)",
        "python": "![Python](https://img.shields.io/badge/python-{value}-blue.svg)",
        "node": "![Node](https://img.shields.io/badge/node-{value}-green.svg)",
        "build": "![Build](https://img.shields.io/badge/build-passing-brightgreen.svg)",
        "tests": "![Tests](https://img.shields.io/badge/tests-passing-brightgreen.svg)",
        "coverage": "![Coverage](https://img.shields.io/badge/coverage-{value}%25-yellow.svg)"
    }
    
    def detect_badges(self, context: Dict[str, Any]) -> List[str]:
        """Detect appropriate badges based on repository context."""
        badges = []
        
        # License badge
        license_type = context.get("license_type")
        if license_type:
            badges.append(self.BADGE_TEMPLATES["license"].format(value=license_type))
        
        # Language badges
        languages = context.get("main_languages", [])
        if "Python" in languages:
            badges.append(self.BADGE_TEMPLATES["python"].format(value="3.8+"))
        if "JavaScript" in languages or "TypeScript" in languages:
            badges.append(self.BADGE_TEMPLATES["node"].format(value="18+"))
        
        # Build badge
        badges.append(self.BADGE_TEMPLATES["build"])
        
        # Tests badge
        if context.get("has_tests"):
            badges.append(self.BADGE_TEMPLATES["tests"])
            badges.append(self.BADGE_TEMPLATES["coverage"].format(value="80"))
        
        return badges


# ============================================================================
# Tool Factory
# ============================================================================

def create_readme_tools(kg_client: Optional[Any] = None) -> Dict[str, Any]:
    """
    Create all tools needed for README generation.
    
    Args:
        kg_client: Knowledge graph client
        
    Returns:
        Dictionary of tool instances
    """
    kg_tool = KnowledgeGraphTool(kg_client)
    project_detector = ProjectDetectorTool(kg_tool)
    badge_detector = BadgeDetectorTool()
    
    return {
        "kg_tool": kg_tool,
        "project_detector": project_detector,
        "badge_detector": badge_detector
    }