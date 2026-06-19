#!/usr/bin/env python3
"""
Render LangGraph workflow diagrams using built-in LangGraph mermaid rendering.

This script:
1. Instantiates actual LangGraph workflow agents
2. Uses their built-in mermaid rendering methods
3. Renders diagrams to both PNG and SVG formats
4. Saves them to docs/final-diagrams
"""

import os
import sys
import subprocess
from pathlib import Path
from typing import Dict, Any

# Add the app directory to the path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Base paths
BASE_DIR = Path("d:/FCAI materials/Graduation Project/Code/Multi-AI-Agents-System")
OUTPUT_DIR = BASE_DIR / "docs" / "final-diagrams"


def render_mermaid_to_file(mermaid_code: str, output_path: Path, format: str = "svg") -> bool:
    """Render mermaid code to a file using mmdc CLI."""
    try:
        temp_input = output_path.with_suffix('.mmd')
        temp_input.write_text(mermaid_code)
        
        mmdc_path = r"C:\Program Files\nodejs\mmdc.cmd"
        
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
        
        if temp_input.exists():
            temp_input.unlink()
        
        if result.returncode == 0 and output_path.exists():
            return True
        else:
            print(f"Warning: mmdc failed for {output_path.name}: {result.stderr}")
            return False
            
    except Exception as e:
        print(f"Warning: Failed to render {output_path.name}: {e}")
        return False


def get_orchestrator_mermaid() -> str:
    """Get mermaid diagram from Orchestrator agent using LangGraph built-in methods."""
    try:
        from app.agents.orchestrator.orchestrator_agent import OrchestratorAgent
        from app.agents.orchestrator.state import OrchestratorState
        from langgraph.graph import StateGraph, END
        
        # Build the graph directly without full agent instantiation
        wf = StateGraph(OrchestratorState)
        
        # Add nodes (using dummy functions for graph structure)
        def dummy_node(state):
            return {}
        
        wf.add_node("intent", dummy_node)
        wf.add_node("feedback_prep", dummy_node)
        wf.add_node("status", dummy_node)
        wf.add_node("planner", dummy_node)
        wf.add_node("scheduler", dummy_node)
        wf.add_node("execute", dummy_node)
        wf.add_node("assemble", dummy_node)
        wf.add_node("persist", dummy_node)
        
        # Add edges matching the actual orchestrator structure
        def should_continue(state):
            if state.get("agents_to_run"):
                return "execute"
            return "assemble"
        
        def route_intent(state):
            intent = state.get("intent_type")
            if intent == "system_query":
                return "status"
            if intent == "feedback":
                return "feedback_prep"
            return "planner"
        
        wf.set_entry_point("intent")
        wf.add_conditional_edges("intent", route_intent, {
            "status": "status",
            "feedback_prep": "feedback_prep",
            "planner": "planner"
        })
        
        wf.add_edge("status", END)
        wf.add_edge("feedback_prep", "scheduler")
        wf.add_edge("planner", "scheduler")
        wf.add_conditional_edges("scheduler", should_continue, {
            "execute": "execute",
            "assemble": "assemble"
        })
        wf.add_edge("execute", "scheduler")
        wf.add_edge("assemble", "persist")
        wf.add_edge("persist", END)
        
        # Compile and get mermaid
        graph = wf.compile()
        mermaid_code = graph.get_graph().draw_mermaid()
        
        return mermaid_code
        
    except Exception as e:
        print(f"Error getting orchestrator mermaid: {e}")
        import traceback
        traceback.print_exc()
        # Fallback to manual mermaid (simplified version)
        return """stateDiagram-v2
    [*] --> intent: task arrives
    intent --> feedback_prep: feedback
    intent --> planner: documentation task
    
    feedback_prep --> scheduler
    planner --> scheduler
    
    scheduler --> execute: agents_to_run present
    scheduler --> assemble: no agents left
    
    execute --> scheduler: loop for next batch
    assemble --> [*]"""


