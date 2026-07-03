#!/usr/bin/env python3
"""
Extract and render all LangGraph workflow diagrams to PNG and SVG formats.

This script:
1. Extracts mermaid diagrams from existing documentation
2. Generates mermaid diagrams for LangGraph workflows
3. Renders all diagrams to both PNG and SVG formats
4. Saves them to docs/final-diagrams
"""

import os
import re
import subprocess
import hashlib
from pathlib import Path
from typing import List, Dict, Tuple, Optional
import sys

# Base paths
BASE_DIR = Path("d:/FCAI materials/Graduation Project/Code/Multi-AI-Agents-System")
DOCS_DIR = BASE_DIR / "docs"
OUTPUT_DIR = BASE_DIR / "docs" / "final-diagrams"


def extract_mermaid_from_markdown(file_path: Path) -> List[Tuple[str, str]]:
    """Extract mermaid code blocks from a markdown file.
    
    Returns:
        List of tuples (mermaid_code, context_description)
    """
    content = file_path.read_text()
    pattern = r'```mermaid\n(.*?)\n```'
    matches = re.findall(pattern, content, re.DOTALL)
    
    # Extract context from surrounding text
    blocks = []
    for i, code in enumerate(matches):
        # Find the mermaid block in the content
        block_marker = f"```mermaid\n{code}\n```"
        block_start = content.find(block_marker)
        
        # Extract some context before the block
        context_start = max(0, block_start - 200)
        context = content[context_start:block_start].strip()
        # Clean up context
        context = re.sub(r'[#\*\-\[\]]', '', context)
        context = ' '.join(context.split())[:100]  # First 100 chars
        
        blocks.append((code.strip(), context))
    
    return blocks


def generate_orchestrator_mermaid() -> str:
    """Generate mermaid diagram for Orchestrator workflow."""
    return """stateDiagram-v2
    [*] --> intent
    intent --> planner: documentation task
    intent --> status: system query
    intent --> feedback_prep: feedback task
    status --> [*]
    feedback_prep --> scheduler
    planner --> scheduler
    scheduler --> execute: agents to run
    execute --> scheduler
    scheduler --> assemble: no agents left
    assemble --> persist
    persist --> [*]"""


def generate_docsynthesizer_mermaid() -> str:
    """Generate mermaid diagram for DocSynthesizer workflow."""
    return """stateDiagram-v2
    [*] --> shared_retrieval: execute()
    
    state shared_retrieval {
        [*] --> get_repository_overview
        get_repository_overview --> get_cluster_summaries
        get_cluster_summaries --> [*]
    }
    
    shared_retrieval --> analyse
    
    state analyse {
        [*] --> call_llm_analyze
        call_llm_analyze --> extract_diagram_specs
        extract_diagram_specs --> [*]
    }
    
    analyse --> plan
    
    state plan {
        [*] --> determine_agents
        determine_agents --> build_placeholders
        build_placeholders --> [*]
    }
    
    plan --> agent_lane: fan_out_node Send × N
    plan --> bind_diagrams: no agents
    
    state agent_lane {
        [*] --> invoke_sub_agent
        invoke_sub_agent --> collect_result
        collect_result --> [*]
    }
    
    agent_lane --> bind_diagrams
    
    state bind_diagrams {
        [*] --> resolve_placeholders
        resolve_placeholders --> merge_diagram_content
        merge_diagram_content --> [*]
    }
    
    bind_diagrams --> qa_verify
    
    state qa_verify {
        [*] --> call_qa_verifier
        call_qa_verifier --> check_passed
        check_passed --> [*]
    }
    
    qa_verify --> retry_dispatch: verification failed
    qa_verify --> assemble: verification passed
    
    state retry_dispatch {
        [*] --> extract_failed_agents
        extract_failed_agents --> dispatch_retry
        dispatch_retry --> [*]
    }
    
    retry_dispatch --> bind_diagrams
    
    state assemble {
        [*] --> merge_outputs
        merge_outputs --> build_final_content
        build_final_content --> [*]
    }
    
    assemble --> [*]"""


def generate_changelog_mermaid() -> str:
    """Generate mermaid diagram for ChangelogComposer workflow."""
    return """flowchart TD
    start([start]) --> fetch_commit[fetch_commit]
    fetch_commit --> query_kg[query_kg]
    query_kg --> evaluate_worth[evaluate_worth]
    evaluate_worth --> categorize[categorize]
    categorize --> generate_description[generate_description]
    generate_description --> check_duplicates[check_duplicates]
    check_duplicates --> output[output]
    output --> end([__end__])

    fetch_commit -. no commit .-> output
    evaluate_worth -. not worth logging .-> output"""


