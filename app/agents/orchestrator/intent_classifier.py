import logging
import re
from enum import Enum
from typing import Any, Dict, TYPE_CHECKING

if TYPE_CHECKING:
    from .state import OrchestratorState

logger = logging.getLogger(__name__)

# Valid orchestrator-level agent names
ORCHESTRATOR_AGENTS = {"doc_synthesizer", "changelog", "qa_verifier"}

# Mapping from sub-agent names (legacy format) to orchestrator agents
SUB_AGENT_TO_ORCHESTRATOR = {
    "readme": "doc_synthesizer",
    "api_documenter": "doc_synthesizer",
    "diagrams": "doc_synthesizer",
    "comments": "doc_synthesizer",
    "changelog_generator": "changelog",
}

# Keywords for detecting documentation types in feedback
DOC_KEYWORDS = {
    "readme": r"\breadme\b|\bread me\b",
    "api": r"\bapi\b|\bopenapi\b|\bswagger\b|\bendpoint\b|\bapi_documentation\.yaml\b",
    "diagram": r"\bdiagram\b|\buml\b|\bmermaid\b|\barchitecture\b|\bclass diagram\b|\bsequence diagram\b",
}
CHANGELOG_KEYWORDS = r"\bchangelog\b|\bchange log\b|\brelease notes\b|\bversion history\b"

class IntentType(str, Enum):
    DATA_QUERY = "data_query"       # Generate or update documentation
    SYSTEM_QUERY = "system_query"   # Config, status, metadata queries
    FEEDBACK = "feedback"           # QA re-run or user PR review comments

def _extract_targeted_agents(state: "OrchestratorState") -> list[str]:
    """Extract which orchestrator-level agents are targeted by the feedback.
    
    Parses feedback content to identify which documentation artifacts need regeneration.
    Maps sub-agent names (legacy format) to orchestrator-level agents.
    
    Returns a list of orchestrator agent names (e.g., ['doc_synthesizer', 'changelog']).
    """
    targeted = []
    
    # First, check if agent_feedback has explicit agent keys (legacy format)
    if state.get("agent_feedback") and isinstance(state["agent_feedback"], dict):
        agent_keys = [k for k in state["agent_feedback"].keys() if k != "feedback"]
        if agent_keys:
            logger.info("IntentClassifier: Found legacy agent keys in agent_feedback: %s", agent_keys)
            # Map legacy sub-agent names to orchestrator-level agents
            for key in agent_keys:
                orchestrator_agent = SUB_AGENT_TO_ORCHESTRATOR.get(key)
                if orchestrator_agent:
                    targeted.append(orchestrator_agent)
                else:
                    logger.warning(
                        "IntentClassifier: Unknown legacy agent key '%s', skipping. "
                        "Valid keys: %s",
                        key,
                        list(SUB_AGENT_TO_ORCHESTRATOR.keys())
                    )
            if targeted:
                return list(dict.fromkeys(targeted))  # Remove duplicates, preserve order
    
    # Otherwise, parse feedback content to infer targeted agents
    feedback_text = _get_feedback_text(state)
    
    if not feedback_text:
        logger.debug("IntentClassifier: No feedback text found for agent targeting")
        return []
    
    logger.info(
        "IntentClassifier: Parsing feedback content for agent targeting. "
        "Feedback length: %d chars, Preview: %s",
        len(feedback_text),
        feedback_text[:200]
    )
    
    feedback_lower = feedback_text.lower()
    
    # Check for documentation mentions using regex word boundaries
    doc_pattern = "|".join(DOC_KEYWORDS.values())
    if re.search(doc_pattern, feedback_lower, re.IGNORECASE):
        targeted.append("doc_synthesizer")
        logger.info("IntentClassifier: Detected documentation agent targeting from feedback")
    
    # Check for changelog mentions
    if re.search(CHANGELOG_KEYWORDS, feedback_lower, re.IGNORECASE):
        targeted.append("changelog")
        logger.info("IntentClassifier: Detected changelog agent targeting from feedback")
    
    # If no specific agents detected but feedback exists, default to doc_synthesizer
    if not targeted:
        logger.info(
            "IntentClassifier: No specific agents detected from feedback, defaulting to doc_synthesizer"
        )
        targeted.append("doc_synthesizer")
    
    # Remove duplicates while preserving order
    unique_targeted = list(dict.fromkeys(targeted))
    
    logger.info("IntentClassifier: Final targeted agents list: %s", unique_targeted)
    return unique_targeted

def _get_feedback_text(state: "OrchestratorState") -> str:
    """Extract feedback text from state, trying multiple sources."""
    # Try agent_feedback first
    if state.get("agent_feedback") and isinstance(state["agent_feedback"], dict):
        feedback = state["agent_feedback"].get("feedback", "")
        if feedback:
            return feedback
    
    # Try pr_review_comments
    if state.get("pr_review_comments"):
        comments = state["pr_review_comments"]
        if isinstance(comments, list) and len(comments) > 0:
            feedback = comments[0].get("body", "")
            if feedback:
                return feedback
    
    return ""

