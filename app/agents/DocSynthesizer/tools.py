"""
README agent tools updated for protobuf task processing.
"""
from typing import Dict, Any, List, Optional, Union
import json
from datetime import datetime

from ..base.tools import BaseAgentTool
from ...infrastructure.persistence.knowledge_graph.neo4j_service import Neo4jService


class ProtobufTaskAnalyzerTool(BaseAgentTool):
    """Tool for analyzing protobuf tasks (InitializeTask, UpdateTask)"""
    
    def __init__(self):
        super().__init__(
            tool_name="analyze_protobuf_task",
            tool_description="Analyze protobuf task to extract repository information and context"
        )
    
    async def execute(self, task_data: Union[Dict, Any], extract_key_info: bool = True, **kwargs) -> Dict[str, Any]:
        """Analyze protobuf task data"""
        try:
            # Convert protobuf message to dict if needed
            if hasattr(task_data, 'SerializeToString'):
                task_dict = self._protobuf_to_dict(task_data)
            elif isinstance(task_data, dict):
                task_dict = task_data
            else:
                # Assume it's already a dict-like object
                task_dict = self._object_to_dict(task_data)
            
            analysis = {
                "task_type": self._extract_task_type(task_dict),
                "repository_info": self._extract_repository_info(task_dict),
                "structure": self._extract_structure(task_dict),
                "package_info": self._extract_package_info(task_dict),
                "config": self._extract_config(task_dict),
                "task_metadata": self._extract_task_metadata(task_dict)
            }
            
            # For UpdateTask, extract changes
            if analysis["task_type"] == "update":
                analysis.update({
                    "changed_files": self._extract_changed_files(task_dict),
                    "commits": self._extract_commits(task_dict),
                    "current_readmes": self._extract_current_readmes(task_dict)
                })
            
            if extract_key_info:
                analysis["key_insights"] = self._extract_key_insights(analysis)
            
            return analysis
            
        except Exception as e:
            return {"error": str(e), "task_type": "unknown"}
    
    def _protobuf_to_dict(self, protobuf_msg) -> Dict[str, Any]:
        """Convert protobuf message to dictionary"""
        # This would use the protobuf JSON conversion
        # For now, implement basic conversion
        result = {}
        
        # Get all fields from the protobuf message
        for field in protobuf_msg.DESCRIPTOR.fields:
            field_name = field.name
            value = getattr(protobuf_msg, field_name)
            
            # Handle repeated fields
            if field.label == field.LABEL_REPEATED:
                if hasattr(value, '__iter__'):
                    result[field_name] = list(value)
                else:
                    result[field_name] = []
            # Handle message fields
            elif field.type == field.TYPE_MESSAGE:
                if hasattr(value, 'DESCRIPTOR'):
                    result[field_name] = self._protobuf_to_dict(value)
                else:
                    result[field_name] = str(value)
            else:
                result[field_name] = value
        
        return result
    
    def _object_to_dict(self, obj) -> Dict[str, Any]:
        """Convert object to dictionary"""
        if hasattr(obj, '__dict__'):
            return obj.__dict__
        elif hasattr(obj, '_asdict'):  # NamedTuple
            return obj._asdict()
        else:
            return dict(obj)
    
    def _extract_task_type(self, task_dict: Dict) -> str:
        """Extract task type from task data"""
        # Check metadata first
        metadata = task_dict.get('metadata', {})
        if isinstance(metadata, dict):
            task_type = metadata.get('task_type')
            if task_type:
                return str(task_type).lower().replace('_task', '')
        
        # Check task wrapper
        if 'initialize_task' in task_dict:
            return "initialize"
        elif 'update_task' in task_dict:
            return "update"
        
        return "unknown"
    
    def _extract_repository_info(self, task_dict: Dict) -> Dict[str, Any]:
        """Extract repository information"""
        repo_info = {}
        
        # Check different possible locations
        repo_sources = ['repository', 'initialize_task.repository', 'update_task.repository']
        
        for source in repo_sources:
            repo = self._get_nested_value(task_dict, source)
            if repo:
                repo_info = self._extract_repo_fields(repo)
                break
        
        return repo_info
    
    def _extract_repo_fields(self, repo_data: Any) -> Dict[str, Any]:
        """Extract repository fields"""
        if isinstance(repo_data, dict):
            return {
                "name": repo_data.get('name'),
                "owner": repo_data.get('owner'),
                "full_name": repo_data.get('full_name'),
                "description": repo_data.get('description'),
                "language": repo_data.get('language'),
                "topics": repo_data.get('topics', []),
                "clone_url": repo_data.get('clone_url'),
                "html_url": repo_data.get('html_url'),
                "is_private": repo_data.get('is_private', False),
                "size": repo_data.get('size', 0),
                "stargazers_count": repo_data.get('stargazers_count', 0),
                "forks_count": repo_data.get('forks_count', 0)
            }
        else:
            # Assume object with attributes
            return {
                "name": getattr(repo_data, 'name', None),
                "owner": getattr(repo_data, 'owner', None),
                "full_name": getattr(repo_data, 'full_name', None),
                "description": getattr(repo_data, 'description', None),
                "language": getattr(repo_data, 'language', None),
                "clone_url": getattr(repo_data, 'clone_url', None)
            }
    
    def _extract_structure(self, task_dict: Dict) -> List[Dict[str, Any]]:
        """Extract file structure"""
        structure = []
        
        # Check InitializeTask for structure
        init_task = task_dict.get('initialize_task', {})
        if isinstance(init_task, dict):
            struct_list = init_task.get('structure', [])
        else:
            struct_list = getattr(init_task, 'structure', [])
        
        # Convert to list of dicts
        for item in struct_list:
            if isinstance(item, dict):
                structure.append(item)
            else:
                structure.append(self._object_to_dict(item))
        
        return structure
    
    def _extract_package_info(self, task_dict: Dict) -> Optional[Dict[str, Any]]:
        """Extract package/dependency information"""
        # Check InitializeTask for package_info
        init_task = task_dict.get('initialize_task', {})
        
        if isinstance(init_task, dict):
            pkg_info = init_task.get('package_info')
        else:
            pkg_info = getattr(init_task, 'package_info', None)
        
        if not pkg_info:
            return None
        
        # Convert to dict
        if isinstance(pkg_info, dict):
            return pkg_info
        else:
            return self._object_to_dict(pkg_info)
    
    def _extract_config(self, task_dict: Dict) -> Optional[Dict[str, Any]]:
        """Extract documentation configuration"""
        config_sources = [
            'config',
            'initialize_task.config',
            'update_task.config'
        ]
        
        for source in config_sources:
            config = self._get_nested_value(task_dict, source)
            if config:
                if isinstance(config, dict):
                    return config
                else:
                    return self._object_to_dict(config)
        
        return None
    
    def _extract_task_metadata(self, task_dict: Dict) -> Dict[str, Any]:
        """Extract task metadata"""
        metadata = task_dict.get('metadata', {})
        
        if isinstance(metadata, dict):
            return metadata
        else:
            return self._object_to_dict(metadata)
    
    def _extract_changed_files(self, task_dict: Dict) -> List[Dict[str, Any]]:
        """Extract changed files from UpdateTask"""
        update_task = task_dict.get('update_task', {})
        
        if isinstance(update_task, dict):
            files = update_task.get('changed_files', [])
        else:
            files = getattr(update_task, 'changed_files', [])
        
        result = []
        for file in files:
            if isinstance(file, dict):
                result.append(file)
            else:
                result.append(self._object_to_dict(file))
        
        return result
    
    def _extract_commits(self, task_dict: Dict) -> List[Dict[str, Any]]:
        """Extract commits from UpdateTask"""
        update_task = task_dict.get('update_task', {})
        
        if isinstance(update_task, dict):
            commits = update_task.get('commits', [])
        else:
            commits = getattr(update_task, 'commits', [])
        
        result = []
        for commit in commits:
            if isinstance(commit, dict):
                result.append(commit)
            else:
                result.append(self._object_to_dict(commit))
        
        return result
    
    def _extract_current_readmes(self, task_dict: Dict) -> List[Dict[str, Any]]:
        """Extract current README files from UpdateTask"""
        update_task = task_dict.get('update_task', {})
        
        if isinstance(update_task, dict):
            readmes = update_task.get('current_readme_files', [])
        else:
            readmes = getattr(update_task, 'current_readme_files', [])
        
        result = []
        for readme in readmes:
            if isinstance(readme, dict):
                result.append(readme)
            else:
                result.append(self._object_to_dict(readme))
        
        return result
    
    def _extract_key_insights(self, analysis: Dict) -> Dict[str, Any]:
        """Extract key insights from analysis"""
        insights = {
            "has_structure": len(analysis.get('structure', [])) > 0,
            "has_package_info": bool(analysis.get('package_info')),
            "has_config": bool(analysis.get('config')),
            "repository_size": analysis.get('repository_info', {}).get('size', 0),
            "is_private": analysis.get('repository_info', {}).get('is_private', False)
        }
        
        # For update tasks
        if analysis['task_type'] == 'update':
            insights.update({
                "files_changed": len(analysis.get('changed_files', [])),
                "commits_count": len(analysis.get('commits', [])),
                "has_existing_readmes": len(analysis.get('current_readmes', [])) > 0
            })
        
        return insights
    
    def _get_nested_value(self, obj: Dict, key_path: str) -> Any:
        """Get nested value from dictionary using dot notation"""
        keys = key_path.split('.')
        current = obj
        
        for key in keys:
            if isinstance(current, dict):
                current = current.get(key)
            elif hasattr(current, key):
                current = getattr(current, key)
            else:
                return None
            
            if current is None:
                break
        
        return current