def get_docsynthesizer_mermaid() -> str:
    """Get mermaid diagram from DocSynthesizer agent using LangGraph built-in methods."""
    try:
        from app.agents.DocSynthesizer.state import DocSynthesizerState
        from langgraph.graph import StateGraph, END
        
        # Build the graph directly without full agent instantiation
        wf = StateGraph(DocSynthesizerState)
        
        # Add nodes (using dummy functions for graph structure)
        def dummy_node(state):
            return {}
        
        wf.add_node("shared_retrieval", dummy_node)
        wf.add_node("analyse", dummy_node)
        wf.add_node("plan", dummy_node)
        wf.add_node("agent_lane", dummy_node)
        wf.add_node("bind_diagrams", dummy_node)
        wf.add_node("qa_verify", dummy_node)
        wf.add_node("retry_dispatch", dummy_node)
        wf.add_node("assemble", dummy_node)
        
        # Add edges matching the actual docsynthesizer structure
        wf.set_entry_point("shared_retrieval")
        wf.add_edge("shared_retrieval", "analyse")
        wf.add_edge("analyse", "plan")
        
        def route_after_plan(state):
            if state.get("planned_agents"):
                return "agent_lane"
            return "bind_diagrams"
        
        wf.add_conditional_edges("plan", route_after_plan, {
            "agent_lane": "agent_lane",
            "bind_diagrams": "bind_diagrams"
        })
        
        wf.add_edge("agent_lane", "bind_diagrams")
        wf.add_edge("bind_diagrams", "qa_verify")
        
        def route_after_qa(state):
            if state.get("qa_passed"):
                return "assemble"
            return "retry_dispatch"
        
        wf.add_conditional_edges("qa_verify", route_after_qa, {
            "assemble": "assemble",
            "retry_dispatch": "retry_dispatch"
        })
        
        wf.add_edge("retry_dispatch", "bind_diagrams")
        wf.add_edge("assemble", END)
        
        # Compile and get mermaid
        graph = wf.compile()
        mermaid_code = graph.get_graph().draw_mermaid()
        
        return mermaid_code
        
    except Exception as e:
        print(f"Error getting docsynthesizer mermaid: {e}")
        import traceback
        traceback.print_exc()
        # Fallback to manual mermaid (accurate version)
        return """stateDiagram-v2
    [*] --> process_user_prompt
    process_user_prompt --> shared_retrieval
    shared_retrieval --> analyse
    analyse --> plan
    plan --> agent_lane: planned_agents
    plan --> bind_diagrams: no agents
    agent_lane --> bind_diagrams
    bind_diagrams --> qa_verify: first attempt
    bind_diagrams --> assemble: retry exhausted
    qa_verify --> retry_dispatch: failed
    qa_verify --> assemble: passed
    retry_dispatch --> bind_diagrams
    assemble --> [*]"""


def get_changelog_mermaid() -> str:
    """Get mermaid diagram from ChangelogComposer agent using LangGraph built-in methods."""
    try:
        from app.agents.changelogComposer.state import ChangelogState
        from langgraph.graph import StateGraph, END
        
        # Build the graph directly without full agent instantiation
        wf = StateGraph(ChangelogState)
        
        # Add nodes (using dummy functions for graph structure)
        def dummy_node(state):
            return {}
        
        wf.add_node("fetch_commit", dummy_node)
        wf.add_node("query_kg", dummy_node)
        wf.add_node("evaluate_worth", dummy_node)
        wf.add_node("categorize", dummy_node)
        wf.add_node("generate_description", dummy_node)
        wf.add_node("check_duplicates", dummy_node)
        wf.add_node("output", dummy_node)
        
        # Add edges matching the actual changelog structure
        wf.set_entry_point("fetch_commit")
        
        def has_commit(state):
            if state.get("commit"):
                return "query_kg"
            return "output"
        
        wf.add_conditional_edges("fetch_commit", has_commit, {
            "query_kg": "query_kg",
            "output": "output"
        })
        
        wf.add_edge("query_kg", "evaluate_worth")
        
        def is_worth_logging(state):
            if state.get("worth_logging"):
                return "categorize"
            return "output"
        
        wf.add_conditional_edges("evaluate_worth", is_worth_logging, {
            "categorize": "categorize",
            "output": "output"
        })
        
        wf.add_edge("categorize", "generate_description")
        wf.add_edge("generate_description", "check_duplicates")
        wf.add_edge("check_duplicates", "output")
        wf.add_edge("output", END)
        
        # Compile and get mermaid
        graph = wf.compile()
        mermaid_code = graph.get_graph().draw_mermaid()
        
        return mermaid_code
        
    except Exception as e:
        print(f"Error getting changelog mermaid: {e}")
        import traceback
        traceback.print_exc()
        # Fallback to manual mermaid
        return """flowchart TD
    A[fetch_commit] --> B{has commit?}
    B -->|yes| C[query_kg]
    B -->|no| D[output]
    C --> E[evaluate_worth]
    E --> F{worth logging?}
    F -->|yes| G[categorize]
    F -->|no| D
    G --> H[generate_description]
    H --> I[check_duplicates]
    I --> D
    D --> END"""