def generate_qa_verifier_mermaid() -> str:
    """Generate mermaid diagram for QAVerifier workflow."""
    return """flowchart TD
    start([start]) --> tier1[tier1_deterministic]
    tier1 --> tier1_check{tier1_passed?}
    tier1_check -->|No| end_fail[return_failed]
    tier1_check -->|Yes| tier2[tier2_embedding_nli]
    
    tier2 --> tier2_check{tier2_passed?}
    tier2_check -->|No, low confidence| tier3[tier3_llm_judge]
    tier2_check -->|Yes, high confidence| end_pass[return_passed]
    
    tier3 --> tier3_check{tier3_passed?}
    tier3_check -->|No| end_fail
    tier3_check -->|Yes| end_pass
    
    end_fail --> end([__end__])
    end_pass --> end"""


def generate_readme_agent_mermaid() -> str:
    """Generate mermaid diagram for README agent workflow."""
    return """flowchart TD
    start([start]) --> retrieve[retrieve_kg_context]
    retrieve --> analyze[analyze_repository]
    analyze --> generate[generate_readme]
    generate --> review[review_quality]
    review --> check{quality_ok?}
    check -->|No| generate
    check -->|Yes| end([return_result])"""


def generate_uml_agent_mermaid() -> str:
    """Generate mermaid diagram for UML agent workflow."""
    return """stateDiagram-v2
    [*] --> shared_bulk_retrieval
    shared_bulk_retrieval --> triage
    triage --> fan_out
    fan_out --> diagram_lane: Send x N
    diagram_lane --> [*]
    
    state diagram_lane {
        [*] --> type_retrieval
        type_retrieval --> gap_fill
        gap_fill --> check_context
        check_context --> generate: sufficient
        check_context --> collect_result: insufficient
        generate --> validate
        validate --> sanitize
        sanitize --> render_check
        render_check --> render_fix: invalid
        render_check --> collect_result: valid
        render_fix --> render_check
        collect_result --> [*]
    }"""


def generate_api_agent_mermaid() -> str:
    """Generate mermaid diagram for API agent workflow."""
    return """flowchart TD
    start([start]) --> retrieve[retrieve_api_structure]
    retrieve --> extract[extract_endpoints]
    extract --> generate[generate_docs]
    generate --> format[format_openapi]
    format --> end([return_result])"""


def generate_comment_agent_mermaid() -> str:
    """Generate mermaid diagram for Comment agent workflow."""
    return """flowchart TD
    start([start]) --> retrieve[retrieve_code_context]
    retrieve --> analyze[analyze_functions]
    analyze --> generate[generate_comments]
    generate --> validate[validate_style]
    validate --> end([return_result])"""


def render_mermaid_to_file(mermaid_code: str, output_path: Path, format: str = "svg") -> bool:
    """Render mermaid code to a file using mmdc CLI.
    
    Args:
        mermaid_code: The mermaid diagram code
        output_path: Path to save the rendered image
        format: Output format (svg or png)
    
    Returns:
        True if successful, False otherwise
    """
    try:
        # Create temporary file with mermaid code
        temp_input = output_path.with_suffix('.mmd')
        temp_input.write_text(mermaid_code)
        
        # Use full path to mmdc to avoid PATH issues
        mmdc_path = r"C:\Program Files\nodejs\mmdc.cmd"
        
        # Run mmdc command
        cmd = [
            mmdc_path,
            "-i", str(temp_input),
            "-o", str(output_path),
            "-t", "default",
            "-w", "1400",
            "-H", "1000"
        ]
        
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=30
        )
        
        # Clean up temp file
        if temp_input.exists():
            temp_input.unlink()
        
        if result.returncode == 0 and output_path.exists():
            return True
        else:
            print(f"Warning: mmdc failed for {output_path.name}: {result.stderr}")
            return False
            
    except FileNotFoundError:
        print("Warning: mmdc (mermaid-cli) not found. Install with: npm install -g @mermaid-js/mermaid-cli")
        return False
    except subprocess.TimeoutExpired:
        print(f"Warning: mmdc timed out for {output_path.name}")
        return False
    except Exception as e:
        print(f"Warning: Failed to render {output_path.name}: {e}")
        return False


