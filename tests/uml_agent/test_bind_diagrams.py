import asyncio
import json
import re
from typing import Any, Dict

# The function under test
async def bind_diagrams_node(state: dict, config: Any) -> Dict[str, Any]:
    sections = dict(state.get("documentation_sections") or {})
    readme = sections.get("readme", "")
    generated = state.get("generated_diagrams") or {}
    placeholders = state.get("diagram_placeholders") or []

    if not readme or not placeholders:
        return {}

    diagram_mermaid_map: Dict[str, str] = {}
    diagrams_result = (state.get("sub_agent_results") or {}).get("diagrams", {})
    raw_content = diagrams_result.get("content", "")
    if raw_content:
        try:
            parsed = json.loads(raw_content)
            if isinstance(parsed, dict):
                diagram_mermaid_map = {k: v for k, v in parsed.items() if isinstance(v, str) and v.strip()}
        except (json.JSONDecodeError, TypeError):
            pass

    original_readme = readme
    for ph in placeholders:
        key = ph["key"]
        placeholder_md = ph["markdown"]

        mermaid_src = diagram_mermaid_map.get(key, "").strip()
        if mermaid_src:
            mermaid_src = re.sub(r"^---\n.*?\n---\n", "", mermaid_src, flags=re.DOTALL).strip()
            inline_block = f"```mermaid\n{mermaid_src}\n```"
            readme = readme.replace(placeholder_md, inline_block)
        elif generated:
            actual_path = generated.get(key)
            if actual_path and actual_path != ph["path"]:
                readme = readme.replace(ph["path"], actual_path)

    if readme == original_readme:
        return {}

    sections["readme"] = readme
    return {"documentation_sections": sections}

async def test_bind_diagrams():
    # Test case 1: Mermaid source available, frontmatter should be stripped
    state1 = {
        "documentation_sections": {
            "readme": "Here is the arch diagram:\n![Architecture](docs/arch.mmd)\nEnd of readme."
        },
        "generated_diagrams": {
            "arch": "docs/arch.mmd"
        },
        "diagram_placeholders": [
            {"key": "arch", "markdown": "![Architecture](docs/arch.mmd)", "path": "docs/arch.mmd"}
        ],
        "sub_agent_results": {
            "diagrams": {
                "content": json.dumps({
                    "arch": "---\ntitle: test\n---\ngraph TD\n  A-->B"
                })
            }
        }
    }
    
    # Test case 2: Mermaid source not available (fallback to path replace if path changed)
    state2 = {
        "documentation_sections": {
            "readme": "Here is the arch diagram:\n![Architecture](docs/arch.mmd)\nEnd of readme."
        },
        "generated_diagrams": {
            "arch": "docs/new_path.mmd"
        },
        "diagram_placeholders": [
            {"key": "arch", "markdown": "![Architecture](docs/arch.mmd)", "path": "docs/arch.mmd"}
        ],
        "sub_agent_results": {
            "diagrams": {
                "content": json.dumps({})
            }
        }
    }

    print("Running Test Case 1 (Inline Mermaid Injection)...")
    result1 = await bind_diagrams_node(state1, None)
    readme1 = result1["documentation_sections"]["readme"]
    print("Resulting README:")
    print("-" * 20)
    print(readme1)
    print("-" * 20)
    assert "```mermaid" in readme1, "Mermaid block not found"
    assert "graph TD\n  A-->B" in readme1, "Mermaid content not found"
    assert "---" not in readme1, "Frontmatter was not stripped"
    assert "![Architecture]" not in readme1, "Original image link was not replaced"
    print("Test Case 1 Passed!\n")

    print("Running Test Case 2 (Fallback Path Replacement)...")
    result2 = await bind_diagrams_node(state2, None)
    readme2 = result2["documentation_sections"]["readme"]
    print("Resulting README:")
    print("-" * 20)
    print(readme2)
    print("-" * 20)
    assert "![Architecture](docs/new_path.mmd)" in readme2, "Fallback path replacement failed"
    assert "```mermaid" not in readme2, "Mermaid block should not be present"
    print("Test Case 2 Passed!\n")

    print("All tests passed successfully!")

if __name__ == "__main__":
    asyncio.run(test_bind_diagrams())
