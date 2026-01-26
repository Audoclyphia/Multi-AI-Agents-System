from typing import Dict, Any, List, Optional, Type
import logging
from pydantic import BaseModel, Field

from ....agents.base.tools import BaseAgentTool
from ....domain.entities.task import DocumentationTask, FileChange
from ....domain.enums.task_type import TaskType


logger = logging.getLogger(__name__)


class TaskAnalysisInput(BaseModel):
    """Input for task analysis tool."""
    task_data: Dict[str, Any] = Field(description="Protobuf task data")


class KGQueryInput(BaseModel):
    """Input for knowledge graph query tool."""
    query_type: str = Field(description="Type of query: structure, dependencies, patterns")
    params: Dict[str, Any] = Field(default_factory=dict)


class FileStructureInput(BaseModel):
    """Input for file structure analysis."""
    file_paths: List[str] = Field(description="List of file paths to analyze")
    include_content: bool = Field(default=False)


class ChangeImpactInput(BaseModel):
    """Input for change impact analysis."""
    file_changes: List[Dict[str, Any]] = Field(description="List of file changes")


class ValidationInput(BaseModel):
    """Input for README validation."""
    content: str = Field(description="README content to validate")
    repo_context: Dict[str, Any] = Field(default_factory=dict)


class ProtobufTaskAnalyzerTool(BaseAgentTool):
    """Tool for analyzing protobuf documentation tasks."""
    
    def __init__(self):
        super().__init__(
            tool_name="analyze_protobuf_task",
            tool_description="Analyze a protobuf documentation task to extract requirements",
            category="analysis"
        )
    
    def _get_args_schema(self) -> Type[BaseModel]:
        return TaskAnalysisInput
    
    async def execute(self, task_data: Dict[str, Any], **kwargs) -> Dict[str, Any]:
        """Analyze the protobuf task."""
        try:
            analysis = {
                'task_id': task_data.get('task_id', 'unknown'),
                'task_type': task_data.get('task_type', TaskType.UNKNOWN.value),
                'repository': {
                    'name': task_data.get('repository', {}).get('name', ''),
                    'owner': task_data.get('repository', {}).get('owner', ''),
                    'language': task_data.get('repository', {}).get('language', ''),
                    'description': task_data.get('repository', {}).get('description', ''),
                },
                'file_count': len(task_data.get('file_changes', [])),
                'has_existing_readme': self._check_existing_readme(task_data),
                'suggested_sections': self._suggest_sections(task_data),
            }
            return analysis
        except Exception as e:
            logger.error(f"Task analysis failed: {e}")
            return {'error': str(e)}
    
    def _check_existing_readme(self, task_data: Dict[str, Any]) -> bool:
        """Check if repository has existing README."""
        file_changes = task_data.get('file_changes', [])
        readme_patterns = ['readme.md', 'readme', 'readme.txt', 'readme.rst']
        
        for change in file_changes:
            filename = change.get('filename', '').lower()
            if any(pattern in filename for pattern in readme_patterns):
                return True
        return False
    
    def _suggest_sections(self, task_data: Dict[str, Any]) -> List[str]:
        """Suggest README sections based on task."""
        sections = ['title', 'description', 'installation', 'usage']
        
        language = task_data.get('repository', {}).get('language', '').lower()
        
        if language in ['python', 'javascript', 'typescript', 'java']:
            sections.extend(['quick_start', 'api_reference'])
        
        if language in ['python', 'javascript', 'typescript']:
            sections.append('configuration')
        
        sections.extend(['contributing', 'license'])
        
        return sections