def _extract_affected_files(feedback_text: str) -> set[str]:
    """Extract file names mentioned in PR review feedback.
    
    Parses feedback for patterns like "[File: README.md, Line: 502]" to identify
    which specific files need regeneration.
    
    IMPORTANT: Only extracts files from the [File: filename, Line: X] pattern.
    Files mentioned elsewhere in the feedback text are considered context/references,
    not the actual files with issues. This prevents false positives where a file
    is mentioned in feedback but the issue is actually in a different file.
    
    For example: "[File: README.md, Line: 502]: You should reference api_documentation.yaml"
    -> Only README.md is targeted, not api_documentation.yaml (which is just a reference).
    
    Returns a set of file names (e.g., {'README.md'}).
    """
    if not feedback_text:
        return set()
    
    affected_files = set()
    feedback_lower = feedback_text.lower()
    
    # Only extract files from [File: filename, Line: X] pattern
    # This is the authoritative indicator of which file has the issue
    file_pattern = r'\[file:\s*([^\],]+)'
    matches = re.findall(file_pattern, feedback_lower, re.IGNORECASE)
    for match in matches:
        file_name = match.strip()
        if file_name:
            affected_files.add(file_name)
    
    if affected_files:
        logger.info("IntentClassifier: Extracted affected files from feedback (from [File:...] patterns): %s", affected_files)
    
    return affected_files

def _map_files_to_sub_agents(affected_files: set[str]) -> set[str]:
    """Map affected file names to DocSynthesizer sub-agent names.
    
    Returns a set of sub-agent names (e.g., {'readme', 'api', 'diagrams'}).
    Uses the registered agent names from DocSynthesizerAgent._INVOKER_REGISTRY.
    """
    sub_agents = set()
    
    for file_name in affected_files:
        file_lower = file_name.lower()
        
        # README files -> readme agent
        if 'readme' in file_lower:
            sub_agents.add("readme")
        
        # API documentation files -> api agent (registered name is "api")
        elif any(name in file_lower for name in ['api_documentation', 'openapi', 'swagger']):
            sub_agents.add("api")
        
        # Diagram files -> diagrams agent
        elif any(ext in file_lower for ext in ['.mmd', '.puml', '.plantuml']):
            sub_agents.add("diagrams")
        
        # Other markdown files -> readme agent (handles all markdowns)
        elif file_lower.endswith('.md'):
            sub_agents.add("readme")
    
    if sub_agents:
        logger.info("IntentClassifier: Mapped affected files to sub-agents: %s", sub_agents)
    
    return sub_agents

def classify_intent(state: "OrchestratorState") -> Dict[str, Any]:
    """Classify the incoming request intent from state metadata only.
    
    Deterministic rules (no LLM, no KG):
    1. agent_feedback is non-empty OR pr_comments present -> FEEDBACK
    2. task_type in ("initialize", "update", "regenerate") -> DATA_QUERY
    3. task_type in ("status", "config", "health") -> SYSTEM_QUERY
    4. Ambiguous -> default to DATA_QUERY (safe fallback)
    """
    task_type = state.get("task_type", "initialize")
    has_feedback = bool(state.get("agent_feedback"))
    has_pr_comments = bool(state.get("pr_review_comments"))
    
    if task_type == "feedback" or has_feedback or has_pr_comments:
        targeted_agents = _extract_targeted_agents(state)
        
        # Extract affected files and map to sub-agents for precise targeting
        feedback_text = _get_feedback_text(state)
        affected_files = _extract_affected_files(feedback_text)
        targeted_sub_agents = _map_files_to_sub_agents(affected_files)
        
        return {
            "intent_type": IntentType.FEEDBACK,
            "intent_metadata": {
                "qa_feedback": has_feedback,
                "pr_comments": has_pr_comments,
                "affected_files": list(affected_files),
                "targeted_sub_agents": list(targeted_sub_agents),
            },
            "targeted_agents": targeted_agents,
        }
    
    if task_type in ("status", "config", "health"):
        return {
            "intent_type": IntentType.SYSTEM_QUERY,
            "intent_metadata": {
                "qa_feedback": False,
                "pr_comments": False,
                "affected_files": [],
                "targeted_sub_agents": [],
            },
            "targeted_agents": []
        }
    
    return {
        "intent_type": IntentType.DATA_QUERY,
        "intent_metadata": {
            "qa_feedback": False,
            "pr_comments": False,
            "affected_files": [],
            "targeted_sub_agents": [],
        },
        "targeted_agents": []
    }
