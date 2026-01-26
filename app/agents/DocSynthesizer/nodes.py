from typing import Dict, Any, List, Optional
import json
from datetime import datetime, timezone

from langchain_core.messages import SystemMessage, HumanMessage
from ..base.nodes import BaseNode, BaseConditionalNode
from .state import ReadmeAgentState


class TaskAnalysisNode(BaseNode):
    """Analyzes protobuf task to extract key information."""
    
    async def execute(self, state: ReadmeAgentState) -> Dict[str, Any]:
        task = state.current_task
        if not task:
            raise ValueError("No task provided to README agent")
        
        task_tool = self.get_tool(0)
        if not task_tool:
            raise ValueError("ProtobufTaskAnalyzerTool not available")
        
        task_analysis = await task_tool.func(
            task_data=task.raw_data if hasattr(task, 'raw_data') else task,
            extract_key_info=True
        )
        
        state.task_analysis = task_analysis
        state.task_type = task_analysis.get('task_type', 'unknown')
        state.repository_context = task_analysis.get('repository_info', {})
        
        if 'structure' in task_analysis:
            state.file_structure = task_analysis['structure']
        if 'package_info' in task_analysis:
            state.package_info = task_analysis['package_info']
        if 'config' in task_analysis:
            state.documentation_config = task_analysis['config']
        
        self.add_to_intermediate_results(state, "task_analysis", {
            "task_type": state.task_type,
            "repository": state.repository_context.get('full_name'),
        })
        
        return {
            "task_analysis": task_analysis,
            "task_type": state.task_type,
            "repository_context": state.repository_context
        }


class KnowledgeGraphQueryNode(BaseNode):
    """Queries knowledge graph for repository insights."""
    
    async def execute(self, state: ReadmeAgentState) -> Dict[str, Any]:
        kg_tool = self.get_tool(1)
        if not kg_tool:
            return {"knowledge_graph_data": {}}
        
        repo_name = state.repository_context.get('full_name')
        if not repo_name:
            return {"knowledge_graph_data": {}}
        
        try:
            kg_data = await kg_tool.func(
                query_type="repository_insights",
                params={
                    "repository_full_name": repo_name,
                    "include_relationships": True,
                    "include_patterns": True,
                    "include_dependencies": True
                }
            )
            
            state.knowledge_graph_data = kg_data
            self.add_to_intermediate_results(state, "knowledge_graph_query", {
                "data_points": len(kg_data.get('entities', [])),
            })
            
            return {"knowledge_graph_data": kg_data}
            
        except Exception as e:
            print(f"Knowledge graph query failed: {e}")
            return {"knowledge_graph_data": {}, "error": str(e)}


class ChangeAnalysisNode(BaseNode):
    """Analyzes file changes for update tasks."""
    
    async def execute(self, state: ReadmeAgentState) -> Dict[str, Any]:
        if state.task_type != 'update':
            return {"changes_analysis": {}}
        
        change_tool = self.get_tool(3)
        if not change_tool:
            return {"changes_analysis": {}}
        
        changes = state.task_analysis.get('changed_files', [])
        commits = state.task_analysis.get('commits', [])
        
        if not changes:
            return {"changes_analysis": {"message": "No changes to analyze"}}
        
        changes_analysis = await change_tool.func(
            file_changes=changes,
            commits=commits,
            repository_context=state.repository_context
        )
        
        state.changes_analysis = changes_analysis
        self.add_to_intermediate_results(state, "changes_analysis", {
            "files_changed": len(changes),
            "commits_analyzed": len(commits),
        })
        
        return {"changes_analysis": changes_analysis}


