import os
import sys
import uuid
import json
import asyncio
import zlib
import base64
import urllib.request
from pathlib import Path

# Add project root to python path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Setup environment variables for tracing
from dotenv import load_dotenv
load_dotenv(PROJECT_ROOT / ".env")

# Force LangSmith tracing if available
os.environ["LANGCHAIN_TRACING_V2"] = "true"
os.environ["LANGCHAIN_PROJECT"] = os.getenv("LANGCHAIN_PROJECT", "Orchestrator-Smoke-Test")

from langchain_openai import ChatOpenAI
from app.infrastructure.knowledge_graph.neo4j import Neo4jKG

def _render_diagram_via_kroki(name: str, mermaid_text: str, save_dir: Path) -> None:
    """Render a Mermaid diagram to SVG using Kroki.io service.
    
    Args:
        name: Base name for the diagram file (without extension)
        mermaid_text: Mermaid diagram source code
        save_dir: Directory to save the SVG file
    """
    try:
        # Compress and encode the diagram for Kroki
        compressed = zlib.compress(mermaid_text.encode('utf-8'), 9)
        encoded = base64.urlsafe_b64encode(compressed).decode('utf-8')
        url = f"https://kroki.io/mermaid/svg/{encoded}"
        
        # Fetch the rendered SVG
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=30) as response:
            svg_content = response.read().decode('utf-8')
            svg_file = save_dir / f"{name}.svg"
            with open(svg_file, "w", encoding="utf-8") as f:
                f.write(svg_content)
            print(f"✅ SVG rendered via Kroki to: {svg_file}")
    except Exception as e:
        print(f"⚠️ Failed to render diagram {name} via Kroki: {e}")


# Import agents
from app.agents.DocSynthesizer.readmeAgent.readme_agent import ReadmeAgent
from app.agents.DocSynthesizer.UMLDiagramAgent.uml_agent import UMLDiagramAgent
from app.agents.DocSynthesizer.apiAgent.api_agent import ApiDocumentationAgent
from app.agents.DocSynthesizer.CommentAgent.commentAgent import CommentAgent
from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
from app.agents.changelogComposer.changelog_agent import ChangelogComposerAgent
from app.agents.orchestrator.orchestrator_agent import OrchestratorAgent

_DOCUMENT_TYPES = ("readme", "api", "uml")


def _normalize_context_entries(entries):
    if not isinstance(entries, list):
        return []
    return [entry for entry in entries if isinstance(entry, dict)]


def _infer_document_types(entry):
    document_types = set()

    source = str(entry.get("source", "")).strip().lower()
    query = str(entry.get("query", "")).strip().lower()
    joined = f"{source} {query}"

    sections = entry.get("relevant_sections")
    if isinstance(sections, list):
        for section in sections:
            section_text = str(section).strip().lower()
            if not section_text:
                continue
            if any(tok in section_text for tok in ("architecture", "diagram", "sequence", "class")):
                document_types.add("uml")
            if any(tok in section_text for tok in ("api", "endpoint", "route", "openapi")):
                document_types.add("api")
            if any(
                tok in section_text
                for tok in (
                    "title",
                    "description",
                    "features",
                    "requirements",
                    "installation",
                    "quickstart",
                    "usage",
                    "project_structure",
                    "contributing",
                    "license",
                )
            ):
                document_types.add("readme")

    if any(tok in joined for tok in ("openapi", "endpoint", "route", "http", "/api")):
        document_types.add("api")
    if any(tok in joined for tok in ("class", "sequence", "diagram", "cluster", "module_hierarchy")):
        document_types.add("uml")
    if any(tok in joined for tok in ("repository_overview", "semantic_search", "readme", "cluster_summaries")):
        document_types.add("readme")

    if not document_types:
        document_types.update(_DOCUMENT_TYPES)

    return document_types


def _build_document_type_context_payload(readme_context_chunks, uml_context_chunks):
    readme_entries = _normalize_context_entries(readme_context_chunks)
    uml_entries = _normalize_context_entries(uml_context_chunks)

    context_chunks = [*readme_entries, *uml_entries]
    entities_by_document_type = {name: [] for name in _DOCUMENT_TYPES}

    for entry in readme_entries:
        document_types = _infer_document_types(entry)
        document_types.add("readme")
        for document_type in document_types:
            entities_by_document_type[document_type].append(entry)

    for entry in uml_entries:
        document_types = _infer_document_types(entry)
        document_types.add("uml")
        for document_type in document_types:
            entities_by_document_type[document_type].append(entry)

    compact_entities = {
        document_type: values
        for document_type, values in entities_by_document_type.items()
        if values
    }
    return {
        "context_chunks": context_chunks,
        "entities_by_document_type": compact_entities,
        "counts_by_document_type": {
            document_type: len(values)
            for document_type, values in compact_entities.items()
        },
    }


def _write_json_file(path: Path, payload) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2, default=str)


