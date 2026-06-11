"""Smoke tests for architecture-beta structural checker fixes."""
import os
import pytest

os.environ["MERMAID_CHECKER"] = "structural"

from app.agents.DocSynthesizer.UMLDiagramAgent.checker import check_mermaid_syntax
from app.agents.DocSynthesizer.UMLDiagramAgent.sanitize import sanitize_mermaid

VALID = """\
architecture-beta
    group user_tier[User Tier]
    service client(internet)[Browser] in user_tier

    group app_tier[Application Tier]
    service api(server)[API Gateway] in app_tier
    service auth(server)[Auth Service] in app_tier

    group data_tier[Data Tier]
    service db(database)[PostgreSQL] in data_tier

    client:B --> T:api
    api:B --> T:db
    api:R --> L:auth
"""

QUOTED_LABEL = """\
architecture-beta
    group app[App]
    service api(server)["API Gateway"] in app
"""

EDGE_LABEL = """\
architecture-beta
    group app[App]
    service api(server)[API] in app
    service auth(server)[Auth] in app

    api:R --> L:auth ["REST"]
"""

INVALID_ICON = """\
architecture-beta
    group app[App]
    service api(laptop)[API] in app
"""

GROUP_WITH_ICON = """\
architecture-beta
    group app_tier(server)[Application Tier]
    service api(server)[API] in app_tier
"""

END_KEYWORD_GROUP = """\
architecture-beta
    group app[App]
        service api(server)[API]
    end
"""

def test_valid_diagram_no_false_positive():
    ok, err = check_mermaid_syntax(VALID, "architecture")
    assert ok, f"FALSE POSITIVE on valid architecture-beta diagram: {err}"

def test_quoted_label_caught():
    ok, err = check_mermaid_syntax(QUOTED_LABEL, "architecture")
    assert not ok
    assert "quoted" in err.lower()

def test_edge_label_caught():
    ok, err = check_mermaid_syntax(EDGE_LABEL, "architecture")
    assert not ok
    assert "edge label" in err.lower()

def test_invalid_icon_caught():
    ok, err = check_mermaid_syntax(INVALID_ICON, "architecture")
    assert not ok
    assert "laptop" in err

def test_group_with_icon_caught():
    ok, err = check_mermaid_syntax(GROUP_WITH_ICON, "architecture")
    assert not ok
    assert "icon" in err.lower()

def test_end_keyword_caught():
    ok, err = check_mermaid_syntax(END_KEYWORD_GROUP, "architecture")
    assert not ok
    assert "end" in err.lower()

# ── Sanitizer fixes ───────────────────────────────────────────────────

def test_sanitizer_strips_quoted_labels():
    fixed = sanitize_mermaid(QUOTED_LABEL, "architecture")
    assert '["' not in fixed
    assert "[API Gateway]" in fixed

def test_sanitizer_strips_edge_labels():
    fixed = sanitize_mermaid(EDGE_LABEL, "architecture")
    assert '["REST"]' not in fixed
    assert "api:R --> L:auth" in fixed

SLASH_IN_LABEL = """\
architecture-beta
    group client_tier[Client Tier]
    service web_client(internet)[Web Browser / Mobile] in client_tier

    group api_tier[API Tier]
    service api_gateway(server)[API Gateway] in api_tier

    web_client:B --> T:api_gateway
"""

MULTI_BAD_CHARS = """\
architecture-beta
    group tier[Tier]
    service svc(server)[Auth (Internal): Service] in tier
"""

def test_slash_in_label_caught():
    ok, err = check_mermaid_syntax(SLASH_IN_LABEL, "architecture")
    assert not ok
    assert "/" in err

def test_multiple_bad_chars_caught():
    ok, err = check_mermaid_syntax(MULTI_BAD_CHARS, "architecture")
    assert not ok

def test_sanitizer_strips_slash():
    fixed = sanitize_mermaid(SLASH_IN_LABEL, "architecture")
    assert "/" not in fixed
    assert "[Web Browser  Mobile]" in fixed or "[Web Browser Mobile]" in fixed

def test_sanitizer_strips_parens_and_colon():
    fixed = sanitize_mermaid(MULTI_BAD_CHARS, "architecture")
    assert "(" not in fixed.split("[", 1)[-1].split("]")[0]
    assert ":" not in fixed.split("[", 1)[-1].split("]")[0]

TITLE_IN_ARCH_BETA = """\
architecture-beta
    title Test LMS Architecture
    group logic_tier[Business Logic Tier]
    service auth_service(server)[Authentication Service] in logic_tier

    group data_tier[Data Tier]
    service user_db(database)[User Database] in data_tier

    auth_service:B --> T:user_db
"""

def test_title_keyword_caught():
    ok, err = check_mermaid_syntax(TITLE_IN_ARCH_BETA, "architecture")
    assert not ok
    assert "title" in err.lower()

def test_sanitizer_strips_title():
    fixed = sanitize_mermaid(TITLE_IN_ARCH_BETA, "architecture")
    lines = [l.strip() for l in fixed.splitlines()]
    assert not any(l.lower().startswith("title") for l in lines)
    assert "auth_service:B --> T:user_db" in fixed

def test_lms_architecture_catches_end():
    """The exact diagram from the bug report should be caught by the checker."""
    import pathlib
    md_path = pathlib.Path("tests/artifacts/uml/Test_LMS/full_3types_architecture.md")
    if not md_path.exists():
        pytest.skip("full_3types_architecture.md not found")
    md = md_path.read_text(encoding="utf-8")
    import re as _re
    diagram = _re.sub(r'^<!-- .* -->\n', '', md)
    diagram = _re.sub(r'^```mermaid\s*\n?', '', diagram.strip())
    diagram = _re.sub(r'\n?```\s*$', '', diagram)
    if not _re.search(r'\bend\b', diagram):
        pytest.skip("full_3types_architecture.md does not contain 'end' keyword to test")
    ok, err = check_mermaid_syntax(diagram, "architecture")
    assert not ok, f"Checker should have caught the end keyword but returned ok=True"
    assert "end" in err

# ── Flowchart Specific Tests ─────────────────────────────────────────

FLOWCHART_VALID = """\
flowchart TB
    user([End User]) -->|HTTPS| gateway{{API Gateway}}
    
    subgraph Backend_Services [Backend Services]
        gateway --> auth[Auth Service]
        gateway --> logic[Core Logic]
    end
    
    subgraph Storage_Tier [Storage Tier]
        auth --> session[(Redis)]
        logic --> db[(PostgreSQL)]
    end
"""

FLOWCHART_INVALID_SUBGRAPH_SPACE = """\
flowchart TB
    user([End User]) -->|HTTPS| gateway{{API Gateway}}
    
    subgraph Backend Services [Backend Services]
        gateway --> auth[Auth Service]
        gateway --> logic[Core Logic]
    end
"""

def test_flowchart_valid():
    ok, err = check_mermaid_syntax(FLOWCHART_VALID, "architecture")
    assert ok, f"Expected flowchart to be valid, but got: {err}"

def test_flowchart_invalid_subgraph_spaces():
    ok, err = check_mermaid_syntax(FLOWCHART_INVALID_SUBGRAPH_SPACE, "architecture")
    assert not ok, "Expected flowchart to be invalid due to spaces in subgraph ID"
    assert "subgraph id" in err.lower() and "spaces" in err.lower()