class OutlineGenerationNode(BaseNode):
    """Generates README outline based on task analysis."""
    
    async def execute(self, state: ReadmeAgentState) -> Dict[str, Any]:
        outline_prompt = self._build_outline_prompt(state)
        
        messages = [
            SystemMessage(content="Generate a comprehensive README outline based on the repository data."),
            HumanMessage(content=outline_prompt)
        ]
        
        response = await self.llm_provider.acomplete(messages)
        state.readme_outline = response.content
        state.readme_outline_structured = self._parse_outline(response.content)
        
        self.add_to_intermediate_results(state, "outline_generation", {
            "outline_preview": state.readme_outline[:200] + "..." if state.readme_outline else "",
        })
        
        return {
            "readme_outline": state.readme_outline,
            "readme_outline_structured": state.readme_outline_structured
        }
    
    def _build_outline_prompt(self, state: ReadmeAgentState) -> str:
        repo_info = state.repository_context
        pkg_info = state.package_info
        changes = state.changes_analysis
        
        prompt_parts = []
        prompt_parts.append(f"Repository: {repo_info.get('full_name', 'Unknown')}")
        prompt_parts.append(f"Description: {repo_info.get('description', 'No description')}")
        prompt_parts.append(f"Language: {repo_info.get('language', 'Unknown')}")
        prompt_parts.append(f"\nTask Type: {state.task_type.upper()}")
        
        if pkg_info:
            prompt_parts.append("\nDependencies:")
            for dep_type, deps in pkg_info.items():
                if deps and isinstance(deps, dict):
                    prompt_parts.append(f"  {dep_type}: {list(deps.keys())[:5]}...")
        
        if changes and state.task_type == 'update':
            prompt_parts.append("\nRecent Changes:")
            if 'changed_files_summary' in changes:
                prompt_parts.append(f"  Files changed: {changes['changed_files_summary']}")
            if 'impact_areas' in changes:
                prompt_parts.append(f"  Impact areas: {', '.join(changes['impact_areas'][:3])}")
        
        if state.knowledge_graph_data:
            kg = state.knowledge_graph_data
            prompt_parts.append("\nKnowledge Graph Insights:")
            if 'entity_count' in kg:
                prompt_parts.append(f"  Entities: {kg.get('entity_count', 0)}")
            if 'relationships' in kg:
                prompt_parts.append(f"  Relationships: {len(kg.get('relationships', []))}")
        
        if state.documentation_config:
            config = state.documentation_config
            prompt_parts.append("\nDocumentation Configuration:")
            prompt_parts.append(f"  Tone: {config.get('tone', 'technical')}")
            prompt_parts.append(f"  Include diagrams: {config.get('include_diagrams', False)}")
            prompt_parts.append(f"  Include examples: {config.get('include_examples', True)}")
        
        return '\n'.join(prompt_parts)
    
    def _parse_outline(self, outline_text: str) -> List[Dict[str, Any]]:
        sections = []
        lines = outline_text.split('\n')
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            if line.startswith('# '):
                sections.append({
                    "level": 1,
                    "title": line[2:],
                    "emoji": self._extract_emoji(line[2:]),
                    "description": ""
                })
            elif line.startswith('## '):
                sections.append({
                    "level": 2,
                    "title": line[3:],
                    "emoji": self._extract_emoji(line[3:]),
                    "description": ""
                })
            elif line.startswith('- ') or line.startswith('* '):
                if sections:
                    sections[-1]["description"] += line[2:] + " "
        
        return sections
    
    def _extract_emoji(self, text: str) -> Optional[str]:
        import re
        emoji_pattern = re.compile(
            r'[\U0001F600-\U0001F64F\U0001F300-\U0001F5FF\U0001F680-\U0001F6FF\U0001F700-\U0001F77F]'
        )
        matches = emoji_pattern.findall(text)
        return matches[0] if matches else None


class ReadmeWritingNode(BaseNode):
    """Writes complete README content."""
    
    async def execute(self, state: ReadmeAgentState) -> Dict[str, Any]:
        context = self._build_readme_context(state)
        
        messages = [
            SystemMessage(content=self._get_system_prompt()),
            HumanMessage(content=f"""
            Generate a complete README.md file based on the following context.
            
            Repository: {state.repository_context.get('full_name', 'Unknown')}
            Description: {state.repository_context.get('description', 'No description')}
            
            CONTEXT:
            {json.dumps(context, indent=2)}
            
            OUTLINE:
            {state.readme_outline}
            
            Generate professional README content with:
            1. Appropriate emojis in section headers
            2. Code examples from key files
            3. Installation instructions based on package info
            4. Usage examples
            5. Configuration guidelines
            6. Contribution instructions
            7. Changelog if commits available
            8. Links to relevant files
            
            Tone: {state.documentation_config.get('tone', 'technical') if state.documentation_config else 'technical'}
            Language: {state.documentation_config.get('language', 'en') if state.documentation_config else 'en'}
            """)
        ]
        
        response = await self.llm_provider.acomplete(messages)
        state.readme_content = response.content
        state.readme_sections = self._parse_into_sections(state.readme_content)
        
        state.readme_metadata = {
            "generated_from": state.task_type,
            "repository": state.repository_context.get('full_name'),
            "agent_version": "1.0.0",
            "model": self.llm_provider.model_name,
            "config": state.documentation_config
        }
        
        self.add_to_intermediate_results(state, "readme_generation", {
            "section_count": len(state.readme_sections),
            "word_count": len(state.readme_content.split()),
        })
        
        return {
            "readme_content": state.readme_content,
            "readme_sections": state.readme_sections,
            "readme_metadata": state.readme_metadata
        }
    
    def _get_system_prompt(self) -> str:
        return """You are a README documentation specialist for DocSynthesizer. 
        Generate comprehensive READMEs based on repository data from protobuf tasks.
        
        Guidelines:
        1. Analyze repository structure from FileStructure and key files
        2. Extract dependencies from PackageInfo
        3. For updates, focus on changed files and recent commits
        4. Generate appropriate sections with emojis
        5. Include installation, usage, API reference if available
        6. Consider tone and language from DocumentationConfig
        
        Required sections with emojis:
        📖 Project Overview
        ✨ Features & Capabilities
        🚀 Quick Start & Installation
        🛠️ Usage & Examples
        📦 Dependencies & Requirements
        🔧 Configuration
        🏗️ Architecture (if available)
        🤝 Contributing
        📄 API Reference (if applicable)
        ❤️ Acknowledgements
        📝 Changelog (from commits)
        
        Generate professional documentation that helps users understand and use the project."""
    
    def _build_readme_context(self, state: ReadmeAgentState) -> Dict[str, Any]:
        context = {
            "repository": state.repository_context,
            "task_type": state.task_type,
            "package_info": state.package_info,
            "documentation_config": state.documentation_config,
            "has_knowledge_graph": bool(state.knowledge_graph_data),
            "has_changes_analysis": bool(state.changes_analysis)
        }
        
        highlights = []
        if state.repository_context.get('stargazers_count', 0) > 100:
            highlights.append(f"Popular project with {state.repository_context['stargazers_count']} stars")
        
        if state.package_info and 'dependencies' in state.package_info:
            deps = state.package_info['dependencies']
            if isinstance(deps, dict) and len(deps) > 10:
                highlights.append(f"Complex dependency tree ({len(deps)} dependencies)")
        
        if state.changes_analysis and state.task_type == 'update':
            changes = state.changes_analysis.get('changed_files', [])
            if len(changes) > 5:
                highlights.append(f"Significant update with {len(changes)} changed files")
        
        context["highlights"] = highlights
        return context
    
    def _parse_into_sections(self, content: str) -> Dict[str, str]:
        sections = {}
        current_section = "header"
        current_content = []
        
        for line in content.split('\n'):
            if line.startswith('# '):
                if current_content:
                    sections[current_section] = '\n'.join(current_content)
                current_section = line[2:].strip().lower()
                current_content = [line]
            elif line.startswith('## '):
                if current_content:
                    sections[current_section] = '\n'.join(current_content)
                current_section = line[3:].strip().lower()
                current_content = [line]
            else:
                current_content.append(line)
        
        if current_content:
            sections[current_section] = '\n'.join(current_content)
        
        return sections


