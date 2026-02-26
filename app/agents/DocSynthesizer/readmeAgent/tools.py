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
    
    async def execute(self, query: str, parameters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """
        Execute a Cypher query against the knowledge graph.
        
        Args:
            query: Cypher query string
            parameters: Query parameters
            
        Returns:
            Query results as list of dictionaries
        """
        if self.kg_client is None:
            # Fallback for mock data - currently not fully supported for raw queries
            return []
        
        try:
            # Use the execute_query method added to Neo4jService
            result = await self.kg_client.execute_query(query, parameters)
            return result
        except Exception as e:
            print(f"Error executing query: {e}")
            return []
    
    async def get_repository_structure(self, repository_id: str) -> Dict[str, Any]:
        """Get the full repository structure."""
        # Updated to match actual schema: (r:KGNode {kind:'REPOSITORY'})-[:CONTAINS]->(f:KGNode {kind:'FILE'})
        query = """
        MATCH (r:KGNode {kind: 'REPOSITORY'})
        WHERE r.id = $repo_id OR r.name = $repo_id OR r.uri = $repo_id
        OPTIONAL MATCH (r)-[:CONTAINS]->(f:KGNode {kind: 'FILE'})
        RETURN r.name as name,
               r.description as description,
               r.license as license,
               collect(DISTINCT f.file_path) as files,
               collect(DISTINCT f.language) as languages
        """
        results = await self.execute(query, {"repo_id": repository_id})
        
        if not results:
            if self.kg_client is None:
                return self._get_mock_data(repository_id)
            return {}
            
        record = results[0]
        return {
            "name": record.get("name"),
            "description": record.get("description"),
            "license": record.get("license"),
            "files": record.get("files", []),
            "languages": [l for l in record.get("languages", []) if l],
            "dependencies": [] # Dependencies extraction requires more complex logic or property checking
        }

    async def get_repository_graph_snapshot(self, repository_id: str, limit: int = 500) -> Dict[str, Any]:
        """Fetch a lightweight graph snapshot to allow dynamic inference.

        Returns repo properties plus a bounded list of neighbors with their
        relationship types, labels, and properties so we can infer project
        types, frameworks, and badges without hard-coding every query.
        """
        query = """
        MATCH (r:KGNode {kind: 'REPOSITORY'})
        WHERE r.id = $repo_id OR r.name = $repo_id OR r.uri = $repo_id
        OPTIONAL MATCH (r)-[rel]->(n)
        WITH r, rel, n LIMIT $limit
        RETURN r AS repo,
               collect({
                 rel: type(rel),
                 labels: labels(n),
                 kind: coalesce(n.kind, head(labels(n))),
                 props: properties(n)
               }) AS neighbors
        """

        results = await self.execute(query, {"repo_id": repository_id, "limit": limit})
        if not results:
            return {"repo": {}, "neighbors": []}

        snapshot = results[0]
        neighbors = snapshot.get("neighbors", [])
        # Clamp to avoid unbounded payloads (though already limited in query)
        neighbors = neighbors[:limit]
        return {
            "repo": snapshot.get("repo", {}),
            "neighbors": neighbors,
        }
    
    async def get_entry_points(self, repository_id: str) -> List[str]:
        """Get main entry point files."""
        # Refined query to avoid matching standard src/main directory in Java/Scala projects
        # Matches files ending in Main.java, index.*, app.*, or cli.* 
        # or containing 'main' in filename (not path segment)
        query = """
        MATCH (r:KGNode {kind: 'REPOSITORY'})-[:CONTAINS]->(f:KGNode {kind: 'FILE'})
        WHERE (r.name = $repo_id OR r.uri = $repo_id)
          AND (
               f.file_path ENDS WITH 'Main.java'
            OR f.file_path ENDS WITH '__main__.py'
            OR f.file_path CONTAINS '/index.'
            OR f.file_path CONTAINS '/app.'
            OR f.file_path CONTAINS '/cli.'
            # Check for file names containing main, but simpler to just trust the regex/string match for now
            # Avoiding broad 'CONTAINS main' which hits src/main
          )
        RETURN collect(f.file_path) as entry_points
        """
        # Note: Broad 'CONTAINS main' removed to avoid false positives in Java projects (src/main/java)
        
        # Fallback to broader query if needed or keep it strict? 
        # Let's revert to a slightly safer version of the original logic:
        # Check if file NAME contains main, not the whole path.
        # Neo4j doesn't have split easily without APOC.
        # But we can check if it ends with main.ext or matches /main.
        
        query = """
        MATCH (r:KGNode {kind: 'REPOSITORY'})-[:CONTAINS]->(f:KGNode {kind: 'FILE'})
        WHERE (r.name = $repo_id OR r.uri = $repo_id)
          AND (
               f.name CONTAINS 'main' 
            OR f.name CONTAINS 'index'
            OR f.name CONTAINS 'app'
            OR f.name CONTAINS 'cli'
            OR f.name = '__main__.py'
          )
        RETURN collect(f.file_path) as entry_points
        """
        results = await self.execute(query, {"repo_id": repository_id})
        return results[0].get("entry_points", []) if results else []
    
    async def get_config_files(self, repository_id: str) -> List[str]:
        """Get configuration files."""
        query = """
        MATCH (r:KGNode {kind: 'REPOSITORY'})-[:CONTAINS]->(f:KGNode {kind: 'FILE'})
        WHERE (r.id = $repo_id OR r.name = $repo_id OR r.uri = $repo_id)
          AND (
               f.file_path CONTAINS 'config'
            OR f.file_path ENDS WITH '.env'
            OR f.file_path ENDS WITH '.env.example'
            OR f.file_path ENDS WITH 'settings.py'
            OR f.file_path ENDS WITH 'config.json'
            OR f.file_path ENDS WITH 'config.yaml'
            OR f.file_path ENDS WITH 'config.yml'
          )
        RETURN collect(f.file_path) as config_files
        """
        results = await self.execute(query, {"repo_id": repository_id})
        return results[0].get("config_files", []) if results else []
    
    async def get_test_info(self, repository_id: str) -> Dict[str, Any]:
        """Get testing information."""
        query = """
        MATCH (r:KGNode {kind: 'REPOSITORY'})-[:CONTAINS]->(f:KGNode {kind: 'FILE'})
        WHERE (r.id = $repo_id OR r.name = $repo_id OR r.uri = $repo_id)
          AND (f.file_path CONTAINS 'test' OR f.file_path CONTAINS 'spec')
        RETURN count(f) as test_count,
               collect(DISTINCT f.file_path)[..10] as sample_tests
        """
        results = await self.execute(query, {"repo_id": repository_id})
        
        if not results:
            return {"has_tests": False, "test_count": 0, "sample_tests": []}
            
        record = results[0]
        return {
            "has_tests": record.get("test_count", 0) > 0,
            "test_count": record.get("test_count", 0),
            "sample_tests": record.get("sample_tests", [])
        }
    
    async def get_api_info(self, repository_id: str) -> Dict[str, Any]:
        """Get API-related information."""
        # Use path-segment matching to avoid false positives (e.g.
        # 'capability' matching bare 'api').
        query = """
        MATCH (r:KGNode {kind: 'REPOSITORY'})-[:CONTAINS]->(f:KGNode {kind: 'FILE'})
        WHERE (r.id = $repo_id OR r.name = $repo_id OR r.uri = $repo_id)
          AND (
               f.file_path CONTAINS '/api/'
            OR f.file_path CONTAINS '/api.'
            OR f.file_path ENDS WITH '/api'
            OR f.file_path CONTAINS '/routes/'
            OR f.file_path CONTAINS '/endpoints/'
            OR f.file_path CONTAINS '/views/'
            OR f.file_path CONTAINS '/controllers/'
          )
        RETURN count(f) as api_file_count,
               collect(DISTINCT f.file_path)[..10] as api_files
        """
        results = await self.execute(query, {"repo_id": repository_id})
        
        if not results:
            return {"has_api": False, "api_files": []}
            
        record = results[0]
        return {
            "has_api": record.get("api_file_count", 0) > 0,
            "api_files": record.get("api_files", [])
        }
    
    async def get_cli_info(self, repository_id: str) -> Dict[str, Any]:
        """Get CLI-related information."""
        # Use path-segment matching (with '/' delimiters) to avoid false
        # positives like 'sclibrary' matching bare 'cli'.
        query = """
        MATCH (r:KGNode {kind: 'REPOSITORY'})-[:CONTAINS]->(f:KGNode {kind: 'FILE'})
        WHERE (r.id = $repo_id OR r.name = $repo_id OR r.uri = $repo_id)
          AND (
               f.file_path CONTAINS '/cli/'
            OR f.file_path CONTAINS '/cli.'
            OR f.file_path ENDS WITH '/cli'
            OR f.file_path CONTAINS '/commands/'
            OR f.file_path CONTAINS '/command/'
            OR f.file_path CONTAINS '__main__'
          )
        RETURN count(f) as cli_file_count,
               collect(DISTINCT f.file_path)[..10] as cli_files
        """
        results = await self.execute(query, {"repo_id": repository_id})
        
        if not results:
             return {"has_cli": False, "cli_files": []}

        record = results[0]
        return {
            "has_cli": record.get("cli_file_count", 0) > 0,
            "cli_files": record.get("cli_files", [])
        }
    
    async def get_dependencies(self, repository_id: str) -> List[str]:
        """Get project dependencies from KG."""
        # Using correct schema: (Module)-[:USES]->(Module) or similar if available.
        # Currently, dependencies might not be explicitly modeled as 'Dependency' nodes connected to Repository.
        # We can try to finding imports if we assume 'USES' relationship from files.
        # For now, returning empty list as per schema inspection pending dependency modeling.
        return []
        
        # Original query for reference:
        # MATCH (r:Repository {id: '{repository_id}'})-[:HAS_DEPENDENCY]->(d:Dependency)
        # RETURN collect(DISTINCT d.name) as dependencies
    
    async def get_package_manager(self, repository_id: str) -> str:
        """Detect package manager from files in KG."""
        query = """
        MATCH (r:KGNode {kind: 'REPOSITORY'})-[:CONTAINS]->(f:KGNode {kind: 'FILE'})
        WHERE (r.id = $repo_id OR r.name = $repo_id OR r.uri = $repo_id)
          AND (
               f.file_path ENDS WITH 'requirements.txt'
            OR f.file_path ENDS WITH 'setup.py'
            OR f.file_path ENDS WITH 'pyproject.toml'
            OR f.file_path ENDS WITH 'Pipfile'
            OR f.file_path ENDS WITH 'package.json'
            OR f.file_path ENDS WITH 'yarn.lock'
            OR f.file_path ENDS WITH 'pnpm-lock.yaml'
            OR f.file_path ENDS WITH 'Cargo.toml'
            OR f.file_path ENDS WITH 'go.mod'
            OR f.file_path ENDS WITH 'Gemfile'
            OR f.file_path ENDS WITH 'composer.json'
            OR f.file_path ENDS WITH 'pom.xml'
            OR f.file_path ENDS WITH 'build.gradle'
            OR f.file_path ENDS WITH 'build.gradle.kts'
            OR f.file_path ENDS WITH 'build.sbt'
          )
        RETURN collect(f.file_path) as package_files
        """
        results = await self.execute(query, {"repo_id": repository_id})
        package_files = results[0].get("package_files", []) if results else []
        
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
            elif file_name in ["pom.xml"]:
                return "maven"
            elif file_name in ["build.gradle", "build.gradle.kts"]:
                return "gradle"
            elif file_name == "build.sbt":
                return "sbt"
        
        return "unknown"  # No recognised package-manager file found
    
    async def get_scripts(self, repository_id: str) -> Dict[str, str]:
        """Get available scripts from Makefile or similar in KG."""
        # Note: Content might not be available in KG properties
        query = """
        MATCH (r:KGNode {kind: 'REPOSITORY'})-[:CONTAINS]->(f:KGNode {kind: 'FILE'})
        WHERE (r.id = $repo_id OR r.name = $repo_id OR r.uri = $repo_id)
          AND (f.file_path ENDS WITH 'Makefile' OR f.file_path ENDS WITH 'package.json')
        RETURN f.file_path as path
        """
        results = await self.execute(query, {"repo_id": repository_id})
        
        # Return empty if no content available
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
    
    async def detect_project_types(self, repository_id: str, api_info: Optional[Dict[str, Any]] = None, cli_info: Optional[Dict[str, Any]] = None) -> List[str]:
        """Detect project types using KG evidence + heuristics.

        We consider:
        - API signals (routes/controllers)
        - CLI signals
        - Frontend signals (package.json deps, common frontend frameworks)
        - Infra / IaC signals (docker, terraform, bicep, helm)
        - Data/ML signals (notebooks, models)
        - Default fallback to "library" when no evidence is found.
        """

        if api_info is None:
            api_info = await self.kg_tool.get_api_info(repository_id)
        if cli_info is None:
            cli_info = await self.kg_tool.get_cli_info(repository_id)

        snapshot = await self.kg_tool.get_repository_graph_snapshot(repository_id)
        neighbors = snapshot.get("neighbors", [])

        project_types: List[str] = []

        # API / CLI from dedicated queries
        if api_info.get("has_api"):
            project_types.append("api")
        if cli_info.get("has_cli"):
            project_types.append("cli")

        # Heuristics from files/dependencies
        file_paths = [n.get("props", {}).get("file_path", "") for n in neighbors if n]
        deps = []
        for n in neighbors:
            props = n.get("props", {})
            if isinstance(props.get("dependencies"), list):
                deps.extend(props.get("dependencies", []))
        deps_lower = [d.lower() for d in deps]
        files_lower = [p.lower() for p in file_paths]

        frontend_markers = [
            "react", "next", "vue", "nuxt", "angular", "svelte", "vite",
            "tailwind", "webpack", "astro"
        ]
        infra_markers = ["dockerfile", "docker-compose", "terraform", ".tf", "bicep", "helm", "chart.yaml"]
        data_markers = [".ipynb", "notebook", "pytorch", "tensorflow", "keras", "onnx"]

        if any(m in deps_lower for m in frontend_markers) or any("package.json" in p for p in files_lower):
            project_types.append("frontend")

        if any(any(marker in p for marker in infra_markers) for p in files_lower):
            project_types.append("infrastructure")

        if any(any(marker in p for marker in data_markers) for p in files_lower):
            project_types.append("data-ml")

        if not project_types:
            project_types.append("library")

        # Deduplicate while preserving order
        seen = set()
        ordered = []
        for p in project_types:
            if p not in seen:
                ordered.append(p)
                seen.add(p)
        return ordered

    @staticmethod
    def _build_directory_tree(file_paths: List[str], max_depth: int = 5, max_files: int = 200) -> str:
        """Build an ASCII directory tree from a flat list of file paths.

        Returns a compact tree string suitable for embedding in a prompt.
        Paths deeper than *max_depth* are truncated.
        """
        if not file_paths:
            return "Not available"

        # Build a nested dict representing the directory hierarchy
        tree: Dict[str, Any] = {}
        for fp in sorted(file_paths)[:max_files]:
            if not fp:
                continue
            parts = fp.replace("\\", "/").strip("/").split("/")
            node = tree
            for part in parts[:max_depth]:
                node = node.setdefault(part, {})

        # Render the nested dict as an ASCII tree
        lines: List[str] = []

        def _render(subtree: Dict[str, Any], prefix: str = "") -> None:
            entries = sorted(subtree.keys(), key=lambda k: (not bool(subtree[k]), k))
            for i, name in enumerate(entries):
                connector = "├── " if i < len(entries) - 1 else "└── "
                if subtree[name]:  # has children → directory
                    lines.append(f"{prefix}{connector}{name}/")
                    extension = "│   " if i < len(entries) - 1 else "    "
                    _render(subtree[name], prefix + extension)
                else:
                    lines.append(f"{prefix}{connector}{name}")

        _render(tree)
        return "\n".join(lines) if lines else "Not available"

    async def gather_full_context(self, repository_id: str) -> Dict[str, Any]:
        """Gather complete repository context for README generation."""
        import asyncio
        
        # Gather all information from KG concurrently to reduce latency
        (
            structure,
            entry_points,
            config_files,
            test_info,
            api_info,
            cli_info,
            package_manager,
            scripts,
            dependencies_query,
            snapshot,
        ) = await asyncio.gather(
            self.kg_tool.get_repository_structure(repository_id),
            self.kg_tool.get_entry_points(repository_id),
            self.kg_tool.get_config_files(repository_id),
            self.kg_tool.get_test_info(repository_id),
            self.kg_tool.get_api_info(repository_id),
            self.kg_tool.get_cli_info(repository_id),
            self.kg_tool.get_package_manager(repository_id),
            self.kg_tool.get_scripts(repository_id),
            self.kg_tool.get_dependencies(repository_id),
            self.kg_tool.get_repository_graph_snapshot(repository_id),
        )

        neighbors = snapshot.get("neighbors", [])

        # Derive file paths and languages dynamically from snapshot
        file_nodes = [n for n in neighbors if (n.get("kind") == "FILE" or "FILE" in n.get("labels", []))]
        files = structure.get("files", []) or [fn.get("props", {}).get("file_path") for fn in file_nodes if fn.get("props", {}).get("file_path")]

        languages = structure.get("languages", [])
        if not languages:
            lang_props = [fn.get("props", {}).get("language") for fn in file_nodes]
            languages = [l for l in lang_props if l]

        # Merge dependencies with any found on nodes
        dependencies = structure.get("dependencies", []) or dependencies_query
        for node in neighbors:
            props = node.get("props", {})
            if isinstance(props.get("dependencies"), list):
                dependencies.extend(props.get("dependencies", []))
        dependencies = list(dict.fromkeys(dep for dep in dependencies if dep))

        project_types = await self.detect_project_types(repository_id, api_info, cli_info)

        # Heuristic features from snapshot
        key_features = []
        for node in neighbors:
            rel = node.get("rel", "")
            kind = (node.get("kind") or "").lower()
            if rel.upper().startswith("USES") or rel.upper().startswith("DEPENDS"):
                feature = node.get("props", {}).get("name") or kind
                if feature:
                    key_features.append(str(feature))
        key_features = list(dict.fromkeys(key_features))[:20]

        # Build a directory tree string from file paths
        directory_structure = self._build_directory_tree(files)

        return {
            "name": structure.get("name", "Unknown"),
            "description": structure.get("description"),
            "license_type": structure.get("license"),
            "main_languages": languages,
            "tech_stack": list(set(dependencies)),
            "dependencies": dependencies,
            "entry_points": entry_points,
            "config_files": config_files,
            "files": files,
            "directory_structure": directory_structure,
            "has_tests": test_info.get("has_tests", False),
            "has_api": api_info.get("has_api", False),
            "has_cli": cli_info.get("has_cli", False),
            "package_manager": package_manager,
            "scripts": scripts,
            "project_types": project_types,
            "key_features": key_features,
            "graph_snapshot": snapshot,
        }

 
# ============================================================================
# Badge Detector Tool
# ============================================================================

class BadgeDetectorTool:
    """Tool for detecting and generating badges."""
    
    BADGE_DOCS_URL = "https://shields.io/badges/read-the-docs"

    def detect_badges(self, context: Dict[str, Any], config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Detect badges dynamically from context and optional config.

        Returns a dict with:
        - badges: list of markdown badges
        - guidance: short note reminding the LLM to follow shields.io docs
        """
        badges: List[str] = []
        guidance = (
            "Badge syntax via shields.io; see {}. Keep colors/logos aligned with project tech."
        ).format(self.BADGE_DOCS_URL)

        cfg_include = None
        custom_badges = []
        if config:
            cfg_include = config.get("include_badges")
            custom_badges = config.get("custom_badges") or []

        # Custom badges requested by user take precedence
        if cfg_include == "custom" and custom_badges:
            badges.extend(custom_badges)
            return {"badges": badges, "guidance": guidance}

        # License badge
        license_type = context.get("license_type")
        if license_type:
            badges.append(f"![License](https://img.shields.io/badge/license-{license_type}-blue)")

        # Language/framework badges
        languages = [l.lower() for l in context.get("main_languages", [])]
        tech_stack = [t.lower() for t in context.get("tech_stack", [])]

        if any("python" in l for l in languages):
            badges.append("![Python](https://img.shields.io/badge/Python-3.8%2B-blue?logo=python)")
        if any(x in languages for x in ["javascript", "typescript"]):
            badges.append("![Node](https://img.shields.io/badge/Node-18%2B-green?logo=node.js)")
        if any("react" in t for t in tech_stack):
            badges.append("![React](https://img.shields.io/badge/React-latest-61DAFB?logo=react)")
        if any("fastapi" in t for t in tech_stack):
            badges.append("![FastAPI](https://img.shields.io/badge/FastAPI-ready-009688?logo=fastapi)")
        if any("docker" in t for t in tech_stack):
            badges.append("![Docker](https://img.shields.io/badge/Docker-enabled-2496ED?logo=docker)")

        # Tests badge (only when test files are actually present)
        if context.get("has_tests"):
            badges.append("![Tests](https://img.shields.io/badge/tests-available-brightgreen)")

        # Append custom badges even when detected mode is used
        if cfg_include == "custom" and custom_badges:
            badges.extend(custom_badges)

        return {"badges": badges, "guidance": guidance}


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