class KnowledgeGraphQueryTool(BaseAgentTool):
    """Tool for querying knowledge graph for repository insights"""
    
    def __init__(self, knowledge_graph: Neo4jService):
        super().__init__(
            tool_name="query_knowledge_graph",
            tool_description="Query knowledge graph for repository insights, relationships, and patterns"
        )
        self.knowledge_graph = knowledge_graph
    
    async def execute(self, query_type: str, params: Dict[str, Any], **kwargs) -> Dict[str, Any]:
        """Execute knowledge graph query"""
        try:
            if query_type == "repository_insights":
                return await self._get_repository_insights(params)
            elif query_type == "code_patterns":
                return await self._get_code_patterns(params)
            elif query_type == "dependencies":
                return await self._get_dependencies(params)
            elif query_type == "architecture":
                return await self._get_architecture(params)
            else:
                return {"error": f"Unknown query type: {query_type}"}
                
        except Exception as e:
            return {"error": str(e), "query_type": query_type}
    
    async def _get_repository_insights(self, params: Dict) -> Dict[str, Any]:
        """Get repository insights from knowledge graph"""
        repo_name = params.get('repository_full_name')
        
        if not repo_name:
            return {"error": "Repository full name required"}
        
        # Example Cypher queries (adjust based on your knowledge graph schema)
        queries = {
            "entity_count": """
                MATCH (e:Entity {repository: $repo_name})
                RETURN count(e) as entity_count
            """,
            "file_types": """
                MATCH (f:File {repository: $repo_name})
                RETURN f.type as file_type, count(f) as count
                ORDER BY count DESC
                LIMIT 10
            """,
            "key_classes": """
                MATCH (c:Class {repository: $repo_name})
                RETURN c.name as class_name, c.methods_count as methods
                ORDER BY c.methods_count DESC
                LIMIT 10
            """,
            "import_relationships": """
                MATCH (f1:File)-[r:IMPORTS]->(f2:File)
                WHERE f1.repository = $repo_name AND f2.repository = $repo_name
                RETURN f1.name as source, f2.name as target, count(r) as weight
                ORDER BY weight DESC
                LIMIT 20
            """
        }
        
        results = {}
        for query_name, query in queries.items():
            try:
                result = await self.knowledge_graph.execute_query(query, {"repo_name": repo_name})
                results[query_name] = result
            except Exception as e:
                results[query_name] = {"error": str(e)}
        
        return {
            "repository": repo_name,
            "insights": results,
            "timestamp": datetime.now().isoformat()
        }
    
    async def _get_code_patterns(self, params: Dict) -> Dict[str, Any]:
        """Get code patterns from knowledge graph"""
        # Implementation based on your knowledge graph schema
        return {"patterns": [], "message": "Pattern detection not implemented"}
    
    async def _get_dependencies(self, params: Dict) -> Dict[str, Any]:
        """Get dependency analysis from knowledge graph"""
        # Implementation based on your knowledge graph schema
        return {"dependencies": [], "message": "Dependency analysis not implemented"}
    
    async def _get_architecture(self, params: Dict) -> Dict[str, Any]:
        """Get architecture insights from knowledge graph"""
        # Implementation based on your knowledge graph schema
        return {"architecture": {}, "message": "Architecture analysis not implemented"}