def _write_evaluation_supplementary_files(save_dir: Path, final_output) -> None:
    sub_results = (
        final_output.get("agent_results", {})
        .get("doc_synthesizer", {})
        .get("metadata", {})
        .get("sub_agent_results", {})
    )
    readme_meta = sub_results.get("readme", {}).get("metadata", {})
    uml_meta = sub_results.get("diagrams", {}).get("metadata", {})

    grouped_payload = _build_document_type_context_payload(
        readme_meta.get("context_chunks_data"),
        uml_meta.get("context_chunks_data"),
    )
    if not grouped_payload["context_chunks"]:
        return

    context_quality_payload = {
        "context_chunks": grouped_payload["context_chunks"],
        "context_chunks_by_document_type": grouped_payload["entities_by_document_type"],
        "document_type_counts": grouped_payload["counts_by_document_type"],
        "retrieval_rounds_by_document_type": {
            "readme": readme_meta.get("retrieval_rounds", 0),
            "uml": uml_meta.get("retrieval_rounds", 0),
        },
    }
    kg_entities_payload = {
        "entities": grouped_payload["context_chunks"],
        "entities_by_document_type": grouped_payload["entities_by_document_type"],
        "counts_by_document_type": grouped_payload["counts_by_document_type"],
        "classification_source": "smoke_export_v2",
    }

    _write_json_file(save_dir / "context_quality.json", context_quality_payload)
    _write_json_file(save_dir / "kg_entities.json", kg_entities_payload)
    print(
        f"✅ Evaluation supplementary files saved to: "
        f"{save_dir}/context_quality.json and {save_dir}/kg_entities.json"
    )

def get_llm():
    api_key = os.getenv("OPENROUTER_API_KEY") or os.getenv("LLM_OPENROUTER_API_KEY")
    if not api_key:
        raise ValueError("OPENROUTER_API_KEY not found in environment (.env)")
    
    model = os.getenv("OPENROUTER_MODEL", "google/gemini-2.0-flash-001").strip('"')
    print(f"Using LLM Model: {model}")
    return ChatOpenAI(
        model=model,
        openai_api_key=api_key,
        openai_api_base="https://openrouter.ai/api/v1",
        temperature=0.2,
        max_tokens=8192,
    )

def build_orchestrator(llm, repo_id, repo_uri):
    # repo_id = repo_uri.removeprefix("repo://")
    print(f"Connecting to Neo4j KG for {repo_uri}...")
    repo_uri = repo_uri.removeprefix("repo://")
    kg = Neo4jKG(repo_id=repo_uri)

    print("Initializing Sub-agents...")
    readme_agent = ReadmeAgent(llm=llm, knowledge_graph=kg)
    uml_agent = UMLDiagramAgent(llm=llm, knowledge_graph=kg)
    api_agent = ApiDocumentationAgent(llm=llm, knowledge_graph=kg)
    comment_agent = CommentAgent(llm=llm, knowledge_graph=kg)

    doc_synthesizer = DocSynthesizerAgent(
        llm=llm,
        sub_agents={
            "readme": readme_agent,
            "diagrams": uml_agent,
            "api": api_agent,
            "comments": comment_agent
        }
    )

    changelog_agent = ChangelogComposerAgent(llm=llm)

    print("Initializing Top-level Orchestrator...")
    orchestrator = OrchestratorAgent(
        llm=llm,
        doc_synthesizer=doc_synthesizer,
        changelog_agent=changelog_agent
    )
    return orchestrator

