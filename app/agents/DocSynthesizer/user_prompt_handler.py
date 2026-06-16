"""User prompt handler with semantic filtering and safety guardrails.

This module provides functionality to:
1. Sanitize user prompts to prevent injection attacks
2. Semantically classify prompts by relevant agent
3. Ensure safe and appropriate distribution of user guidance
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, Optional

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.language_models import BaseChatModel

logger = logging.getLogger(__name__)


# Maximum allowed length for user prompts (characters)
MAX_USER_PROMPT_LENGTH = 5000

# Patterns that might indicate prompt injection attempts
SUSPICIOUS_PATTERNS = [
    r"ignore\s+(previous|all|prior)\s+(instructions|prompts|rules)",
    r"disregard\s+(previous|all|prior)",
    r"forget\s+(everything|all|previous)",
    r"new\s+(instructions|system\s+prompt|role)",
    r"you\s+are\s+now",
    r"act\s+as\s+if",
    r"pretend\s+(you|to\s+be)",
    r"system\s*:\s*",
    r"assistant\s*:\s*",
    r"<\s*system\s*>",
    r"<\s*prompt\s*>",
    r"\[SYSTEM\]",
    r"\[INST\]",
]


def sanitize_user_prompt(user_prompt: str) -> tuple[str, list[str]]:
    """Sanitize user prompt to prevent injection attacks.
    
    Args:
        user_prompt: Raw user prompt string
        
    Returns:
        Tuple of (sanitized_prompt, list_of_warnings)
        - sanitized_prompt: Cleaned version of the prompt
        - list_of_warnings: List of security warnings if suspicious patterns detected
    """
    if not user_prompt or not user_prompt.strip():
        return "", []
    
    warnings = []
    sanitized = user_prompt.strip()
    
    # Check length
    if len(sanitized) > MAX_USER_PROMPT_LENGTH:
        warnings.append(
            f"User prompt truncated from {len(sanitized)} to {MAX_USER_PROMPT_LENGTH} characters"
        )
        sanitized = sanitized[:MAX_USER_PROMPT_LENGTH] + "..."
    
    # Check for suspicious patterns
    for pattern in SUSPICIOUS_PATTERNS:
        if re.search(pattern, sanitized, re.IGNORECASE):
            warnings.append(
                f"Suspicious pattern detected in user prompt: {pattern[:50]}"
            )
            # Remove or neutralize the suspicious content
            sanitized = re.sub(pattern, "[REDACTED]", sanitized, flags=re.IGNORECASE)
    
    # Remove potential XML/HTML tags that could break prompt structure
    if re.search(r"<[^>]+>", sanitized):
        warnings.append("HTML/XML tags detected and removed from user prompt")
        sanitized = re.sub(r"<[^>]+>", "", sanitized)
    
    # Escape markdown code fences that could break prompt structure
    if "```" in sanitized:
        warnings.append("Code fences detected and escaped in user prompt")
        sanitized = sanitized.replace("```", "\\`\\`\\`")
    
    # Remove null bytes and control characters (except newlines and tabs)
    sanitized = "".join(
        char for char in sanitized 
        if char.isprintable() or char in ("\n", "\t")
    )
    
    return sanitized, warnings


CLASSIFICATION_SYSTEM_PROMPT = """You are a documentation scope classifier. Your job is to analyze user instructions for documentation generation and determine which parts are relevant to each documentation agent.

**Available Documentation Agents:**

1. **Markdown Documentation Agent** (internally called "readme"): Generates ALL markdown documentation files including:
   - README.md (main project documentation)
   - ARCHITECTURE.md (system architecture and design)
   - CONTRIBUTING.md (contribution guidelines)
   - DEVELOPMENT.md (development setup and workflow)
   - API_REFERENCE.md (detailed API documentation)
   - DEPLOYMENT.md (deployment guides)
   - And any other custom markdown files
   This agent handles textual documentation across all markdown files.

2. **UML/Diagram Agent**: Generates visual diagrams (class diagrams, sequence diagrams, architecture diagrams). Only concerned with visual representation and architectural structure. Outputs .mmd (Mermaid) or .puml (PlantUML) files.

3. **API Agent**: Generates structured API specifications (OpenAPI/Swagger YAML/JSON). Only concerned with API schema definitions.

4. **Comments Agent**: Generates inline code comments and docstrings. Only concerned with code-level documentation embedded in source files.

**Classification Rules:**

1. **Be Precise**: Only assign instructions to agents where they are DIRECTLY relevant.
2. **Avoid Bleeding**: Do NOT assign general documentation guidelines to specialized agents like UML/Diagram or API.
3. **Default to Markdown Agent**: If unclear or general documentation guidance, assign to the markdown documentation agent (readme key). This agent handles ALL markdown files (README, ARCHITECTURE, CONTRIBUTING, etc.).
4. **Empty is OK**: If an instruction is not relevant to an agent, return empty string for that agent.

**Examples:**

