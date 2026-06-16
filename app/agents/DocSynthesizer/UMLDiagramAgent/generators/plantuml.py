"""PlantUML generator for the UML diagram agent.

Provides syntax checking via Kroki, sanitization, and prompt building.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from ..state import DiagramSpec, DiagramType
from .base import (
    DiagramPromptBuilder,
    UML_MAX_CLASS_NAMESPACES,
    UML_MAX_CLASS_ENTITIES,
)

logger = logging.getLogger(__name__)

# ----------------------------------------------------------------------
# PlantUML syntax references (concise, authoritative guides)
# ----------------------------------------------------------------------

_PLANTUML_CLASS_SYNTAX = r"""
## PlantUML Syntax Reference – Class Diagrams

**Diagram start/end:**
```
@startuml
... your diagram ...
@enduml
```

**Class definition:**
```
class ClassName {
    +attribute: Type
    -privateAttribute: Type
    #protectedAttribute: Type
    ~packageAttribute: Type
    +method(param: Type): ReturnType
    -privateMethod(): void
}
```

**Relationships:**
| Syntax              | Meaning                        |
|---------------------|--------------------------------|
| `ClassA <|-- ClassB`| B inherits from A              |
| `ClassA <|.. ClassB`| B implements A (dashed)        |
| `ClassA *-- ClassB` | A composes B (filled diamond)  |
| `ClassA o-- ClassB` | A aggregates B (empty diamond) |
| `ClassA --> ClassB` | A associates with B (arrow)    |
| `ClassA -- ClassB`  | undirected association         |
| `ClassA ..> ClassB` | A depends on B (dashed arrow)  |

**Labels and cardinality:**
```
ClassA "1" -- "0..*" ClassB : association label
```

**Annotations:**
```
class InterfaceClass <<interface>>
class AbstractClass <<abstract>>
```

**Namespaces (packages):**
```
package "Module Name" {
    class ClassA
    class ClassB
}
```

**Notes:**
```
note left of ClassA : this is a note
note right of ClassB : another note
```

**Comments:** `' single line comment`
"""

_PLANTUML_SEQUENCE_SYNTAX = r"""
## PlantUML Syntax Reference – Sequence Diagrams

**Diagram start/end:**
```
@startuml
... your diagram ...
@enduml
```

**Participants:**
```
participant "Participant Name" as P
actor "User" as U
```

**Messages:**
```
U -> P : request
P --> U : response
U ->+ P : call that activates P
P -->- U : return that deactivates P
U -x P : lost message (cross)
U ->> P : async message
```

**Activation:** use `+`/`-` on arrows or explicit `activate`/`deactivate`.

**Control blocks:**
```
loop Condition
    A -> B : msg
end

alt Condition
    A -> B : msg
else Other
    A -> C : msg
end

opt Optional
    A -> B : msg
end

par Thread1
    A -> B : msg
and Thread2
    A -> C : msg
end
```

**Notes:**
```
note left of A : text
note right of B : text
note over A,B : spanning note
```

**Autonumber:** `autonumber` at top.

**Comments:** `' single line comment`
"""

_PLANTUML_ARCH_SYNTAX = r"""
## PlantUML Syntax Reference – Architecture (C4) Diagrams

PlantUML supports C4 modelling via `!include C4` and specific diagram types.

**C4Context (system context):**
```
@startuml
!include C4_Context.puml

Person(user, "User", "Description")
System(sys, "System A", "Description")
System_Ext(ext, "External System", "Description")
System_Boundary(boundary1, "Boundary") {
    System(internal, "Internal", "Description")
}

Rel(user, sys, "Uses")
Rel_R(sys, ext, "Calls")
@enduml
```

**C4Container (container diagram):**
```
@startuml
!include C4_Container.puml

Person(user, "User", "Description")
System_Boundary(sys, "My System") {
    Container(web, "Web App", "Java", "Handles requests")
    ContainerDb(db, "Database", "PostgreSQL", "Stores data")
}
System_Ext(ext, "External", "Third-party")

Rel(user, web, "Uses", "HTTPS")
Rel_D(web, db, "Reads/Writes", "JDBC")
@enduml
```

