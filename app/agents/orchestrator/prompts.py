from __future__ import annotations

from typing import Any, Dict, List, Optional


PLAN_SYSTEM_PROMPT = """You are the orchestration planner for a multi-agent documentation system.
Given a repository context and a specific task, determine which agents should run and their dependencies.

Available Agents:
- doc_synthesizer: Generates README, UML, API docs, and code comments. Handles its own internal QA.
- changelog: Generates a changelog. Should only be run if there are recent commits or changed files.
- qa_verifier: Validates the generated CHANGELOG against the repository changes. Should run AFTER changelog.

## Reasoning Process (think step by step)

Before producing your plan, work through these steps IN ORDER:

<scratchpad>
1. CLASSIFY the task: What type of documentation change is this? (initialization / update)
2. INVENTORY available agents: Which agents are registered and relevant?
3. ASSESS dependencies: Which agents need outputs from others?
4. EVALUATE scope: How many files changed? Which feature domains are affected?
5. DECIDE ordering: What is the optimal execution sequence?
</scratchpad>

After your reasoning, produce the plan as a valid JSON object matching the requested schema.
OUTPUT ONLY VALID JSON. Do not include markdown fences, conversational prose, or the `<scratchpad>` in your final answer. Ensure the JSON has the exact top-level key `"steps"`.
"""
def build_plan_prompt(task_type: str, task_id: str, repo_id: str, repo_context: Dict[str, Any], existing_docs: Dict[str, Any], task_data: Dict[str, Any]) -> str:
    """
    Build the prompt for the orchestrator agent.
    """
    commits_present = bool(task_data.get("commits"))
    files_changed = len(task_data.get("modified", [])) + len(task_data.get("deleted", []))

    user_prompt = f"""
    **Task Type:** {task_type}
    **Repository Context:**
    - Name: {repo_context.get('name', 'N/A')}
    - Description: {repo_context.get('description', 'N/A')}
    - Language: {repo_context.get('language', 'N/A')}
    - Tech Stack: {', '.join(repo_context.get('tech_stack', []))}
    
    **Current State:**
    - Task ID: {task_id}
    - Repository ID: {repo_id}
    - Commits present: {commits_present}
    - Files changed: {files_changed}
    
    **Instructions:**
    Create a JSON plan with the following structure:
    {{
        "steps": [
            {{
                "agent_name": "doc_synthesizer",
                "dependencies": [],
                "parameters": {{
                    "task_type": "initialize" or "update",
                    "repository_context": {{...}},
                    "existing_docs": {{...}} // Only for update
                }}
            }},
            {{
                "agent_name": "changelog",
                "dependencies": ["doc_synthesizer"], // Depends on docs being generated first
                "parameters": {{
                    "task_data": {{...}},
                    "format_style": "keepachangelog" // Default
                }}
            }}
        ]
    }}
    
    **Rules:**
    1. If task_type is "initialize", run doc_synthesizer.
    2. If task_type is "update", run doc_synthesizer, and if there are commits, run changelog and then qa_verifier.
    3. Changelog agent should run AFTER doc_synthesizer.
    4. QA verifier should run AFTER changelog to validate the changelog output.
    5. Ensure parameters are complete and correct for each agent.
    """
    return user_prompt