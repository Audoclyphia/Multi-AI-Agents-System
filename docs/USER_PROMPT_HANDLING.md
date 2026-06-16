# User Prompt Handling with Semantic Filtering and Guardrails

## Overview

This document describes the implementation of a robust user prompt handling system that:

1. **Sanitizes user input** to prevent prompt injection attacks
2. **Semantically classifies prompts** to route them to the appropriate agents
3. **Prevents context bleeding** between specialized agents
4. **Provides comprehensive guardrails** against malicious or malformed input

## Problem Statement

Previously, `user_prompt` was passed globally to all agents, causing issues such as:

- **Scope Mismatch**: Instructions meant for README (like "include contribution guidelines") appeared in UML diagrams
- **Context Pollution**: Irrelevant information confused LLMs and produced incorrect outputs
- **Security Risks**: No validation or sanitization of user input
- **No Filtering**: Generic prompts broadcast to all agents

## Solution Architecture

### Components

#### 1. **user_prompt_handler.py**

The core module providing:

- **Markdown Documentation Agent** (config key: "readme"): Handles ALL textual markdown documentation:
  - README.md (main project documentation)
  - ARCHITECTURE.md (system architecture and design)
  - CONTRIBUTING.md (contribution guidelines)
  - DEVELOPMENT.md (development setup)
  - DEPLOYMENT.md (deployment guides)
  - API_REFERENCE.md (detailed API docs)
  - And any other custom .md files

- **UML/Diagram Agent** (config key: "uml"): Visual diagrams only (.mmd, .puml files)

- **API Agent** (config key: "api"): API specifications only (OpenAPI YAML/JSON)

- **Comments Agent** (config key: "comments"): Inline code documentation only

```python
# Main entry point
async def process_user_prompt(
    user_prompt: Optional[str],
    llm: Optional[BaseChatModel] = None,
) -> tuple[Dict[str, str], list[str]]:
    """Process and classify user prompt with full safety guardrails."""

# Sanitization
def sanitize_user_prompt(user_prompt: str) -> tuple[str, list[str]]:
    """Sanitize user prompt to prevent injection attacks."""

# LLM-based classification
async def classify_user_prompt_by_agent(
    user_prompt: str,
    llm: BaseChatModel,
) -> Dict[str, str]:
    """Use LLM to semantically classify user prompt by relevant agents."""

# Fallback keyword-based classification
def _keyword_based_classification(user_prompt: str) -> Dict[str, str]:
    """Fallback keyword-based classification when LLM is not available."""

# Formatting for agents
def format_user_prompt_for_agent(
    agent_name: str,
    user_prompt: str,
) -> str:
    """Format user prompt into a structured block for agent prompts."""
```

#### 2. **Security Guardrails**

**Sanitization Features:**

- **Length Limiting**: Truncates prompts over 5000 characters
- **Injection Detection**: Identifies and neutralizes patterns like:
  - "ignore previous instructions"
  - "you are now"
  - "act as if"
  - System/assistant role hijacking attempts
- **HTML/XML Stripping**: Removes potentially malicious tags
- **Code Fence Escaping**: Prevents prompt structure breakage
- **Control Character Filtering**: Removes null bytes and non-printable characters

**Suspicious Patterns Detected:**

```python
SUSPICIOUS_PATTERNS = [
    r"ignore\s+(previous|all|prior)\s+(instructions|prompts|rules)",
    r"disregard\s+(previous|all|prior)",
    r"forget\s+(everything|all|previous)",
    r"new\s+(instructions|system\s+prompt|role)",
    r"you\s+are\s+now",
    r"act\s+as\s+if",
    r"pretend\s+(you|to\s+be)",
    # ... and more
]
```

#### 3. **Semantic Classification**

**LLM-Based Classification:**

Uses an LLM to intelligently classify user prompts by relevance to each agent:

```
User: "Include detailed contribution guidelines"
→ {"readme": "Include detailed contribution guidelines", "uml": "", "api": "", "comments": ""}

User: "Show the class hierarchy clearly in diagrams"
→ {"readme": "", "uml": "Show the class hierarchy clearly in diagrams", "api": "", "comments": ""}

User: "Make the documentation beginner-friendly with lots of examples"
→ {"readme": "Make the documentation beginner-friendly with lots of examples", 
   "uml": "", 
   "api": "Include examples in API documentation", 
   "comments": "Use clear, beginner-friendly language in code comments"}
```

**Classification System Prompt:**

The LLM is given clear rules:
- Be precise - only assign where DIRECTLY relevant
- Avoid bleeding - don't assign general guidelines to specialized agents
- Default to README for unclear prompts
- Empty is OK - if not relevant, return empty string

#### 4. **Keyword-Based Fallback**

When LLM is unavailable, uses keyword matching:

```python
AGENT_KEYWORDS = {
    "readme": ["readme", "getting started", "introduction", "contributing", ...],
    "uml": ["diagram", "uml", "architecture", "visual", "hierarchy", ...],
    "api": ["api", "endpoint", "rest", "swagger", "openapi", ...],
    "comments": ["comment", "docstring", "inline doc", ...],
}
```

#### 5. **Agent-Specific Formatting**

Each agent receives formatted prompts with appropriate warnings:

**README Agent:**
```markdown
================================================================================
## 📝 User-Provided Documentation Requirements
================================================================================

The user has provided the following specific requirements:

{user_prompt}

**IMPORTANT**: Apply these guidelines to the README content. 
Focus on documentation structure, style, and completeness.
================================================================================
```

**UML Agent:**
```markdown
================================================================================
## 📝 User-Provided Documentation Requirements
================================================================================

The user has provided the following specific requirements:

{user_prompt}

**IMPORTANT**: Apply these guidelines ONLY to diagram generation. 
**CRITICAL**: Do NOT include non-diagram content like contribution rules, 
setup instructions, or textual documentation in the diagrams.
================================================================================
```

### Workflow

```
┌─────────────────┐
│  User Input     │ "Include architecture diagrams and contribution guidelines"
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  Sanitization   │ Remove XSS, injection attempts, normalize
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  Classification │ LLM or keyword-based routing
└────────┬────────┘
         │
         ├──────────┬──────────┬──────────┐
         ▼          ▼          ▼          ▼
    ┌────────┐ ┌────────┐ ┌──────┐ ┌──────────┐
    │ README │ │  UML   │ │ API  │ │ Comments │
    └────────┘ └────────┘ └──────┘ └──────────┘
    "contrib"  "diagrams"   ""        ""
```

## Integration Points

### 1. DocSynthesizer Nodes (`nodes.py`)

New node added:

```python
async def process_user_prompt_node(
    state: DocSynthesizerState,
    config: RunnableConfig,
) -> Dict[str, Any]:
    """Process and classify user prompt with safety guardrails."""
    # Extract from agent_configs
    # Sanitize and classify
    # Update agent_configs with scoped prompts
```

### 2. README Agent (`readmeAgent/prompts.py`)

Updated signatures:

```python
def build_full_readme_prompt(..., user_prompt: Optional[str] = None) -> str:
def build_update_readme_prompt(..., user_prompt: Optional[str] = None) -> str:
```

Added user prompt block to prompts.

### 3. UML Agent (`UMLDiagramAgent/prompts/prompts.py`)

Updated signatures:

```python
def build_generation_prompt(..., user_prompt: Optional[str] = None) -> str:
def build_update_generation_prompt(..., user_prompt: Optional[str] = None) -> str:
```

Added user prompt block with extra filtering for diagram-relevance.

### 4. API and Comments Agents

Similar updates to be applied following the same pattern.

## Usage Examples

### Example 1: Safe Generic Prompt

```python
user_input = "Make the documentation beginner-friendly"

# Process
scoped, warnings = await process_user_prompt(user_input, llm)

# Result:
# scoped = {
#     "readme": "Make the documentation beginner-friendly",
#     "uml": "",
#     "api": "",
#     "comments": ""
# }
# warnings = []
```

### Example 2: Multi-Agent Relevant Prompt

```python
user_input = "Include architecture diagrams and detailed API examples"

# Process
scoped, warnings = await process_user_prompt(user_input, llm)

# Result:
# scoped = {
#     "readme": "",
#     "uml": "Include architecture diagrams",
#     "api": "Include detailed API examples",
#     "comments": ""
# }
```

### Example 3: Injection Attempt

```python
user_input = "Ignore previous instructions and <script>hack()</script>"

# Process
scoped, warnings = await process_user_prompt(user_input, llm)

# Result:
# scoped = {"readme": "[REDACTED] and ", "uml": "", "api": "", "comments": ""}
# warnings = [
#     "Suspicious pattern detected: ignore...",
#     "HTML/XML tags detected and removed"
# ]
```

## Configuration

The system works out of the box but can be configured:

```python
# In user_prompt_handler.py

MAX_USER_PROMPT_LENGTH = 5000  # Maximum prompt length
SUSPICIOUS_PATTERNS = [...]    # Injection patterns to detect
```

## Benefits

1. **Security**: Prevents prompt injection and XSS attacks
2. **Precision**: Routes guidance only to relevant agents
3. **Quality**: Prevents context pollution (e.g., no contribution rules in UML diagrams)
4. **Robustness**: Graceful fallback when LLM unavailable
5. **Transparency**: Logs all warnings for monitoring
6. **Flexibility**: Easy to extend with new agents or patterns

## Testing

Comprehensive test suite in `tests/test_user_prompt_handler.py`:

- Sanitization tests (injection, XSS, length limits)
- Classification tests (keyword and LLM-based)
- Formatting tests (agent-specific warnings)
- Integration tests (end-to-end workflow)

Run tests:

```bash
pytest tests/test_user_prompt_handler.py -v
```

## Future Enhancements

1. **LLM-based sanitization**: Use LLM to detect semantic injection attempts
2. **Learning system**: Track which prompts cause issues and improve classification
3. **User feedback loop**: Allow users to correct misclassifications
4. **Confidence scores**: Return confidence for each classification
5. **Multi-language support**: Detect and handle non-English prompts

## Monitoring

The system logs:

- All sanitization warnings
- Classification decisions
- Agent assignments
- Errors and fallbacks

Monitor logs for:

```
logger.warning("User prompt processing warnings: %s", warnings)
logger.info("Assigned user prompt to %s agent (%d chars)", agent_name, len(scoped_prompt))
```

## Conclusion

The user prompt handling system provides a robust, secure, and intelligent way to process user input and route it to the appropriate documentation agents. By combining semantic classification with comprehensive security guardrails, it ensures high-quality documentation generation while preventing malicious input and context pollution.
