from typing import Dict, Any, List, Optional
import logging
import re

from langchain_core.messages import HumanMessage, AIMessage, SystemMessage

from ....agents.base.nodes import BaseWorkflowNode, ConditionalNode
from ....infrastructure.llm.provider import LLMProvider
from ....domain.enums.task_type import TaskType, DocumentationSection
from .state import ReadmeGraphState
from . import prompts


logger = logging.getLogger(__name__)


class TaskAnalysisNode(BaseWorkflowNode):
    """Node for analyzing the documentation task."""
    
    async def execute(self, state: ReadmeGraphState) -> ReadmeGraphState:
        """Analyze the incoming task."""
        self._log_execution(state, "Analyzing documentation task")
        
        repo_context = state.get('repository_context', {})
        repo = repo_context.get('repository', {})
        file_changes = state.get('file_changes', [])
        
        changes_text = self._format_file_changes(file_changes)
        repo_structure = repo_context.get('structure', {})
        structure_text = f"Files: {repo_structure.get('total_files', 'unknown')}"
        
        prompt = prompts.TASK_ANALYSIS_PROMPT.format(
            repo_name=repo.get('full_name', repo.get('name', 'Unknown')),
            repo_description=repo.get('description', 'No description available'),
            language=repo.get('language', 'Unknown'),
            task_type=state.get('task_type', TaskType.UNKNOWN).value,
            file_changes=changes_text,
            repo_structure=structure_text
        )
        
        messages = [
            SystemMessage(content=prompts.SYSTEM_PROMPT),
            HumanMessage(content=prompt)
        ]
        
        response = await self._call_llm(messages)
        
        state['messages'] = messages + [AIMessage(content=response)]
        state['intermediate_results'].append({
            'step': 'task_analysis',
            'analysis': response
        })
        state['metadata']['task_analyzed'] = True
        
        return state
    
    def _format_file_changes(self, file_changes: List[Any]) -> str:
        """Format file changes for prompt."""
        if not file_changes:
            return "No file changes"
        
        lines = []
        for fc in file_changes[:20]:
            if isinstance(fc, dict):
                filename = fc.get('filename', 'unknown')
                status = fc.get('status', 'unknown')
            else:
                filename = getattr(fc, 'filename', 'unknown')
                status = getattr(fc, 'status', 'unknown')
            lines.append(f"- {filename}: {status}")
        
        return "\n".join(lines)


class KnowledgeGraphQueryNode(BaseWorkflowNode):
    """Node for querying the knowledge graph."""
    
    async def execute(self, state: ReadmeGraphState) -> ReadmeGraphState:
        """Query knowledge graph for code structure."""
        self._log_execution(state, "Querying knowledge graph")
        
        kg_context = {
            'code_structure': {},
            'dependencies': [],
            'patterns': [],
            'entry_points': [],
            'key_classes': []
        }
        
        kg_tool = self._find_kg_tool()
        
        if kg_tool:
            try:
                kg_context['code_structure'] = await self._execute_tool(
                    kg_tool, 'structure', {}
                )
                kg_context['dependencies'] = await self._execute_tool(
                    kg_tool, 'dependencies', {'depth': 2}
                )
                kg_context['patterns'] = await self._execute_tool(
                    kg_tool, 'patterns', {'pattern_type': 'inheritance'}
                )
            except Exception as e:
                logger.warning(f"KG query failed: {e}")
        
        state['kg_context'] = kg_context
        state['intermediate_results'].append({
            'step': 'knowledge_graph_query',
            'nodes_found': kg_context.get('code_structure', {}).get('total_nodes', 0),
            'dependencies_found': len(kg_context.get('dependencies', []))
        })
        
        return state
    
    def _find_kg_tool(self) -> Optional[Any]:
        """Find the knowledge graph tool."""
        for tool in self.tools:
            if hasattr(tool, 'name') and 'knowledge_graph' in tool.name.lower():
                return tool
        return None
    
    async def _execute_tool(
        self, 
        tool: Any, 
        query_type: str, 
        params: Dict[str, Any]
    ) -> Any:
        """Execute a tool with error handling."""
        if hasattr(tool, 'execute'):
            return await tool.execute(query_type=query_type, params=params)
        elif hasattr(tool, 'ainvoke'):
            return await tool.ainvoke({'query_type': query_type, 'params': params})
        else:
            return await tool.arun(query_type=query_type, params=params)