class FileStructureAnalyzerTool(BaseAgentTool):
    """Tool for analyzing file structure from protobuf"""
    
    def __init__(self):
        super().__init__(
            tool_name="analyze_file_structure",
            tool_description="Analyze file structure from protobuf for documentation generation"
        )
    
    async def execute(self, file_structure: List[Dict[str, Any]], max_depth: int = 3, **kwargs) -> Dict[str, Any]:
        """Analyze file structure"""
        if not file_structure:
            return {"error": "No file structure provided"}
        
        analysis = {
            "total_files": self._count_files(file_structure),
            "total_directories": self._count_directories(file_structure),
            "file_types": self._categorize_files(file_structure),
            "directory_depth": self._calculate_depth(file_structure),
            "key_directories": self._identify_key_directories(file_structure),
            "structure_tree": self._build_tree_representation(file_structure, max_depth)
        }
        
        return analysis
    
    def _count_files(self, structure: List[Dict], count: int = 0) -> int:
        """Count total files in structure"""
        for item in structure:
            if item.get('type') == 'FILE' or item.get('type') == 1:  # FILE type
                count += 1
            if 'children' in item:
                count = self._count_files(item['children'], count)
        
        return count
    
    def _count_directories(self, structure: List[Dict], count: int = 0) -> int:
        """Count total directories in structure"""
        for item in structure:
            if item.get('type') == 'DIRECTORY' or item.get('type') == 0:  # DIRECTORY type
                count += 1
            if 'children' in item:
                count = self._count_directories(item['children'], count)
        
        return count
    
    def _categorize_files(self, structure: List[Dict]) -> Dict[str, int]:
        """Categorize files by extension"""
        categories = {}
        
        for item in structure:
            if item.get('type') in ['FILE', 1]:
                path = item.get('path', '')
                if '.' in path:
                    ext = path.split('.')[-1].lower()
                    categories[ext] = categories.get(ext, 0) + 1
            
            if 'children' in item:
                child_cats = self._categorize_files(item['children'])
                for ext, count in child_cats.items():
                    categories[ext] = categories.get(ext, 0) + count
        
        return dict(sorted(categories.items(), key=lambda x: x[1], reverse=True)[:10])
    
    def _calculate_depth(self, structure: List[Dict], current_depth: int = 0, max_depth: int = 0) -> int:
        """Calculate maximum directory depth"""
        max_depth = max(max_depth, current_depth)
        
        for item in structure:
            if item.get('type') in ['DIRECTORY', 0] and 'children' in item:
                depth = self._calculate_depth(item['children'], current_depth + 1, max_depth)
                max_depth = max(max_depth, depth)
        
        return max_depth
    
    def _identify_key_directories(self, structure: List[Dict]) -> List[str]:
        """Identify key directories (src, test, docs, etc.)"""
        key_dirs = ['src', 'lib', 'app', 'test', 'tests', 'docs', 'examples', 'bin', 'config']
        found = []
        
        for item in structure:
            if item.get('type') in ['DIRECTORY', 0]:
                path = item.get('path', '')
                dir_name = path.split('/')[-1].lower() if '/' in path else path.lower()
                
                if dir_name in key_dirs:
                    found.append(path)
            
            if 'children' in item:
                found.extend(self._identify_key_directories(item['children']))
        
        return list(set(found))
    
    def _build_tree_representation(self, structure: List[Dict], max_depth: int, current_depth: int = 0) -> List[Dict]:
        """Build tree representation for documentation"""
        if current_depth >= max_depth:
            return []
        
        tree = []
        for item in structure:
            node = {
                "name": item.get('path', '').split('/')[-1] if '/' in item.get('path', '') else item.get('path', ''),
                "type": item.get('type'),
                "path": item.get('path'),
                "depth": current_depth
            }
            
            if 'children' in item and item['children']:
                node["children"] = self._build_tree_representation(
                    item['children'], max_depth, current_depth + 1
                )
            
            tree.append(node)
        
        return tree