def main():
    """Main execution function."""
    print("=" * 60)
    print("LangGraph Workflow Diagram Renderer")
    print("=" * 60)
    
    # Create output directory
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    print(f"\nOutput directory: {OUTPUT_DIR}")
    
    # Dictionary of workflow generators
    workflow_generators = {
        "orchestrator_workflow": generate_orchestrator_mermaid,
        "docsynthesizer_workflow": generate_docsynthesizer_mermaid,
        "changelog_workflow": generate_changelog_mermaid,
        "qa_verifier_workflow": generate_qa_verifier_mermaid,
        "readme_agent_workflow": generate_readme_agent_mermaid,
        "uml_agent_workflow": generate_uml_agent_mermaid,
        "api_agent_workflow": generate_api_agent_mermaid,
        "comment_agent_workflow": generate_comment_agent_mermaid,
    }
    
    # Step 1: Generate workflow diagrams from code
    print("\n" + "=" * 60)
    print("Step 1: Generating workflow diagrams from LangGraph code")
    print("=" * 60)
    
    generated_diagrams = []
    for name, generator in workflow_generators.items():
        try:
            mermaid_code = generator()
            generated_diagrams.append((name, mermaid_code, f"Generated from {name}"))
            print(f"  ✓ Generated: {name}")
        except Exception as e:
            print(f"  ✗ Failed to generate {name}: {e}")
    
    # Step 2: Extract mermaid diagrams from existing documentation
    print("\n" + "=" * 60)
    print("Step 2: Extracting mermaid diagrams from documentation")
    print("=" * 60)
    
    markdown_files = list(DOCS_DIR.rglob("*.md"))
    extracted_count = 0
    
    for md_file in markdown_files:
        try:
            blocks = extract_mermaid_from_markdown(md_file)
            if blocks:
                for i, (code, context) in enumerate(blocks):
                    # Create a unique name based on file and context
                    file_hash = hashlib.md5(f"{md_file.name}_{i}".encode()).hexdigest()[:8]
                    name = f"{md_file.stem}_{file_hash}"
                    generated_diagrams.append((name, code, f"Extracted from {md_file.name}: {context}"))
                    extracted_count += 1
                print(f"  ✓ Extracted {len(blocks)} diagram(s) from {md_file.name}")
        except Exception as e:
            print(f"  ✗ Failed to extract from {md_file.name}: {e}")
    
    print(f"\nTotal diagrams extracted: {extracted_count}")
    print(f"Total diagrams to render: {len(generated_diagrams)}")
    
    # Step 3: Render all diagrams to PNG
    print("\n" + "=" * 60)
    print("Step 3: Rendering diagrams to PNG format")
    print("=" * 60)
    
    png_success = 0
    png_failed = 0
    
    for name, mermaid_code, context in generated_diagrams:
        output_path = OUTPUT_DIR / f"{name}.png"
        if render_mermaid_to_file(mermaid_code, output_path, "png"):
            print(f"  ✓ Rendered: {name}.png")
            png_success += 1
        else:
            print(f"  ✗ Failed: {name}.png")
            png_failed += 1
    
    print(f"\nPNG rendering: {png_success} succeeded, {png_failed} failed")
    
    # Step 4: Render all diagrams to SVG
    print("\n" + "=" * 60)
    print("Step 4: Rendering diagrams to SVG format")
    print("=" * 60)
    
    svg_success = 0
    svg_failed = 0
    
    for name, mermaid_code, context in generated_diagrams:
        output_path = OUTPUT_DIR / f"{name}.svg"
        if render_mermaid_to_file(mermaid_code, output_path, "svg"):
            print(f"  ✓ Rendered: {name}.svg")
            svg_success += 1
        else:
            print(f"  ✗ Failed: {name}.svg")
            svg_failed += 1
    
    print(f"\nSVG rendering: {svg_success} succeeded, {svg_failed} failed")
    
    # Summary
    print("\n" + "=" * 60)
    print("Summary")
    print("=" * 60)
    print(f"Total diagrams processed: {len(generated_diagrams)}")
    print(f"PNG files: {png_success} successful, {png_failed} failed")
    print(f"SVG files: {svg_success} successful, {svg_failed} failed")
    print(f"Output directory: {OUTPUT_DIR}")
    print("\nDiagram files saved:")
    print(f"  - {OUTPUT_DIR / '*.png'}")
    print(f"  - {OUTPUT_DIR / '*.svg'}")
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