**C4Component (component diagram):** similar but uses `Component` elements.

**Key points:**
- Always include the appropriate C4 include file.
- Use `Rel` (plain) or directional variants: `Rel_U`, `Rel_D`, `Rel_L`, `Rel_R`.
- Boundaries: `System_Boundary`, `Container_Boundary`.
- Elements: `Person`, `System`, `System_Ext`, `Container`, `ContainerDb`, `Component`.
- Comments: `' single line comment`
"""

PLANTUML_SYNTAX = {
    "class": _PLANTUML_CLASS_SYNTAX,
    "sequence": _PLANTUML_SEQUENCE_SYNTAX,
    "architecture": _PLANTUML_ARCH_SYNTAX,
}

# ----------------------------------------------------------------------
# Kroki helpers (adapted from checker.py)
# ----------------------------------------------------------------------

_KROKI_DEFAULT = "https://kroki.io"


def _kroki_enabled() -> bool:
    """Return True if Kroki is not disabled via env var."""
    val = os.environ.get("KROKI_URL", "").strip()
    return val.lower() not in ("disabled", "false", "0", "off")


def _kroki_base_url() -> str:
    """Get Kroki base URL from env or default."""
    val = os.environ.get("KROKI_URL", "").strip()
    if val and val.lower() not in ("disabled", "false", "0", "off"):
        return val.rstrip("/")
    return _KROKI_DEFAULT


def _strip_fences_plantuml(content: str) -> str:
    """Remove ```plantuml fences."""
    content = content.strip()
    content = re.sub(r'^```plantuml\s*\n?', '', content, count=1)
    content = re.sub(r'\n?```\s*$', '', content, count=1)
    return content.strip()


def _check_kroki_plantuml(raw: str) -> Tuple[bool, str]:
    """Send diagram to Kroki PlantUML endpoint, return (ok, error)."""
    base = _kroki_base_url()
    url = f"{base}/plantuml/svg"
    body = raw.encode("utf-8")

    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "text/plain; charset=utf-8",
            "Accept": "image/svg+xml, text/plain",
        },
    )
    import ssl
    context = ssl.create_default_context()
    try:
        with urllib.request.urlopen(req, timeout=10, context=context) as resp:
            if resp.status == 200:
                return True, ""
            # Should not happen (2xx only)
            return True, ""
    except urllib.error.HTTPError as exc:
        try:
            err_body = exc.read().decode("utf-8", errors="replace")
        except Exception:
            err_body = str(exc)
        msg = f"Kroki HTTP {exc.code}: {err_body}"
        return False, msg[:800]
    except urllib.error.URLError as exc:
        logger.debug("Kroki unreachable (%s) – cannot check PlantUML syntax", exc.reason)
        return True, ""  # fall back to pass-through
    except Exception as exc:
        logger.debug("Kroki check unexpected error: %s", exc)
        return True, ""


# ----------------------------------------------------------------------
# Public syntax check & sanitization
# ----------------------------------------------------------------------

def check_plantuml_syntax(
    content: str,
    diagram_type: Optional[str] = None,
) -> Tuple[bool, str]:
    """Check PlantUML source for syntax errors using Kroki.

    Returns (ok, error_text). If Kroki is unavailable, returns (True, "").
    """
    raw = _strip_fences_plantuml(content)
    if not _kroki_enabled():
        return True, ""
    return _check_kroki_plantuml(raw)


def sanitize_plantuml(content: str, diagram_type: Optional[str] = None) -> str:
    """Clean up PlantUML code: strip fences, ensure `@startuml/@enduml`."""
    raw = _strip_fences_plantuml(content)
    # Ensure @startuml at beginning
    if not raw.lstrip().startswith("@startuml"):
        raw = "@startuml\n" + raw
    # Ensure @enduml at end (if not present)
    if not raw.rstrip().endswith("@enduml"):
        raw = raw.rstrip() + "\n@enduml"
    return raw