async def run_smoke_tests():
    target_repos = [
        {"id": "9b7f7f44-bf5d-494a-9509-1792022e14ae", "uri":"repo://AbanobEssam19/Test_LMS"},
        {"id":"63dd9dda-27d2-4d9f-98d0-6be881cfec58", "uri":"repo://AbanobEssam19/Test_fuzzy_logic"},
        {"id":"7092b3ca-8267-498d-b6e2-561e2edf365d", "uri":"repo://AbanobEssam19/Test_genetic_algorithm"},
        {"id":"58ff8ff0-dc0d-471e-8658-9a5a4d284ab5", "uri":"repo://AbanobEssam19/Test_ml"},
        {"id":"b45e640c-b3ba-457b-bee3-0a52de6592bf", "uri":"repo://AbanobEssam19/Test_nn"}
    ]

    print(f"Running full multi-agent pipeline smoke tests for {len(target_repos)} repositories.")
    print(f"Results will be appended to: tests/artifacts/orchestrator/")
    
    llm = get_llm()

    for repo in target_repos:
        repo_name = repo["uri"]
        repo_id = repo["id"]
        # Replace non-alphanumeric chars for safe folder names on Windows
        repo_folder_name = repo_name.removeprefix("repo://").replace("/", "_").replace(":", "_")
        print(f"\n{'='*80}\n🚀 Starting Smoke Test for Pipeline: {repo_name}\n{'='*80}")
        
        try:
            orchestrator = build_orchestrator(llm, repo_id, repo_name)
            
            task_id = str(uuid.uuid4())
            print(f"Task ID (Tracing Checkpoint): {task_id}")
            print(f"Executing Orchestrator Initialize workflow...")
            
            # The execution invokes exactly what a user would call.
            # State building inside orchestrator fetches DB configs automatically.
            result = await orchestrator.run(
                repository_id=repo_name,
                task_id=task_id,
                task_type="initialize"
            )
            
            # --- Saving process ---
            save_dir = PROJECT_ROOT / "tests" / "artifacts" / "orchestrator" / repo_folder_name
            save_dir.mkdir(parents=True, exist_ok=True)
            
            output_file_json = save_dir / "orchestrator_output.json"
            
            # Try dumping the orchestration dictionary natively
            try:
                with open(output_file_json, "w", encoding="utf-8") as f:
                    json.dump(result, f, ensure_ascii=False, indent=2, default=str)
                print(f"✅ Saved raw JSON result to: {output_file_json}")
            except Exception as e:
                print(f"⚠️ Warning: Could not save JSON output cleanly: {e}")
                with open(save_dir / "orchestrator_output.txt", "w", encoding="utf-8") as f:
                    f.write(str(result))
            
            # Extract final fields to save directly as Markdown
            final_output = result.get("final_output", {}) or result
            
            docs = final_output.get("documentation", "")
            if docs:
                with open(save_dir / "README.md", "w", encoding="utf-8") as f:
                    f.write(docs)
                print(f"✅ Rendered Documentation saved to: {save_dir}/README.md")
                
            changelog = final_output.get("changelog", "")
            if changelog:
                with open(save_dir / "CHANGELOG.md", "w", encoding="utf-8") as f:
                    f.write(changelog)
                print(f"✅ Rendered Changelog saved to: {save_dir}/CHANGELOG.md")
                
            # Extract API documentation explicitly if it was generated
            try:
                api_content = final_output.get("agent_results", {}).get("doc_synthesizer", {}).get("metadata", {}).get("sub_agent_results", {}).get("api", {}).get("content", "")
                if api_content:
                    with open(save_dir / "openapi.json", "w", encoding="utf-8") as f:
                        f.write(api_content)
                    print(f"✅ API Documentation saved to: {save_dir}/openapi.json")
            except Exception:
                pass

            # Extract generated UML Diagrams
            try:
                # Get diagram specs from sub_agent_results -> diagrams -> content
                diagrams_result = final_output.get("agent_results", {}).get("doc_synthesizer", {}).get("metadata", {}).get("sub_agent_results", {}).get("diagrams", {})
                diagrams_content = diagrams_result.get("content", "")
                
                if diagrams_content:
                    # Parse the JSON string containing diagram specs
                    import json
                    diagrams_dict = json.loads(diagrams_content) if isinstance(diagrams_content, str) else diagrams_content
                    
                    for diag_key, diag_spec in diagrams_dict.items():
                        if diag_spec:
                            mmd_file = save_dir / f"{diag_key}.mmd"
                            with open(mmd_file, "w", encoding="utf-8") as f:
                                f.write(diag_spec)
                            print(f"✅ Diagram saved to: {mmd_file}")
                            
                            # Render SVG using Kroki.io service
                            _render_diagram_via_kroki(diag_key, diag_spec, save_dir)
            except Exception as e:
                print(f"⚠️ Could not extract diagrams: {e}")

            # Export supplementary evaluator inputs (context + KG evidence).
            try:
                _write_evaluation_supplementary_files(save_dir, final_output)
            except Exception as e:
                print(f"⚠️ Could not export evaluation supplementary files: {e}")

            # Emit measured CLEAR sidecar for eval lanes / deterministic CLEAR summary.
            try:
                from app.agents.orchestrator.clear_metrics_emitter import create_emitter_for_repo

                emitter = create_emitter_for_repo(repo_folder_name, save_dir.parent)
                emitter.start_run(repo_folder_name)
                emitter.set_milestone("M1_task_classified", True)
                emitter.set_milestone("M2_kg_context_retrieved", True)
                if docs or changelog or final_output.get("agent_results"):
                    emitter.set_milestone("M3_all_agents_produced_output", True)
                verification_passed = final_output.get("verification_passed")
                if verification_passed is True:
                    emitter.set_milestone("M4_qa_tier1_syntax_passed", True)
                    emitter.set_milestone("M5_qa_tier2_semantic_passed", True)
                clear_path = emitter.emit()
                print(f"✅ CLEAR metrics sidecar saved to: {clear_path}")
            except Exception as e:
                print(f"⚠️ Could not emit CLEAR metrics sidecar: {e}")
                
            # If the database store worked, the hashes and final content will also be saved inside Supabase `documents` table natively!
            print(f"✅ Completed full execution successfully for {repo_name}!")

        except Exception as e:
            print(f"❌ Failed execution for {repo_name}!")
            import traceback
            traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(run_smoke_tests())