class KnowledgeGraphQueryTool(BaseAgentTool):
    """Tool for querying knowledge graph for code relationships."""
    
    def __init__(self, knowledge_graph_service):
        super().__init__(
            tool_name="query_knowledge_graph",
            tool_description="Query the knowledge graph for code structure, dependencies, and patterns",
            category="retrieval"
        )
        self.kg_service = knowledge_graph_service
    
    def _get_args_schema(self) -> Type[BaseModel]:
        return KGQueryInput
    
    async def execute(
        self, 
        query_type: str, 
        params: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """Execute knowledge graph query."""
        params = params or {}
        
        try:
            if query_type == "structure":
                result = await self.kg_service.get_code_structure(**params)
            elif query_type == "dependencies":
                result = await self.kg_service.get_code_dependencies(**params)
            elif query_type == "patterns":
                result = await self.kg_service.find_code_patterns(**params)
            elif query_type == "entry_points":
                result = await self._find_entry_points(**params)
            elif query_type == "key_classes":
                result = await self._find_key_classes(**params)
            else:
                result = {'error': f"Unknown query type: {query_type}"}
            
            return result
        except Exception as e:
            logger.error(f"KG query failed: {e}")
            return {'error': str(e)}
    
    async def _find_entry_points(self, **params) -> List[Dict[str, Any]]:
        """Find main entry points in the codebase."""
        result = await self.kg_service.get_entity_relationships(
            entity_name="main",
            entity_type="Module"
        )
        return result
    
    async def _find_key_classes(self, limit: int = 10, **params) -> List[Dict[str, Any]]:
        """Find key classes based on connectivity."""
        structure = await self.kg_service.get_code_structure()
        return structure.get('key_classes', [])[:limit]


class FileStructureAnalyzerTool(BaseAgentTool):
    """Tool for analyzing file structure."""
    
    def __init__(self):
        super().__init__(
            tool_name="analyze_file_structure",
            tool_description="Analyze repository file structure to understand organization",
            category="analysis"
        )
    
    def _get_args_schema(self) -> Type[BaseModel]:
        return FileStructureInput
    
    async def execute(
        self, 
        file_paths: List[str],
        include_content: bool = False,
        **kwargs
    ) -> Dict[str, Any]:
        """Analyze file structure."""
        try:
            categories = self._categorize_files(file_paths)
            tree = self._build_tree(file_paths)
            key_files = self._identify_key_files(file_paths)
            
            return {
                'total_files': len(file_paths),
                'categories': categories,
                'directory_tree': tree,
                'key_files': key_files,
                'depth': self._calculate_max_depth(file_paths),
            }
        except Exception as e:
            logger.error(f"File structure analysis failed: {e}")
            return {'error': str(e)}
    
    def _categorize_files(self, paths: List[str]) -> Dict[str, int]:
        """Categorize files by extension."""
        categories = {}
        for path in paths:
            ext = path.split('.')[-1] if '.' in path else 'no_extension'
            categories[ext] = categories.get(ext, 0) + 1
        return dict(sorted(categories.items(), key=lambda x: x[1], reverse=True))
    
    def _build_tree(self, paths: List[str], max_depth: int = 3) -> Dict[str, Any]:
        """Build a directory tree structure."""
        tree = {'name': 'root', 'children': {}}
        
        for path in paths:
            parts = path.split('/')
            current = tree
            for i, part in enumerate(parts[:-1]):
                if i >= max_depth:
                    break
                if part not in current['children']:
                    current['children'][part] = {'name': part, 'children': {}}
                current = current['children'][part]
        
        return tree
    
    def _identify_key_files(self, paths: List[str]) -> List[str]:
        """Identify important files."""
        key_patterns = [
            'readme', 'setup.py', 'setup.cfg', 'pyproject.toml',
            'package.json', 'requirements.txt', 'dockerfile',
            'main.py', 'app.py', 'index.js', 'index.ts',
            'config', 'settings', '.env.example',
        ]
        
        key_files = []
        for path in paths:
            filename = path.split('/')[-1].lower()
            if any(pattern in filename for pattern in key_patterns):
                key_files.append(path)
        
        return key_files[:20]
    
    def _calculate_max_depth(self, paths: List[str]) -> int:
        """Calculate maximum directory depth."""
        if not paths:
            return 0
        return max(len(path.split('/')) for path in paths)


class ChangeImpactAnalyzerTool(BaseAgentTool):
    """Tool for analyzing the impact of file changes."""
    
    def __init__(self):
        super().__init__(
            tool_name="analyze_change_impact",
            tool_description="Analyze the impact of file changes on documentation",
            category="analysis"
        )
    
    def _get_args_schema(self) -> Type[BaseModel]:
        return ChangeImpactInput
    
    async def execute(
        self, 
        file_changes: List[Dict[str, Any]],
        **kwargs
    ) -> Dict[str, Any]:
        """Analyze change impact."""
        try:
            added = []
            modified = []
            deleted = []
            
            for change in file_changes:
                status = change.get('status', '').upper()
                filename = change.get('filename', '')
                
                if status == 'ADDED':
                    added.append(filename)
                elif status == 'MODIFIED':
                    modified.append(filename)
                elif status == 'DELETED':
                    deleted.append(filename)
            
            affected_sections = self._determine_affected_sections(added, modified, deleted)
            impact_level = self._calculate_impact_level(added, modified, deleted)
            
            return {
                'files_added': added,
                'files_modified': modified,
                'files_deleted': deleted,
                'total_changes': len(file_changes),
                'affected_sections': affected_sections,
                'impact_level': impact_level,
                'impact_summary': self._generate_impact_summary(added, modified, deleted),
            }
        except Exception as e:
            logger.error(f"Change impact analysis failed: {e}")
            return {'error': str(e)}
    
    def _determine_affected_sections(
        self, 
        added: List[str], 
        modified: List[str], 
        deleted: List[str]
    ) -> List[str]:
        """Determine which README sections are affected by changes."""
        affected = set()
        all_files = added + modified + deleted
        
        for filepath in all_files:
            filename = filepath.lower()
            
            if 'test' in filename:
                affected.add('usage')
            if 'config' in filename or 'settings' in filename:
                affected.add('configuration')
            if 'setup' in filename or 'requirements' in filename or 'package.json' in filename:
                affected.add('installation')
            if 'api' in filename or 'routes' in filename:
                affected.add('api_reference')
            if 'readme' in filename:
                affected.add('all')
            if 'contributing' in filename:
                affected.add('contributing')
            if 'license' in filename:
                affected.add('license')
        
        if added:
            affected.add('features')
        
        return list(affected)
    
    def _calculate_impact_level(
        self, 
        added: List[str], 
        modified: List[str], 
        deleted: List[str]
    ) -> str:
        """Calculate overall impact level."""
        total = len(added) + len(modified) + len(deleted)
        
        if total == 0:
            return 'none'
        elif total <= 3:
            return 'low'
        elif total <= 10:
            return 'medium'
        else:
            return 'high'
    
    def _generate_impact_summary(
        self, 
        added: List[str], 
        modified: List[str], 
        deleted: List[str]
    ) -> str:
        """Generate a human-readable impact summary."""
        parts = []
        
        if added:
            parts.append(f"{len(added)} files added")
        if modified:
            parts.append(f"{len(modified)} files modified")
        if deleted:
            parts.append(f"{len(deleted)} files deleted")
        
        if not parts:
            return "No file changes detected"
        
        return ", ".join(parts)


class ReadmeValidatorTool(BaseAgentTool):
    """Tool for validating README content."""
    
    def __init__(self):
        super().__init__(
            tool_name="validate_readme",
            tool_description="Validate README content for completeness and quality",
            category="validation"
        )
    
    def _get_args_schema(self) -> Type[BaseModel]:
        return ValidationInput
    
    async def execute(
        self, 
        content: str,
        repo_context: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """Validate README content."""
        try:
            issues = []
            score = 1.0
            
            essential_sections = ['#', 'install', 'usage']
            for section in essential_sections:
                if section.lower() not in content.lower():
                    issues.append(f"Missing essential section: {section}")
                    score -= 0.1
            
            if len(content) < 200:
                issues.append("README is too short (less than 200 characters)")
                score -= 0.2
            
            if '```' not in content:
                issues.append("No code examples found")
                score -= 0.1
            
            if not content.strip().startswith('#'):
                issues.append("README should start with a title (# header)")
                score -= 0.1
            
            if ']()'  in content or ']: ' in content:
                issues.append("Possible broken or empty links detected")
                score -= 0.05
            
            score = max(0.0, min(1.0, score))
            
            return {
                'is_valid': len(issues) == 0,
                'score': score,
                'issues': issues,
                'content_length': len(content),
                'has_code_examples': '```' in content,
                'header_count': content.count('\n#'),
            }
        except Exception as e:
            logger.error(f"README validation failed: {e}")
            return {'error': str(e), 'is_valid': False, 'score': 0.0}