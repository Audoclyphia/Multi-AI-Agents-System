"""Tests for documentation config merge helpers."""

from app.agents.config_utils import extract_readme_config, merge_documentation_configs


def test_merge_documentation_configs_preserves_nested_readme_fields():
    base = {
        "readme": {
            "sections": ["title_description", "installation"],
            "custom_markdowns": [{"path": "docs/extra.md"}],
        },
        "api": {"output_format": "openapi_yaml"},
    }
    override = {
        "readme": {
            "audience": "users",
            "tone": "formal",
        }
    }

    merged = merge_documentation_configs(base, override)

    assert merged["readme"]["audience"] == "users"
    assert merged["readme"]["tone"] == "formal"
    assert merged["readme"]["sections"] == ["title_description", "installation"]
    assert merged["readme"]["custom_markdowns"] == [{"path": "docs/extra.md"}]
    assert merged["api"]["output_format"] == "openapi_yaml"


def test_extract_readme_config_includes_sections():
    cfg = {
        "readme": {
            "sections": ["title_description", "features", "installation"],
            "verbosity": "minimal",
        }
    }
    extracted = extract_readme_config(cfg)
    assert extracted is not None
    assert extracted["sections"] == ["title_description", "features", "installation"]
    assert extracted["verbosity"] == "minimal"