class ChangeAnalysisNode(BaseWorkflowNode):
    """Node for analyzing file changes (for update tasks)."""
    
    async def execute(self, state: ReadmeGraphState) -> ReadmeGraphState:
        """Analyze file changes for documentation updates."""
        self._log_execution(state, "Analyzing file changes")
        
        file_changes = state.get('file_changes', [])
        
        added, modified, deleted = self._categorize_changes(file_changes)
        affected_sections = self._determine_affected_sections(added + modified + deleted)
        
        change_analysis = {
            'files_added': added,
            'files_modified': modified,
            'files_deleted': deleted,
            'impact_summary': self._generate_impact_summary(added, modified, deleted),
            'affected_sections': affected_sections
        }
        
        state['change_analysis'] = change_analysis
        state['intermediate_results'].append({
            'step': 'change_analysis',
            'total_changes': len(file_changes),
            'affected_sections': affected_sections
        })
        
        return state
    
    def _categorize_changes(
        self, 
        file_changes: List[Any]
    ) -> tuple[List[str], List[str], List[str]]:
        """Categorize file changes by status."""
        added = []
        modified = []
        deleted = []
        
        for change in file_changes:
            if isinstance(change, dict):
                filename = change.get('filename', '')
                status = change.get('status', '')
            else:
                filename = getattr(change, 'filename', '')
                status = getattr(change, 'status', '')
            
            status_upper = status.upper()
            if status_upper == 'ADDED':
                added.append(filename)
            elif status_upper == 'MODIFIED':
                modified.append(filename)
            elif status_upper == 'DELETED':
                deleted.append(filename)
        
        return added, modified, deleted
    
    def _determine_affected_sections(self, files: List[str]) -> List[str]:
        """Determine which README sections are affected."""
        affected = set()
        
        for filepath in files:
            filename = filepath.lower()
            
            if 'test' in filename:
                affected.add('usage')
            if 'config' in filename or 'settings' in filename:
                affected.add('configuration')
            if 'setup' in filename or 'requirements' in filename:
                affected.add('installation')
            if 'api' in filename or 'routes' in filename:
                affected.add('api_reference')
            if 'readme' in filename:
                affected.add('all')
        
        return list(affected)
    
    def _generate_impact_summary(
        self, 
        added: List[str], 
        modified: List[str], 
        deleted: List[str]
    ) -> str:
        """Generate impact summary."""
        parts = []
        if added:
            parts.append(f"{len(added)} added")
        if modified:
            parts.append(f"{len(modified)} modified")
        if deleted:
            parts.append(f"{len(deleted)} deleted")
        return ", ".join(parts) if parts else "No changes"


class OutlineGenerationNode(BaseWorkflowNode):
    """Node for generating README outline."""
    
    async def execute(self, state: ReadmeGraphState) -> ReadmeGraphState:
        """Generate README outline based on analysis."""
        self._log_execution(state, "Generating README outline")
        
        repo_context = state.get('repository_context', {})
        repo = repo_context.get('repository', {})
        kg_context = state.get('kg_context', {})
        
        prompt = prompts.OUTLINE_GENERATION_PROMPT.format(
            repo_name=repo.get('full_name', repo.get('name', 'Unknown')),
            purpose=self._extract_purpose(state),
            language=repo.get('language', 'Unknown'),
            key_components=self._format_key_components(kg_context),
            entry_points=kg_context.get('entry_points', []),
            key_classes=kg_context.get('key_classes', []),
            dependencies=kg_context.get('dependencies', [])[:10]
        )
        
        messages = state.get('messages', []) + [HumanMessage(content=prompt)]
        response = await self._call_llm(messages)
        
        outline = self._parse_outline(response)
        
        state['messages'] = messages + [AIMessage(content=response)]
        state['outline'] = outline
        state['intermediate_results'].append({
            'step': 'outline_generation',
            'sections_planned': outline.get('sections', [])
        })
        
        return state
    
    def _extract_purpose(self, state: ReadmeGraphState) -> str:
        """Extract purpose from analysis."""
        for result in state.get('intermediate_results', []):
            if result.get('step') == 'task_analysis':
                return result.get('analysis', '')[:500]
        return "Unknown purpose"
    
    def _format_key_components(self, kg_context: Dict[str, Any]) -> str:
        """Format key components from KG context."""
        structure = kg_context.get('code_structure', {})
        components = []
        
        node_counts = structure.get('node_counts', {})
        for node_type, count in list(node_counts.items())[:5]:
            components.append(f"{node_type}: {count}")
        
        return ", ".join(components) if components else "Unknown"
    
    def _parse_outline(self, response: str) -> Dict[str, Any]:
        """Parse outline from LLM response."""
        sections = []
        section_notes = {}
        
        default_sections = [
            'title', 'description', 'features', 'installation',
            'quick_start', 'usage', 'configuration', 'contributing', 'license'
        ]
        
        for section in default_sections:
            if section.lower() in response.lower():
                sections.append(section)
        
        if not sections:
            sections = default_sections
        
        return {
            'title': '',
            'sections': sections,
            'section_notes': section_notes
        }