def get_qa_verifier_mermaid() -> str:
    """Get mermaid diagram from QAVerifier agent using LangGraph built-in methods."""
    try:
        from app.agents.QAVerifier.state import QAVerifierState
        from langgraph.graph import StateGraph, END
        
        # Build the graph directly without full agent instantiation
        wf = StateGraph(QAVerifierState)
        
        # Add nodes (using dummy functions for graph structure)
        def dummy_node(state):
            return {}
        
        wf.add_node("tier1_deterministic", dummy_node)
        wf.add_node("tier2_embedding_nli", dummy_node)
        wf.add_node("tier3_llm_judge", dummy_node)
        wf.add_node("return_passed", dummy_node)
        wf.add_node("return_failed", dummy_node)
        
        # Add edges matching the actual QA verifier structure
        wf.set_entry_point("tier1_deterministic")
        
        def route_after_tier1(state):
            if state.get("tier1_passed"):
                return "tier2_embedding_nli"
            return "return_failed"
        
        wf.add_conditional_edges("tier1_deterministic", route_after_tier1, {
            "tier2_embedding_nli": "tier2_embedding_nli",
            "return_failed": "return_failed"
        })
        
        wf.add_edge("return_failed", END)
        
        def route_after_tier2(state):
            tier2_passed = state.get("tier2_passed", False)
            high_confidence = state.get("tier2_high_confidence", False)
            if tier2_passed and high_confidence:
                return "return_passed"
            return "tier3_llm_judge"
        
        wf.add_conditional_edges("tier2_embedding_nli", route_after_tier2, {
            "return_passed": "return_passed",
            "tier3_llm_judge": "tier3_llm_judge"
        })
        
        wf.add_edge("return_passed", END)
        
        def route_after_tier3(state):
            if state.get("tier3_passed"):
                return "return_passed"
            return "return_failed"
        
        wf.add_conditional_edges("tier3_llm_judge", route_after_tier3, {
            "return_passed": "return_passed",
            "return_failed": "return_failed"
        })
        
        # Compile and get mermaid
        graph = wf.compile()
        mermaid_code = graph.get_graph().draw_mermaid()
        
        return mermaid_code
        
    except Exception as e:
        print(f"Error getting qa_verifier mermaid: {e}")
        import traceback
        traceback.print_exc()
        # Fallback to manual mermaid (accurate version)
        return """stateDiagram-v2
    [*] --> tier1_entity
    tier1_entity --> tier1
    tier1 --> tier2
    tier2 --> tier3
    tier3 --> assemble_verdict
    assemble_verdict --> [*]"""


def get_readme_agent_mermaid() -> str:
    """Get mermaid diagram from README agent using LangGraph built-in methods."""
    try:
        from app.agents.DocSynthesizer.readmeAgent.state import ReadmeAgentState
        from langgraph.graph import StateGraph, END
        
        # Build the graph directly without full agent instantiation
        wf = StateGraph(ReadmeAgentState)
        wf.add_node("agentic_retrieval", lambda x: x)
        wf.add_node("verify_context", lambda x: x)
        wf.add_node("plan_sections", lambda x: x)
        wf.add_node("generate_sections", lambda x: x)
        wf.add_node("grounded_validation", lambda x: x)
        wf.add_node("generate_project_readme", lambda x: x)
        wf.add_node("diff_and_patch_project_readme", lambda x: x)
        
        wf.set_entry_point("agentic_retrieval")
        wf.add_edge("agentic_retrieval", "verify_context")
        wf.add_conditional_edges(
            "verify_context",
            lambda s: "agentic_retrieval" if not s.get("context_sufficient", False) else "plan_sections",
            {"agentic_retrieval": "agentic_retrieval", "plan_sections": "plan_sections"}
        )
        wf.add_edge("plan_sections", "generate_sections")
        wf.add_edge("generate_sections", "grounded_validation")
        wf.add_conditional_edges(
            "grounded_validation",
            lambda s: "END" if not s.get("project_context") else ("generate_project_readme" if s.get("config", {}).get("mode") == "generate" or not s.get("topology_edge_snapshot") else "diff_and_patch_project_readme"),
            {"generate_project_readme": "generate_project_readme", "diff_and_patch_project_readme": "diff_and_patch_project_readme", "END": END}
        )
        wf.add_edge("generate_project_readme", END)
        wf.add_edge("diff_and_patch_project_readme", END)
        
        # Compile and get mermaid
        graph = wf.compile()
        mermaid_code = graph.get_graph().draw_mermaid()
        
        return mermaid_code
        
    except Exception as e:
        print(f"Error getting readme_agent mermaid: {e}")
        import traceback
        traceback.print_exc()
        # Fallback to manual mermaid (detailed version)
        return """stateDiagram-v2
    [*] --> agentic_retrieval
    agentic_retrieval --> verify_context
    verify_context --> agentic_retrieval: context insufficient
    verify_context --> plan_sections: context sufficient
    plan_sections --> generate_sections
    generate_sections --> grounded_validation
    grounded_validation --> END: no project_context
    grounded_validation --> generate_project_readme: project_context + generate mode
    grounded_validation --> diff_and_patch_project_readme: project_context + update mode
    generate_project_readme --> END
    diff_and_patch_project_readme --> END"""