# ----------------------------------------------------------------------
# PlantUMLGenerator class (implements DiagramGenerator interface)
# ----------------------------------------------------------------------

class PlantUMLGenerator(DiagramPromptBuilder):
    """Generator for PlantUML diagrams."""

    def build_system_prompt(self, spec: DiagramSpec, generation_guidance: str = "") -> str:
        """Build the system prompt for a PlantUML diagram."""
        diagram_type = spec["type"]
        if isinstance(diagram_type, DiagramType):
            diagram_type = diagram_type.value

        # Base persona + rules (adapted from Mermaid prompts)
        base = (
            "You are the **UML Diagram Agent** using PlantUML syntax.\n"
            "Your job is to produce a single, syntactically valid PlantUML diagram "
            "based on the repository context.\n\n"
            "## Core Rules\n"
            "1. Output **only** a fenced PlantUML code block: ```plantuml ... ```\n"
            "2. Every element must correspond to something in the context.\n"
            "3. Prefer clarity over completeness.\n"
            "4. Use single‑line comments starting with `'`.\n"
        )

        syntax_ref = PLANTUML_SYNTAX.get(diagram_type, "")
        if syntax_ref:
            syntax_block = f"\n{syntax_ref}\n"
        else:
            syntax_block = "\n(No type‑specific syntax available.)\n"

        guidance_block = f"\n{generation_guidance}\n" if generation_guidance else ""

        # Additional hints from spec
        hints = []
        if spec.get("scope"):
            hints.append(f"- **Scope**: {spec['scope']}")
        if spec.get("style"):
            hints.append(f"- **Style hint**: {spec['style']}")
        hints_block = "\n".join(hints) if hints else ""

        return base + syntax_block + guidance_block + hints_block

    def build_generation_prompt(
        self,
        spec: DiagramSpec,
        repository_context: Dict[str, Any],
        context_data: Optional[List[Dict[str, Any]]] = None,
        memory_context: str = "",
        cross_repo_topology: Optional[Dict] = None,
        user_prompt: Optional[str] = None,
    ) -> str:
        """Build the user prompt for generating a PlantUML diagram."""
        # Reuse the same structure as Mermaid prompts, but with PlantUML-specific notes.
        diagram_type = spec["type"]
        if isinstance(diagram_type, DiagramType):
            diagram_type = diagram_type.value

        spec_block = self._build_spec_block(spec)
        context_block = self._build_context_block(repository_context, context_data)
        constraints = self._build_constraints(diagram_type)
        memory_block = f"\n\n---\n\n## Past Learnings for This Repository\n\n{memory_context}" if memory_context else ""
        topology_block = ""
        if cross_repo_topology:
            import json as _json
            topology_block = (
                "\n\n---\n\n## Cross-Repository Topology\n\n"
                "Use this topology data to model cross-service dependencies:\n\n"
                f"```json\n{_json.dumps(cross_repo_topology, indent=2)}\n```\n"
            )

        # Add user_prompt formatting
        user_prompt_block = ""
        if user_prompt and user_prompt.strip():
            from ...user_prompt_handler import format_user_prompt_for_agent
            user_prompt_block = format_user_prompt_for_agent("uml", user_prompt)

        return (
            f"{spec_block}\n"
            f"{context_block}\n\n"
            f"{memory_block}\n\n"
            f"{topology_block}"
            f"{user_prompt_block}"
            f"{constraints}\n"
            "---\n"
        )

    def build_update_generation_prompt(
        self,
        spec: DiagramSpec,
        repository_context: Dict[str, Any],
        context_data: List[Dict[str, Any]],
        existing_content: str,
        memory_context: str = "",
        cross_repo_topology: Optional[Dict] = None,
        user_prompt: Optional[str] = None,
    ) -> str:
        """Build the prompt for updating an existing PlantUML diagram."""
        base_prompt = self.build_generation_prompt(spec, repository_context, context_data, memory_context, cross_repo_topology=cross_repo_topology, user_prompt=user_prompt)
        diagram_type = spec["type"]
        if isinstance(diagram_type, DiagramType):
            diagram_type = diagram_type.value

        update_section = (
            "\n\n---\n\n"
            "## Existing Diagram (to be updated)\n\n"
            f"```plantuml\n{existing_content}\n```\n\n"
            "## Update Instructions\n\n"
            "The repository has changed. Update the diagram – do NOT regenerate from scratch.\n"
            "1. Preserve accurate elements.\n"
            "2. Add new components from the updated context.\n"
            "3. Remove obsolete elements.\n"
            "4. Output only the final fenced PlantUML block.\n"
        )
        return base_prompt + update_section

    def build_validation_prompt(
        self,
        spec: DiagramSpec,
        diagram_content: str,
        context_data: Optional[List[Dict[str, Any]]] = None,
    ) -> str:
        """Build the prompt for validating/correcting a PlantUML diagram."""
        diagram_type = spec["type"]
        if isinstance(diagram_type, DiagramType):
            diagram_type = diagram_type.value

        syntax_ref = PLANTUML_SYNTAX.get(diagram_type, "")
        context_section = ""
        if context_data:
            # Use same context block builder (truncated)
            from ..prompts import _build_context_data_block  # reuse helper
            context_section = (
                "\n\n## Source Context\n\n"
                + _build_context_data_block(context_data, max_chars=12_000)
            )

        return (
            "You are a PlantUML diagram reviewer.\n"
            "Your ONLY job is to return a corrected and improved version of the diagram.\n"
            "Output ONLY the fenced PlantUML code block.\n\n"
            "While reviewing, check:\n"
            "- **Syntax**: valid PlantUML that renders.\n"
            "- **Accuracy**: elements grounded in context.\n"
            "- **Completeness**: no missing important entities.\n"
            "- **Clarity**: readable layout, meaningful labels.\n"
            "- **Relationships**: correct arrow types and cardinalities.\n\n"
            "Common PlantUML pitfalls:\n"
            "- Ensure `@startuml`/`@enduml` are present.\n"
            "- Use proper include for C4 diagrams (`!include C4_Container.puml`).\n"
            "- Do not use Mermaid‑specific syntax.\n"
            f"{syntax_ref}\n"
            f"{context_section}\n\n"
            "---\n\n"
            "## Current Diagram Draft\n\n"
            f"```plantuml\n{diagram_content}\n```\n\n"
            "---\n\n"
            "Return the corrected PlantUML code block now.\n"
        )

    def build_render_fix_prompt(
        self,
        broken_diagram: str,
        error: str,
        diagram_type: str,
    ) -> str:
        """Build a prompt to fix a PlantUML diagram that failed rendering."""
        syntax_ref = PLANTUML_SYNTAX.get(diagram_type, "")
        return (
            "╔══════════════════════════════════════════════════════╗\n"
            "║        !!! PLANTUML RENDER FAILURE !!!               ║\n"
            "║  The diagram you produced did not render correctly.  ║\n"
            "║  Fix the syntax errors below.                        ║\n"
            "╚══════════════════════════════════════════════════════╝\n\n"
            "You are a PlantUML expert. Fix the broken diagram so it renders.\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "BROKEN DIAGRAM\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
            f"```plantuml\n{broken_diagram}\n```\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "ERROR OUTPUT\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
            f"```\n{error}\n```\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "MANDATORY RULES\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "1. Fix the diagram so it renders.\n"
            "2. Output ONLY the fenced ```plantuml ... ``` block.\n"
            "3. Ensure `@startuml` and `@enduml` are present and correct.\n"
            f"{syntax_ref}\n\n"
            "NOW PRODUCE THE FIXED DIAGRAM:\n"
        )

    def sanitize(self, diagram_content: str, diagram_type: Optional[str] = None) -> str:
        """Apply PlantUML‑specific sanitization."""
        return sanitize_plantuml(diagram_content, diagram_type)

    async def check_syntax(self, diagram_content: str, diagram_type: Optional[str] = None) -> Tuple[bool, str]:
        """Check syntax via Kroki."""
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, check_plantuml_syntax, diagram_content, diagram_type)

    # ------------------------------------------------------------------
    # Internal helpers (adapted from prompts.py)
    # ------------------------------------------------------------------

    def _build_spec_block(self, spec: DiagramSpec) -> str:
        diagram_type = spec["type"]
        if isinstance(diagram_type, DiagramType):
            diagram_type = diagram_type.value
        title = spec.get("title", diagram_type)
        scope = spec.get("scope", "whole repository")
        description = spec.get("description", "")
        style = spec.get("style", "")

        lines = [
            "## Diagram Specification",
            f"- **Type**: {diagram_type}",
            f"- **Title**: {title}",
            f"- **Scope**: {scope}",
        ]
        if description:
            lines.append(f"- **Description**: {description}")
        if style:
            lines.append(f"- **Style**: {style}")
        return "\n".join(lines)

    def _build_context_block(
        self,
        repository_context: Dict[str, Any],
        context_data: Optional[List[Dict[str, Any]]] = None,
    ) -> str:
        """Build a markdown block with repository overview and raw KG chunks."""
        parts = ["## Repository Context"]
        name = repository_context.get("name", "unknown")
        desc = repository_context.get("description", "")
        parts.append(f"**Repository**: {name}")
        if desc:
            parts.append(f"**Description**: {desc}")

        tech = repository_context.get("tech_stack", [])
        if tech:
            parts.append(f"**Tech stack**: {', '.join(tech)}")
        langs = repository_context.get("main_languages", [])
        if langs:
            parts.append(f"**Languages**: {', '.join(langs)}")
        components = repository_context.get("core_components", [])
        if components:
            comp_lines = []
            for c in components[:20]:
                if isinstance(c, dict):
                    cname = c.get("name", "?")
                    ctype = c.get("type", "")
                    cpurpose = c.get("summary_purpose", "")
                    comp_lines.append(f"- `{cname}` ({ctype}): {cpurpose}")
                else:
                    comp_lines.append(f"- {c}")
            parts.append("**Core components**:\n" + "\n".join(comp_lines))
        entry = repository_context.get("entry_points", [])
        if entry:
            parts.append("**Entry points**: " + ", ".join(f"`{e}`" for e in entry[:10]))
        deps = repository_context.get("dependencies", [])
        if deps:
            parts.append("**Dependencies**: " + ", ".join(deps[:20]))

        context_block = "\n\n".join(parts)

        raw_block = ""
        if context_data:
            from ..prompts import _build_context_data_block  # reuse truncation helper
            raw_block = (
                "\n\n---\n\n"
                "## Retrieved Context from Knowledge Graph\n\n"
                + _build_context_data_block(context_data)
            )
        return context_block + raw_block

    def _build_constraints(self, diagram_type: str) -> str:
        """Return type‑specific generation constraints."""
        if diagram_type == "class":
            return (
                "## Hard Constraints\n"
                f"- Use at most {UML_MAX_CLASS_NAMESPACES} namespaces.\n"
                f"- Use at most {UML_MAX_CLASS_ENTITIES} classes.\n"
                "- Prefer relationships with clear evidence.\n"
                "- Do not invent members.\n"
            )
        if diagram_type == "sequence":
            return (
                "## Hard Constraints\n"
                "- Use at most 30 messages.\n"
                "- Keep flow at service/function boundary.\n"
                "- Avoid speculative branches.\n"
            )
        if diagram_type == "architecture":
            return (
                "## Hard Constraints\n"
                "- For monoliths: collapse service classes into one \"Service Layer\" component.\n"
                "- For microservices: use at most 12 containers.\n"
                "- Always include the appropriate C4 include.\n"
                "- Never use plain `Rel()` – use directional variants.\n"
            )
        return "## Hard Constraints\n- Keep diagram concise and evidence-grounded.\n"