class ReadmeWritingNode(BaseWorkflowNode):
    """Node for writing README content."""
    
    async def execute(self, state: ReadmeGraphState) -> ReadmeGraphState:
        """Write the README content."""
        self._log_execution(state, "Writing README content")
        
        repo_context = state.get('repository_context', {})
        repo = repo_context.get('repository', {})
        outline = state.get('outline', {})
        kg_context = state.get('kg_context', {})
        
        sections_content = {}
        
        for section in outline.get('sections', []):
            section_content = await self._write_section(
                section=section,
                repo=repo,
                kg_context=kg_context,
                previous_sections=sections_content,
                state=state
            )
            sections_content[section] = section_content
        
        readme_content = self._assemble_readme(sections_content, repo)
        
        state['generated_sections'] = sections_content
        state['readme_content'] = readme_content
        state['intermediate_results'].append({
            'step': 'readme_writing',
            'sections_written': list(sections_content.keys()),
            'total_length': len(readme_content)
        })
        
        return state
    
    async def _write_section(
        self,
        section: str,
        repo: Dict[str, Any],
        kg_context: Dict[str, Any],
        previous_sections: Dict[str, str],
        state: ReadmeGraphState
    ) -> str:
        """Write a single README section."""
        section_guidelines = prompts.SECTION_GUIDELINES.get(
            section, 
            f"Write the {section} section clearly and concisely."
        )
        
        prompt = prompts.SECTION_WRITING_PROMPT.format(
            section_name=section,
            repo_context=self._format_repo_context(repo, kg_context),
            section_requirements=section_guidelines,
            previous_sections=self._format_previous_sections(previous_sections),
            section_guidelines=section_guidelines
        )
        
        messages = [
            SystemMessage(content=prompts.SYSTEM_PROMPT),
            HumanMessage(content=prompt)
        ]
        
        response = await self._call_llm(messages)
        return response.strip()
    
    def _format_repo_context(
        self, 
        repo: Dict[str, Any], 
        kg_context: Dict[str, Any]
    ) -> str:
        """Format repository context for prompts."""
        return f"""
Repository: {repo.get('full_name', repo.get('name', 'Unknown'))}
Description: {repo.get('description', 'No description')}
Language: {repo.get('language', 'Unknown')}
Structure: {kg_context.get('code_structure', {}).get('total_nodes', 'unknown')} code elements
Dependencies: {len(kg_context.get('dependencies', []))} dependencies found
"""
    
    def _format_previous_sections(self, sections: Dict[str, str]) -> str:
        """Format previous sections for context."""
        if not sections:
            return "No previous sections"
        
        formatted = []
        for name, content in sections.items():
            preview = content[:200] + "..." if len(content) > 200 else content
            formatted.append(f"### {name}\n{preview}")
        
        return "\n\n".join(formatted)
    
    def _assemble_readme(
        self, 
        sections: Dict[str, str], 
        repo: Dict[str, Any]
    ) -> str:
        """Assemble final README from sections."""
        parts = []
        
        section_order = [
            'title', 'description', 'badges', 'features', 'installation',
            'quick_start', 'usage', 'api_reference', 'configuration',
            'architecture', 'contributing', 'license'
        ]
        
        for section in section_order:
            if section in sections and sections[section]:
                parts.append(sections[section])
        
        for section, content in sections.items():
            if section not in section_order and content:
                parts.append(content)
        
        return "\n\n".join(parts)