User: "Include detailed contribution guidelines"
→ {{"readme": "Include detailed contribution guidelines", "uml": "", "api": "", "comments": ""}}
(Contribution guidelines go in CONTRIBUTING.md or README.md, handled by markdown agent)

User: "Add architecture documentation with system design details"
→ {{"readme": "Add architecture documentation with system design details", "uml": "", "api": "", "comments": ""}}
(ARCHITECTURE.md is a markdown file, handled by markdown agent)

User: "Show the class hierarchy clearly in diagrams"
→ {{"readme": "", "uml": "Show the class hierarchy clearly in diagrams", "api": "", "comments": ""}}
(Visual diagrams are handled by UML agent)

User: "Document all REST endpoints with request/response examples"
→ {{"readme": "", "uml": "", "api": "Document all REST endpoints with request/response examples", "comments": ""}}
(API specification is handled by API agent)

User: "Add detailed docstrings explaining the purpose of each function"
→ {{"readme": "", "uml": "", "api": "", "comments": "Add detailed docstrings explaining the purpose of each function"}}
(Inline code documentation is handled by comments agent)

User: "Make the documentation beginner-friendly with lots of examples"
→ {{"readme": "Make the documentation beginner-friendly with lots of examples", "uml": "", "api": "Include examples in API documentation", "comments": "Use clear, beginner-friendly language in code comments"}}
(General guidance distributed appropriately - markdown files get most of it)

User: "Include deployment instructions and development setup guide"
→ {{"readme": "Include deployment instructions and development setup guide", "uml": "", "api": "", "comments": ""}}
(DEPLOYMENT.md and DEVELOPMENT.md are markdown files, handled by markdown agent)

**Output Format:**

Return ONLY a valid JSON object with these exact keys: "readme", "uml", "api", "comments"
Do NOT include any explanations, markdown, or additional text."""


CLASSIFICATION_USER_PROMPT_TEMPLATE = """Analyze this user instruction for documentation generation:

"{user_prompt}"

Classify which parts are relevant to each agent. Return JSON only:

{{"readme": "...", "uml": "...", "api": "...", "comments": "..."}}"""


async def classify_user_prompt_by_agent(
    user_prompt: str,
    llm: BaseChatModel,
) -> Dict[str, str]:
    """Use LLM to semantically classify user prompt by relevant agents.
    
    Args:
        user_prompt: The user's documentation instructions
        llm: LLM instance to use for classification
        
    Returns:
        Dict mapping agent names to their relevant prompt portions
        Keys: "readme", "uml", "api", "comments"
        Values: Relevant instructions for each agent (empty string if not relevant)
    """
    if not user_prompt or not user_prompt.strip():
        return {"readme": "", "uml": "", "api": "", "comments": ""}
    
    try:
        messages = [
            SystemMessage(content=CLASSIFICATION_SYSTEM_PROMPT),
            HumanMessage(content=CLASSIFICATION_USER_PROMPT_TEMPLATE.format(
                user_prompt=user_prompt[:2000]  # Truncate for classification
            )),
        ]
        
        response = await llm.ainvoke(messages)
        content = response.content.strip()
        
        # Extract JSON from response (handle cases where LLM adds markdown)
        json_match = re.search(r"\{[^}]+\}", content, re.DOTALL)
        if json_match:
            content = json_match.group(0)
        
        classification = json.loads(content)
        
        # Validate structure
        result = {
            "readme": str(classification.get("readme", "")).strip(),
            "uml": str(classification.get("uml", "")).strip(),
            "api": str(classification.get("api", "")).strip(),
            "comments": str(classification.get("comments", "")).strip(),
        }
        
        logger.info(
            "User prompt classified: readme=%d chars, uml=%d chars, api=%d chars, comments=%d chars",
            len(result["readme"]),
            len(result["uml"]),
            len(result["api"]),
            len(result["comments"]),
        )
        
        return result
        
    except json.JSONDecodeError as e:
        logger.warning(
            "Failed to parse LLM classification response as JSON: %s. Response was: %s",
            e,
            content[:200] if 'content' in locals() else 'N/A',
        )
        # Fallback: assign entire prompt to README only (safest default)
        return {"readme": user_prompt, "uml": "", "api": "", "comments": ""}
        
    except Exception as e:
        logger.error("Error during user prompt classification: %s", e, exc_info=True)
        # Fallback: assign entire prompt to README only (safest default)
        return {"readme": user_prompt, "uml": "", "api": "", "comments": ""}


async def process_user_prompt(
    user_prompt: Optional[str],
    llm: Optional[BaseChatModel] = None,
) -> tuple[Dict[str, str], list[str]]:
    """Process and classify user prompt with full safety guardrails.
    
    This is the main entry point for handling user prompts. It:
    1. Sanitizes the prompt to prevent injection attacks
    2. Classifies it semantically by agent (if LLM provided)
    3. Returns scoped prompts with safety warnings
    
    Args:
        user_prompt: Raw user prompt string
        llm: Optional LLM for semantic classification
             If None, uses keyword-based fallback
        
    Returns:
        Tuple of (scoped_prompts_dict, warnings_list)
        - scoped_prompts_dict: {"readme": "...", "uml": "...", "api": "...", "comments": "..."}
        - warnings_list: List of security/safety warnings
    """
    if not user_prompt or not user_prompt.strip():
        return {"readme": "", "uml": "", "api": "", "comments": ""}, []
    
    # Step 1: Sanitize
    sanitized_prompt, warnings = sanitize_user_prompt(user_prompt)
    
    if not sanitized_prompt.strip():
        warnings.append("User prompt was empty after sanitization")
        return {"readme": "", "uml": "", "api": "", "comments": ""}, warnings
    
    # Step 2: Classify
    if llm is not None:
        try:
            scoped_prompts = await classify_user_prompt_by_agent(sanitized_prompt, llm)
        except Exception as e:
            logger.error("Classification failed, falling back to keyword-based: %s", e)
            warnings.append(f"Semantic classification failed: {str(e)}")
            scoped_prompts = _keyword_based_classification(sanitized_prompt)
    else:
        # Fallback to keyword-based classification
        scoped_prompts = _keyword_based_classification(sanitized_prompt)
    
    return scoped_prompts, warnings


def _keyword_based_classification(user_prompt: str) -> Dict[str, str]:
    """Fallback keyword-based classification when LLM is not available.
    
    Args:
        user_prompt: Sanitized user prompt
        
    Returns:
        Dict mapping agent names to relevant portions
    """
    prompt_lower = user_prompt.lower()
    
    # Keywords that strongly indicate each agent
    AGENT_KEYWORDS = {
        "readme": [
            # Main README keywords
            "readme", "getting started", "introduction", "overview",
            "installation", "setup", "quickstart", "usage examples", 
            "features list",
            # Other markdown file keywords
            "contributing", "contribution", "license", 
            "architecture doc", "system design", "design document",
            "development guide", "dev setup", "development.md",
            "deployment", "deploy guide", "deployment.md",
            "api reference doc", "api documentation", "api_reference.md",
            "troubleshooting", "faq", "changelog doc",
            "markdown file", "documentation file", ".md file",
        ],
        "uml": [
            "diagram", "uml", "class diagram", "sequence diagram",
            "architecture diagram", "visual", "flowchart", "hierarchy",
            "visualization", "mermaid", "plantuml", ".mmd", ".puml",
        ],
        "api": [
            "api spec", "openapi", "swagger", "rest api spec",
            "api schema", "endpoint spec", "graphql schema",
            ".yaml spec", ".json spec", "api definition",
        ],
        "comments": [
            "comment", "docstring", "inline doc", "code documentation",
            "function doc", "class doc", "method doc", "inline comment",
        ],
    }
    
    scoped = {"readme": "", "uml": "", "api": "", "comments": ""}
    
    # Check which agents should receive the prompt
    matched_agents = []
    for agent, keywords in AGENT_KEYWORDS.items():
        if any(kw in prompt_lower for kw in keywords):
            matched_agents.append(agent)
    
    # Assign prompt to matched agents
    if matched_agents:
        for agent in matched_agents:
            scoped[agent] = user_prompt
    else:
        # No specific keywords found - assign to README only (safest default)
        scoped["readme"] = user_prompt
    
    logger.info("Keyword-based classification assigned prompt to: %s", matched_agents or ["readme (default)"])
    
    return scoped


def format_user_prompt_for_agent(
    agent_name: str,
    user_prompt: str,
) -> str:
    """Format user prompt into a structured block for agent prompts.
    
    Args:
        agent_name: Name of the agent ("readme", "uml", "api", "comments")
        user_prompt: The scoped user prompt for this agent
        
    Returns:
        Formatted markdown block ready to be inserted into agent prompts
    """
    if not user_prompt or not user_prompt.strip():
        return ""
    
    agent_specific_warnings = {
        "readme": (
            "Apply these guidelines to ALL markdown documentation files "
            "(README.md, ARCHITECTURE.md, CONTRIBUTING.md, DEVELOPMENT.md, etc.). "
            "Focus on documentation structure, style, and completeness."
        ),
        "uml": (
            "Apply these guidelines ONLY to diagram generation. "
            "**CRITICAL**: Do NOT include non-diagram content like contribution rules, "
            "setup instructions, or textual documentation in the diagrams. "
            "Diagrams are visual representations, not text documents."
        ),
        "api": (
            "Apply these guidelines to API specification files (OpenAPI/Swagger YAML/JSON). "
            "Focus on endpoint descriptions, parameters, schemas, and examples."
        ),
        "comments": (
            "Apply these guidelines to inline code comments and docstrings. "
            "Focus on code-level documentation clarity within source files."
        ),
    }
    
    warning = agent_specific_warnings.get(agent_name, "")
    
    return (
        "\n\n" + "="*80 + "\n"
        "## 📝 User-Provided Documentation Requirements\n"
        "="*80 + "\n\n"
        "The user has provided the following specific requirements:\n\n"
        f"{user_prompt}\n\n"
        f"**IMPORTANT**: {warning}\n\n"
        "="*80 + "\n"
    )