class ChangeImpactAnalyzerTool(BaseAgentTool):
    """Tool for analyzing impact of file changes in UpdateTask"""
    
    def __init__(self):
        super().__init__(
            tool_name="analyze_change_impact",
            tool_description="Analyze impact of file changes for README updates"
        )
    
    async def execute(self, file_changes: List[Dict], commits: List[Dict], 
                     repository_context: Dict, **kwargs) -> Dict[str, Any]:
        """Analyze impact of changes"""
        if not file_changes:
            return {"message": "No changes to analyze"}
        
        analysis = {
            "changed_files_summary": self._summarize_changes(file_changes),
            "commits_summary": self._summarize_commits(commits),
            "impact_areas": self._identify_impact_areas(file_changes),
            "readme_implications": self._determine_readme_implications(file_changes, repository_context),
            "suggested_focus": self._suggest_focus_areas(file_changes)
        }
        
        return analysis
    
    def _summarize_changes(self, file_changes: List[Dict]) -> Dict[str, Any]:
        """Summarize file changes"""
        summary = {
            "total": len(file_changes),
            "by_status": {
                "ADDED": 0,
                "MODIFIED": 0,
                "DELETED": 0,
                "RENAMED": 0
            },
            "by_extension": {},
            "largest_changes": []
        }
        
        for change in file_changes:
            # Count by status
            status = change.get('status')
            if status in summary["by_status"]:
                summary["by_status"][status] += 1
            
            # Count by extension
            filename = change.get('filename', '')
            if '.' in filename:
                ext = filename.split('.')[-1].lower()
                summary["by_extension"][ext] = summary["by_extension"].get(ext, 0) + 1
            
            # Track largest changes
            additions = change.get('additions', 0)
            deletions = change.get('deletions', 0)
            total_change = additions + deletions
            
            if total_change > 0:
                summary["largest_changes"].append({
                    "filename": filename,
                    "additions": additions,
                    "deletions": deletions,
                    "total": total_change
                })
        
        # Sort largest changes
        summary["largest_changes"].sort(key=lambda x: x["total"], reverse=True)
        summary["largest_changes"] = summary["largest_changes"][:5]  # Top 5
        
        return summary
    
    def _summarize_commits(self, commits: List[Dict]) -> Dict[str, Any]:
        """Summarize commit information"""
        if not commits:
            return {"total": 0, "messages": []}
        
        commit_messages = []
        authors = set()
        
        for commit in commits:
            message = commit.get('message', '')
            if message:
                # Extract first line (subject)
                first_line = message.split('\n')[0].strip()
                commit_messages.append(first_line[:100])  # Truncate
            
            author = commit.get('author', {})
            if isinstance(author, dict) and author.get('login'):
                authors.add(author['login'])
        
        return {
            "total": len(commits),
            "unique_authors": len(authors),
            "sample_messages": commit_messages[:5],  # First 5 commit messages
            "time_range": self._get_commit_time_range(commits)
        }
    
    def _get_commit_time_range(self, commits: List[Dict]) -> Optional[str]:
        """Get time range of commits"""
        if not commits:
            return None
        
        timestamps = []
        for commit in commits:
            timestamp = commit.get('timestamp')
            if timestamp:
                timestamps.append(timestamp)
        
        if not timestamps:
            return None
        
        # Sort and get range
        sorted_times = sorted(timestamps)
        return f"{sorted_times[0]} to {sorted_times[-1]}"
    
    def _identify_impact_areas(self, file_changes: List[Dict]) -> List[str]:
        """Identify impact areas based on changed files"""
        impact_areas = set()
        
        # Map file patterns to impact areas
        area_patterns = {
            "API": ['.py', '.js', '.ts', '.java', '.go', '.rs'],
            "Configuration": ['.json', '.yaml', '.yml', '.toml', '.ini', '.env'],
            "Documentation": ['.md', '.rst', '.txt', 'README'],
            "Testing": ['test_', '_test.', 'spec.', '.test.', '/test/', '/tests/'],
            "Build/Deploy": ['Dockerfile', 'docker-compose', 'Makefile', 'package.json', 'requirements.txt'],
            "Frontend": ['.html', '.css', '.jsx', '.tsx', '.vue', '.svelte'],
            "Database": ['.sql', '.mongo', '.redis']
        }
        
        for change in file_changes:
            filename = change.get('filename', '').lower()
            
            for area, patterns in area_patterns.items():
                for pattern in patterns:
                    if pattern.startswith('.') and filename.endswith(pattern):
                        impact_areas.add(area)
                        break
                    elif pattern in filename:
                        impact_areas.add(area)
                        break
        
        return list(impact_areas)
    
    def _determine_readme_implications(self, file_changes: List[Dict], repo_context: Dict) -> List[str]:
        """Determine implications for README updates"""
        implications = []
        repo_language = repo_context.get('language', '').lower()
        
        # Check for dependency changes
        dep_files = ['package.json', 'requirements.txt', 'Pipfile', 'Cargo.toml', 'go.mod']
        for change in file_changes:
            filename = change.get('filename', '')
            if any(dep_file in filename for dep_file in dep_files):
                implications.append("Dependencies updated - update installation instructions")
                break
        
        # Check for configuration changes
        config_patterns = ['config/', 'settings.', '.env', 'configuration.']
        for change in file_changes:
            filename = change.get('filename', '')
            if any(pattern in filename for pattern in config_patterns):
                implications.append("Configuration changed - update configuration section")
                break
        
        # Check for API/interface changes
        if repo_language == 'python':
            api_files = ['__init__.py', 'api.py', 'interface.', 'routes.']
            for change in file_changes:
                filename = change.get('filename', '')
                if any(pattern in filename for pattern in api_files):
                    implications.append("API changed - update usage examples and API reference")
                    break
        
        # Check for new features
        feature_patterns = ['feature/', 'feat/', 'adds ', 'implements ']
        for change in file_changes:
            if change.get('status') == 'ADDED':
                filename = change.get('filename', '')
                for pattern in feature_patterns:
                    if pattern in filename.lower():
                        implications.append("New feature added - update features list")
                        break
        
        return implications if implications else ["Minor updates - consider refreshing examples"]
    
    def _suggest_focus_areas(self, file_changes: List[Dict]) -> List[str]:
        """Suggest focus areas for README updates"""
        focus_areas = []
        
        # Analyze changed files to suggest focus
        added_files = [f for f in file_changes if f.get('status') == 'ADDED']
        modified_files = [f for f in file_changes if f.get('status') == 'MODIFIED']
        
        if added_files:
            focus_areas.append("Document new files and their purpose")
        
        if modified_files:
            # Check if core files were modified
            core_patterns = ['main.', 'app.', 'index.', 'core/', 'src/main']
            for file in modified_files:
                filename = file.get('filename', '')
                if any(pattern in filename for pattern in core_patterns):
                    focus_areas.append("Update core functionality documentation")
                    break
            
            # Check for example files
            example_patterns = ['example', 'demo', 'sample', 'tutorial']
            for file in modified_files:
                filename = file.get('filename', '')
                if any(pattern in filename.lower() for pattern in example_patterns):
                    focus_areas.append("Refresh examples and tutorials")
                    break
        
        return focus_areas if focus_areas else ["General updates and maintenance"]


