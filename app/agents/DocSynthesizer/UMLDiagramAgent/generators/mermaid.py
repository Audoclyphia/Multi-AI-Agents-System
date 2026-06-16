# generators/mermaid.py
from .base import DiagramPromptBuilder
from ..prompts.mermaid import MERMAID_SYNTAX
from ..checker import check_mermaid_syntax
from ..sanitize import sanitize_mermaid
from ..prompts import (
    build_system_prompt as _build_mermaid_system,
    build_generation_prompt as _build_mermaid_generation,
    build_update_generation_prompt as _build_mermaid_update,
    build_validation_prompt as _build_mermaid_validation,
    build_render_fix_prompt as _build_mermaid_fix,
)

class MermaidGenerator(DiagramPromptBuilder):
    def build_system_prompt(self, spec, guidance):
        return _build_mermaid_system(spec, guidance)   # still uses MERMAID_SYNTAX internally

    def build_generation_prompt(self, spec, repository_context, context_data=None, memory_context="", syntax_rules="", cross_repo_topology=None, user_prompt=None):
        return _build_mermaid_generation(spec, repository_context, context_data, memory_context=memory_context, syntax_rules=syntax_rules, cross_repo_topology=cross_repo_topology, user_prompt=user_prompt)

    def build_update_generation_prompt(self, spec, repository_context, context_data, existing_content, memory_context="", syntax_rules="", cross_repo_topology=None, user_prompt=None):
        return _build_mermaid_update(spec, repository_context, context_data, existing_content, memory_context=memory_context, syntax_rules=syntax_rules, cross_repo_topology=cross_repo_topology, user_prompt=user_prompt)

    def build_validation_prompt(self, spec, diagram_content, context_data):
        return _build_mermaid_validation(spec, diagram_content, context_data)
    
    def build_render_fix_prompt(self, broken_diagram, error, diagram_type):
        return _build_mermaid_fix(broken_diagram, error, diagram_type)

    def sanitize(self, diagram_content, diagram_type):
        return sanitize_mermaid(diagram_content, diagram_type)

    async def check_syntax(self, diagram_content, diagram_type):
        import asyncio
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, check_mermaid_syntax, diagram_content, diagram_type)