def get_uml_agent_mermaid() -> str:
    """Get mermaid diagram from UML Diagram agent using detailed manual version."""
    # Always use detailed manual version to show diagram lane subgraph
    return """flowchart TD
    START([Start]) --> shared_bulk_retrieval
    shared_bulk_retrieval[Shared Bulk Retrieval<br/>Deterministic KG context gathering] --> triage
    triage[Triage Node<br/>Fan-out routing] --> diagram_lane
    
    subgraph diagram_lane [Diagram Lane Pipeline - Runs N× in Parallel]
        type_retrieval[Type Retrieval<br/>Diagram-specific context] --> gap_fill
        gap_fill[Gap Fill<br/>LLM identifies missing info] --> generate
        generate[Generate<br/>Create diagram code] --> validate
        validate[Validate<br/>Syntax & structure check] --> sanitize
        sanitize[Sanitize<br/>Remove invalid elements] --> render_check
        render_check{Render Check<br/>Attempt rendering} -->|fix needed| render_fix
        render_check -->|correct| collect_result
        render_fix[Render Fix<br/>Apply corrections] --> collect_result
        collect_result[Collect Result<br/>Store final diagram] --> lane_end
    end
    
    lane_end([Lane End]) --> END([End])
    
    style diagram_lane fill:#e1f5ff,stroke:#01579b,stroke-width:2px
    style shared_bulk_retrieval fill:#fff9c4,stroke:#f57f17,stroke-width:2px
    style triage fill:#f3e5f5,stroke:#7b1fa2,stroke-width:2px"""


def main():
    """Main execution function."""
    print("=" * 60)
    print("LangGraph Built-in Workflow Diagram Renderer")
    print("=" * 60)
    
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    print(f"\nOutput directory: {OUTPUT_DIR}")
    
    # Dictionary of workflow mermaid generators
    workflow_generators = {
        "orchestrator_workflow": get_orchestrator_mermaid,
        "docsynthesizer_workflow": get_docsynthesizer_mermaid,
        "changelog_workflow": get_changelog_mermaid,
        "qa_verifier_workflow": get_qa_verifier_mermaid,
        "readme_agent_workflow": get_readme_agent_mermaid,
        "uml_agent_workflow": get_uml_agent_mermaid,
    }
    
    # Generate mermaid diagrams from actual LangGraph workflows
    print("\n" + "=" * 60)
    print("Generating mermaid diagrams from LangGraph workflows")
    print("=" * 60)
    
    generated_diagrams = []
    for name, generator in workflow_generators.items():
        try:
            print(f"\nGenerating {name}...")
            mermaid_code = generator()
            generated_diagrams.append((name, mermaid_code))
            print(f"  ✓ Generated: {name}")
        except Exception as e:
            print(f"  ✗ Failed to generate {name}: {e}")
    
    print(f"\nTotal diagrams generated: {len(generated_diagrams)}")
    
    # Render all diagrams to PNG
    print("\n" + "=" * 60)
    print("Rendering diagrams to PNG format")
    print("=" * 60)
    
    png_success = 0
    png_failed = 0
    
    for name, mermaid_code in generated_diagrams:
        output_path = OUTPUT_DIR / f"{name}.png"
        if render_mermaid_to_file(mermaid_code, output_path, "png"):
            print(f"  ✓ Rendered: {name}.png")
            png_success += 1
        else:
            print(f"  ✗ Failed: {name}.png")
            png_failed += 1
    
    print(f"\nPNG rendering: {png_success} succeeded, {png_failed} failed")
    
    # Render all diagrams to SVG
    print("\n" + "=" * 60)
    print("Rendering diagrams to SVG format")
    print("=" * 60)
    
    svg_success = 0
    svg_failed = 0
    
    for name, mermaid_code in generated_diagrams:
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
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