class ReadmeValidatorTool(BaseAgentTool):
    """Tool for validating README quality and completeness"""
    
    def __init__(self):
        super().__init__(
            tool_name="validate_readme",
            tool_description="Validate README quality, completeness, and adherence to configuration"
        )
    
    async def execute(self, readme_content: str, repository_context: Dict, 
                     task_type: str, documentation_config: Optional[Dict] = None, **kwargs) -> Dict[str, Any]:
        """Validate README against requirements and configuration"""
        try:
            validation = {
                "passed": True,
                "score": 0.0,
                "issues": [],
                "warnings": [],
                "suggestions": []
            }
            
            if not readme_content:
                validation["passed"] = False
                validation["issues"].append("Empty README content")
                return validation
            
            # Basic validation
            self._validate_basics(readme_content, validation)
            
            # Check required sections
            self._validate_required_sections(readme_content, validation)
            
            # Check configuration compliance
            if documentation_config:
                self._validate_config_compliance(readme_content, documentation_config, validation)
            
            # Task-specific validation
            self._validate_task_specific(readme_content, task_type, repository_context, validation)
            
            # Calculate score
            validation["score"] = self._calculate_score(validation)
            
            # Determine pass/fail
            if validation["score"] < 0.6 or len(validation["issues"]) > 3:
                validation["passed"] = False
            
            return validation
            
        except Exception as e:
            return {"error": str(e), "passed": False, "score": 0.0}
    
    def _validate_basics(self, content: str, validation: Dict) -> None:
        """Validate basic README requirements"""
        # Check length
        word_count = len(content.split())
        if word_count < 200:
            validation["warnings"].append(f"README might be too brief ({word_count} words)")
        elif word_count > 3000:
            validation["warnings"].append(f"README might be too long ({word_count} words)")
        
        # Check for code examples
        if '```' not in content:
            validation["suggestions"].append("Add code examples with markdown code blocks")
        
        # Check for links
        import re
        links = re.findall(r'\[.*?\]\(.*?\)', content)
        if len(links) < 3:
            validation["suggestions"].append("Add more internal and external links")
        
        # Check for emojis
        import re
        emoji_pattern = re.compile(
            r'[\U0001F600-\U0001F64F\U0001F300-\U0001F5FF\U0001F680-\U0001F6FF\U0001F700-\U0001F77F]'
        )
        emojis = emoji_pattern.findall(content)
        if len(emojis) < 3:
            validation["suggestions"].append("Consider adding emojis to section headers")
    
    def _validate_required_sections(self, content: str, validation: Dict) -> None:
        """Validate required sections are present"""
        content_lower = content.lower()
        required_sections = [
            "overview", "installation", "usage", "contributing"
        ]
        
        missing = []
        for section in required_sections:
            if section not in content_lower:
                missing.append(section)
        
        if missing:
            validation["issues"].append(f"Missing required sections: {', '.join(missing)}")
    
    def _validate_config_compliance(self, content: str, config: Dict, validation: Dict) -> None:
        """Validate compliance with documentation configuration"""
        # Check tone
        tone = config.get('tone', 'technical')
        if tone == 'friendly' and not self._is_friendly_tone(content):
            validation["suggestions"].append("Consider making tone more friendly as configured")
        elif tone == 'concise' and len(content.split()) > 1000:
            validation["warnings"].append("Content may be too long for 'concise' tone configuration")
        
        # Check for diagrams
        if config.get('include_diagrams', False):
            if '```mermaid' not in content and 'flowchart' not in content.lower():
                validation["suggestions"].append("Consider adding diagrams as configured")
        
        # Check for examples
        if config.get('include_examples', True):
            example_indicators = ['example', 'usage', '```python', '```javascript', '```java']
            if not any(indicator in content.lower() for indicator in example_indicators):
                validation["suggestions"].append("Add usage examples as configured")
    
    def _validate_task_specific(self, content: str, task_type: str, repo_context: Dict, validation: Dict) -> None:
        """Validate task-specific requirements"""
        repo_language = repo_context.get('language', '').lower()
        
        # For initialization tasks
        if task_type == 'initialize':
            if 'getting started' not in content.lower() and 'quick start' not in content.lower():
                validation["suggestions"].append("Add getting started section for new users")
        
        # For update tasks
        if task_type == 'update':
            if 'changelog' not in content.lower() and 'what\'s new' not in content.lower():
                validation["suggestions"].append("Consider adding changelog for updates")
        
        # Language-specific validations
        if repo_language == 'python':
            if 'pip install' not in content and 'python -m pip' not in content:
                validation["suggestions"].append("Add Python-specific installation instructions")
        elif repo_language == 'javascript':
            if 'npm install' not in content and 'yarn add' not in content:
                validation["suggestions"].append("Add JavaScript-specific installation instructions")
    
    def _is_friendly_tone(self, content: str) -> bool:
        """Check if content has friendly tone"""
        friendly_words = ['welcome', 'thanks', 'please', 'happy', 'enjoy', 'easy', 'simple']
        content_lower = content.lower()
        
        friendly_count = sum(1 for word in friendly_words if word in content_lower)
        return friendly_count >= 3
    
    def _calculate_score(self, validation: Dict) -> float:
        """Calculate validation score"""
        score = 1.0
        
        # Deductions for issues
        score -= 0.1 * len(validation.get('issues', []))
        
        # Smaller deductions for warnings
        score -= 0.05 * len(validation.get('warnings', []))
        
        # Bonus for having content
        if not validation.get('issues'):
            score += 0.1
        
        return max(0.0, min(1.0, score))