class ValidationNode(BaseWorkflowNode):
    """Node for validating README output."""
    
    async def execute(self, state: ReadmeGraphState) -> ReadmeGraphState:
        """Validate the generated README."""
        self._log_execution(state, "Validating README")
        
        readme_content = state.get('readme_content', '')
        repo_context = state.get('repository_context', {})
        repo = repo_context.get('repository', {})
        
        prompt = prompts.VALIDATION_PROMPT.format(
            readme_content=readme_content,
            repo_name=repo.get('full_name', repo.get('name', 'Unknown')),
            language=repo.get('language', 'Unknown')
        )
        
        messages = [
            SystemMessage(content=prompts.SYSTEM_PROMPT),
            HumanMessage(content=prompt)
        ]
        
        response = await self._call_llm(messages)
        
        score, issues = self._parse_validation_response(response)
        
        state['validation_score'] = score
        state['validation_issues'] = issues
        state['intermediate_results'].append({
            'step': 'validation',
            'score': score,
            'issues': issues
        })
        
        return state
    
    def _parse_validation_response(
        self, 
        response: str
    ) -> tuple[float, List[str]]:
        """Parse validation response from LLM."""
        score = 0.7
        issues = []
        
        score_match = re.search(r'SCORE:\s*([\d.]+)', response, re.IGNORECASE)
        if score_match:
            try:
                score = float(score_match.group(1))
                score = max(0.0, min(1.0, score))
            except ValueError:
                pass
        
        issues_match = re.search(
            r'ISSUES:\s*\n((?:[-*]\s*.+\n?)+)', 
            response, 
            re.IGNORECASE
        )
        if issues_match:
            issues_text = issues_match.group(1)
            issues = [
                line.strip().lstrip('-*').strip() 
                for line in issues_text.split('\n') 
                if line.strip()
            ]
        
        return score, issues


class FinalizeNode(BaseWorkflowNode):
    """Node for finalizing README output."""
    
    async def execute(self, state: ReadmeGraphState) -> ReadmeGraphState:
        """Finalize the README output."""
        self._log_execution(state, "Finalizing README")
        
        readme_content = state.get('readme_content', '')
        
        final_content = self._apply_final_formatting(readme_content)
        
        state['final_result'] = final_content
        state['metadata']['completed'] = True
        state['metadata']['final_length'] = len(final_content)
        state['metadata']['validation_score'] = state.get('validation_score', 0.0)
        
        state['intermediate_results'].append({
            'step': 'finalize',
            'content_length': len(final_content),
            'completed': True
        })
        
        return state
    
    def _apply_final_formatting(self, content: str) -> str:
        """Apply final formatting touches."""
        content = re.sub(r'\n{3,}', '\n\n', content)
        content = content.strip()
        
        if not content.startswith('#'):
            content = f"# Project\n\n{content}"
        
        return content


class TaskTypeRoutingNode(ConditionalNode):
    """Conditional node for routing based on task type."""
    
    def evaluate(self, state: ReadmeGraphState) -> str:
        """Evaluate task type and return route."""
        task_type = state.get('task_type', TaskType.UNKNOWN)
        
        if isinstance(task_type, str):
            task_type_str = task_type.lower()
        else:
            task_type_str = task_type.value.lower()
        
        if task_type_str == 'initialize':
            return 'initialize'
        elif task_type_str == 'update':
            return 'update'
        elif task_type_str == 'regenerate':
            return 'regenerate'
        else:
            return 'initialize'


class ValidationRoutingNode(ConditionalNode):
    """Conditional node for routing based on validation results."""
    
    def evaluate(self, state: ReadmeGraphState) -> str:
        """Evaluate validation and return route."""
        score = state.get('validation_score', 0.0)
        retry_count = state.get('retry_count', 0)
        max_retries = state.get('max_retries', 2)
        
        if score >= 0.7:
            return 'finalize'
        
        if retry_count < max_retries:
            state['retry_count'] = retry_count + 1
            return 'rewrite'
        
        return 'finalize'