class ValidationNode(BaseNode):
    """Validates README quality and completeness."""
    
    async def execute(self, state: ReadmeAgentState) -> Dict[str, Any]:
        validator_tool = self.get_tool(4)
        
        if not validator_tool:
            state.validation_results = {
                "passed": True,
                "score": 0.8,
                "warnings": ["Full validation not available"]
            }
            return {"validation_results": state.validation_results}
        
        validation_result = await validator_tool.func(
            readme_content=state.readme_content,
            repository_context=state.repository_context,
            task_type=state.task_type,
            documentation_config=state.documentation_config
        )
        
        state.validation_results = validation_result
        state.quality_score = validation_result.get('score', 0.0)
        
        self.add_to_intermediate_results(state, "validation", {
            "score": state.quality_score,
            "passed": validation_result.get('passed', False),
        })
        
        return {"validation_results": validation_result}


class FinalizeNode(BaseNode):
    """Finalizes README and prepares output."""
    
    async def execute(self, state: ReadmeAgentState) -> Dict[str, Any]:
        final_readme = self._format_final_readme(state.readme_content)
        
        documentation_file = {
            "path": "README.md",
            "content": final_readme,
            "format": "MARKDOWN",
            "doc_type": "README",
            "is_main_readme": True,
            "metadata": {
                **state.readme_metadata,
                "validation_score": state.quality_score,
                "section_count": len(state.readme_sections),
                "generation_time": datetime.now(timezone.utc).isoformat(),
                "task_id": state.current_task.task_id if state.current_task else "unknown"
            },
            "warnings": state.validation_results.get('warnings', [])
        }
        
        state.final_result = documentation_file
        state.metadata.update({
            "status": "completed",
            "quality_score": state.quality_score,
            "output_format": "MARKDOWN"
        })
        
        return {
            "documentation_file": documentation_file,
            "status": "completed",
            "quality_score": state.quality_score
        }
    
    def _format_final_readme(self, content: str) -> str:
        lines = content.split('\n')
        formatted_lines = []
        
        for i, line in enumerate(lines):
            formatted_lines.append(line)
            
            if line.startswith('#') and i < len(lines)-1 and lines[i+1].strip() != '':
                formatted_lines.append('')
            
            if line.strip().startswith('```') and i > 0 and lines[i-1].strip() != '':
                formatted_lines.insert(-1, '')
        
        return '\n'.join(formatted_lines)


class TaskTypeRoutingNode(BaseConditionalNode):
    """Routes workflow based on task type."""
    
    def evaluate(self, state: ReadmeAgentState) -> str:
        task_type = state.task_type.lower() if state.task_type else 'initialize'
        
        if task_type == 'initialize':
            return "initialize"
        elif task_type == 'update':
            return "update"
        elif task_type == 'regenerate':
            return "regenerate"
        else:
            return "initialize"


class ValidationRoutingNode(BaseConditionalNode):
    """Routes based on validation results."""
    
    def evaluate(self, state: ReadmeAgentState) -> str:
        validation = state.validation_results
        
        if not validation.get('passed', False):
            return "rewrite"
        
        if validation.get('score', 0) < 0.7:
            return "rewrite"
        
        content_lower = state.readme_content.lower()
        critical_sections = ['installation', 'usage', 'overview']
        
        missing_critical = [
            section for section in critical_sections 
            if section not in content_lower
        ]
        
        if missing_critical:
            return "rewrite"
        
        return "finalize"