"""Workflow service entrypoint.

Consumes inbound TaskResult protobuf messages from RabbitMQ and runs the
multi-agent orchestration workflow.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import ssl
import time
import urllib.error
import urllib.request
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.agents.DocSynthesizer.CommentAgent.commentAgent import CommentAgent
from app.agents.DocSynthesizer.UMLDiagramAgent.uml_agent import UMLDiagramAgent
from app.agents.DocSynthesizer.apiAgent.api_agent import ApiDocumentationAgent
from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
from app.agents.DocSynthesizer.readmeAgent.readme_agent import ReadmeAgent
from app.agents.QAVerifier.qa_verifier_agent import QAVerifierAgent
from app.agents.changelogComposer.changelog_agent import ChangelogComposerAgent
from app.agents.orchestrator.orchestrator_agent import OrchestratorAgent
from app.config.logging import get_logger, setup_logging
from app.domain.entities.task import DocumentationTask
from app.domain.enums.agent_type import AgentType
from app.domain.entities.documentation import DocumentationFile
from app.domain.enums.task_type import TaskStatus, TaskType
from app.domain.enums.doc_type import DocumentationType, OutputFormat
from app.infrastructure.knowledge_graph.neo4j import Neo4jKG
from app.infrastructure.llm.provider import get_chat_model
from app.infrastructure.messaging.rabbitmq.service import get_mq_service
from app.infrastructure.persistence.memory_store import get_store
from app.infrastructure.persistence.relational_db.document_store import DocumentStore
from app.agents.orchestrator.clear_metrics_emitter import create_emitter_for_repo
from app.config.settings import get_settings


logger = get_logger(__name__)


@dataclass
class CachedOrchestrator:
    orchestrator: OrchestratorAgent
    last_used: float = field(default_factory=time.monotonic)


class WorkflowRuntime:
    """Runtime container for orchestrator dependencies and task handling."""

    _MAX_CACHED_ORCHESTRATORS = int(os.getenv("MAX_ORCHESTRATOR_CACHE", "20"))
    _ORCHESTRATOR_TTL_SECONDS = int(os.getenv("ORCHESTRATOR_TTL_SECONDS", "1800"))

    def __init__(self) -> None:
        self._llm = get_chat_model()
        self._orchestrator_cache: OrderedDict[str, CachedOrchestrator] = OrderedDict()
        self._cache_lock = asyncio.Lock()
        # Store is initialised once on first async use via _get_store().
        self._store: Any = None
        self._store_lock = asyncio.Lock()
        # Cache LLM configuration hash for cache key generation
        self._llm_config_hash = self._compute_llm_config_hash()

    async def _get_store(self) -> Any:
        """Return the application-wide memory store, initialising it once.

        Uses get_store() which reads MEMORYSTORE_BACKEND from the environment:
          - "postgres" → SupabaseMemoryStore backed by public.memory_store (Supabase)
          - anything else → InMemoryStore (dev/test only, not persistent)
        """
        if self._store is not None:
            return self._store
        async with self._store_lock:
            # Double-check after acquiring the lock
            if self._store is None:
                self._store = await get_store()
                logger.info(
                    "Memory store initialised: %s", type(self._store).__name__
                )
        return self._store

    def _compute_llm_config_hash(self) -> str:
        """Compute a hash of the LLM configuration for cache key differentiation."""
        try:
            config_str = str(self._llm) if self._llm else ""
            # Include relevant environment variables that affect LLM behavior
            env_vars = [
                os.getenv("LLM_PROVIDER", ""),
                os.getenv("LLM_MODEL", ""),
                os.getenv("OPENROUTER_API_KEY", "")[:8],  # Only first 8 chars for security
                os.getenv("ANTHROPIC_API_KEY", "")[:8],
                os.getenv("OPENAI_API_KEY", "")[:8],
            ]
            config_str += ":".join(env_vars)
            return hashlib.sha256(config_str.encode()).hexdigest()[:16]
        except Exception:
            return "default"

    def _build_cache_key(self, repository_full_name: str) -> str:
        """Build cache key including repository name and LLM configuration hash."""
        return f"{repository_full_name}:{self._llm_config_hash}"

    async def _build_orchestrator(self, repository_full_name: str, store: Any) -> OrchestratorAgent:
        kg: Optional[Neo4jKG] = None
        
        def _init_kg():
            return Neo4jKG(repo_id=repository_full_name)
        
        try:
            kg = await asyncio.wait_for(asyncio.to_thread(_init_kg), timeout=15.0)
            logger.info("Knowledge graph ready for %s", repository_full_name)
        except Exception as exc:
            logger.warning("Knowledge graph unavailable for %s: %s", repository_full_name, exc)

        readme_agent = ReadmeAgent(llm=self._llm, knowledge_graph=kg)
        uml_agent = UMLDiagramAgent(llm=self._llm, knowledge_graph=kg)
        api_agent = ApiDocumentationAgent(llm=self._llm, knowledge_graph=kg)
        comment_agent = CommentAgent(llm=self._llm, knowledge_graph=kg)

        doc_synthesizer = DocSynthesizerAgent(
            llm=self._llm,
            sub_agents={
                "readme": readme_agent,
                "diagrams": uml_agent,
                "api": api_agent,
                "comments": comment_agent,
            },
        )
        
        # Internal QA for DocSynthesizer
        doc_synthesizer.register_qa_verifier(
            QAVerifierAgent(llm=self._llm, requesting_agent=AgentType.DOC_SYNTHESIZER, knowledge_graph=kg)
        )

        changelog_agent = ChangelogComposerAgent(llm=self._llm, knowledge_graph=kg)

        orchestrator = OrchestratorAgent(
            llm=self._llm,
            doc_synthesizer=doc_synthesizer,
            changelog_agent=changelog_agent,
            store=store,
        )
        
        # Orchestrator-level QA specifically for Changelog
        orchestrator.register_qa_verifier(
            QAVerifierAgent(llm=self._llm, requesting_agent=AgentType.CHANGELOG_GENERATOR, knowledge_graph=kg)
        )
        
        return orchestrator

    async def _close_orchestrator(self, repository_full_name: str) -> None:
        """Close drivers and free memory of cached orchestrator."""
        cache_key = self._build_cache_key(repository_full_name)
        cached = self._orchestrator_cache.get(cache_key)
        if not cached:
            return
        
        orchestrator = cached.orchestrator
        # Close KG drivers in all sub-agents to release connection pools
        agents_to_check = []
        if hasattr(orchestrator, "doc_synthesizer") and orchestrator.doc_synthesizer:
            ds = orchestrator.doc_synthesizer
            if hasattr(ds, "sub_agents") and isinstance(ds.sub_agents, dict):
                agents_to_check.extend(ds.sub_agents.values())
        if hasattr(orchestrator, "changelog_agent") and orchestrator.changelog_agent:
            agents_to_check.append(orchestrator.changelog_agent)
            
        for agent in agents_to_check:
            if hasattr(agent, "knowledge_graph") and agent.knowledge_graph:
                kg = agent.knowledge_graph
                if hasattr(kg, "kg") and hasattr(kg.kg, "_driver"):
                    try:
                        kg.kg._driver.close()
                    except (OSError, RuntimeError, AttributeError) as exc:
                        logger.debug("Failed to close KG driver: %s", exc)

    async def _get_orchestrator(self, repository_full_name: str) -> OrchestratorAgent:
        cache_key = self._build_cache_key(repository_full_name)
        async with self._cache_lock:
            now = time.monotonic()
            # Evict stale entries
            stale = [
                k for k, v in self._orchestrator_cache.items()
                if now - v.last_used > self._ORCHESTRATOR_TTL_SECONDS
            ]
            for k in stale:
                logger.info("Evicting stale orchestrator from cache: %s", k)
                await self._close_orchestrator(k)
                del self._orchestrator_cache[k]

            if cache_key in self._orchestrator_cache:
                entry = self._orchestrator_cache[cache_key]
                entry.last_used = now
                self._orchestrator_cache.move_to_end(cache_key)
                return entry.orchestrator

            # LRU eviction when at capacity
            if len(self._orchestrator_cache) >= self._MAX_CACHED_ORCHESTRATORS:
                oldest_key, _ = next(iter(self._orchestrator_cache.items()))
                logger.info("Evicting LRU oldest orchestrator from cache: %s", oldest_key)
                await self._close_orchestrator(oldest_key)
                del self._orchestrator_cache[oldest_key]

            orchestrator = await self._build_orchestrator(repository_full_name, store=await self._get_store())
            self._orchestrator_cache[cache_key] = CachedOrchestrator(orchestrator)
            return orchestrator

    @staticmethod
    def _resolve_task_type(task: DocumentationTask) -> str:
        has_update_payload = bool(
            task.added_nodes or task.modified_nodes or task.deleted_nodes or task.files or task.commit_message
        )

        if task.metadata.task_type == TaskType.INITIALIZE:
            return "initialize"
        if task.metadata.task_type in (TaskType.UPDATE, TaskType.PARTIAL):
            return "update" if has_update_payload else "initialize"
        # Regenerate / unknown are treated as update when there are changes.
        return "update" if has_update_payload else "initialize"

    @staticmethod
    async def _build_task_data_async(task: DocumentationTask) -> Dict[str, Any]:
        commits: List[Dict[str, Any]] = []
        commit_messages = list(task.commit_message or [])
        commit_shas = task.config.get("commit_sha") or []

        if not isinstance(commit_shas, list):
            commit_shas = []

        for i, message in enumerate(commit_messages):
            commit_entry: Dict[str, Any] = {"message": message}
            if i < len(commit_shas) and commit_shas[i]:
                commit_entry["sha"] = commit_shas[i]
            commits.append(commit_entry)
        # Attempt to load latest persisted/generated documents (README, diagrams, API, CHANGELOG)
        repo_config_id = task.config.get("repo_id")

        def _latest_content_for_types(repo_id: str | None, candidates: list[str]) -> dict | None:
            if not repo_id:
                return None
            for t in candidates:
                try:
                    row = DocumentStore.get_latest_generated_document(repo_id, t)
                    if row and isinstance(row, dict):
                        return row
                except Exception:
                    continue
            return None

        def _latest_contents_list(repo_id: str | None, candidates: list[str]) -> list:
            if not repo_id:
                return []
            result = []
            try:
                # Try each candidate doc_type and collect recent entries
                for t in candidates:
                    result.extend(DocumentStore.get_generated_documents(repo_id, doc_type=t, limit=50))
            except Exception:
                return []
            return result

        # Map logical artifact -> possible doc_type values stored in DB
        readme_candidates = ["README", "readme", "README.md", "OTHER"]
        changelog_candidates = ["CHANGELOG", "changelog", "CHANGELOG.md"]
        api_candidates = ["API_REFERENCE", "API_DOCUMENTATION", "API", "api"]
        diagram_candidates = ["DIAGRAM", "DIAGRAMS", "diagram", "diagrams", "uml"]


        current_readme_contents = _latest_contents_list(repo_config_id, readme_candidates)
        current_diagram_contents = _latest_contents_list(repo_config_id, diagram_candidates)
        current_api_doc_files = _latest_contents_list(repo_config_id, api_candidates)
        current_changelog_content = _latest_content_for_types(repo_config_id, changelog_candidates)
        if current_changelog_content is None:
            current_changelog_content = {}

        has_api = task.config.get("has_api", False)
        has_cli = task.config.get("has_cli", False)
        has_tests = task.config.get("has_tests", False)

        if repo_config_id:
            def _init_kg_and_query():
                from app.infrastructure.knowledge_graph.neo4j import Neo4jKG
                kg_client = Neo4jKG(repo_id=repo_config_id)
                cypher = """
                MATCH (n:KGNode)
                WHERE n.repo_id = $repo_id
                WITH coalesce(toLower(n.file_path), "") AS p, coalesce(n.kind, "") AS kind
                RETURN 
                  max(CASE WHEN kind = 'ENDPOINT' OR p CONTAINS '/api/' OR p STARTS WITH 'api/' OR p CONTAINS '/routes/' OR p STARTS WITH 'routes/' THEN 1 ELSE 0 END) = 1 AS kg_has_api,
                  max(CASE WHEN p CONTAINS '/cli/' OR p STARTS WITH 'cli/' OR p ENDS WITH '__main__.py' THEN 1 ELSE 0 END) = 1 AS kg_has_cli,
                  max(CASE WHEN p CONTAINS '/tests/' OR p STARTS WITH 'tests/' OR p CONTAINS '/test/' OR p STARTS WITH 'test/' OR p CONTAINS 'test_' OR p ENDS WITH '_test.py' THEN 1 ELSE 0 END) = 1 AS kg_has_tests
                """
                rows = kg_client.query(cypher, {"repo_id": repo_config_id})
                kg_client.close()
                return rows
            
            try:
                rows = await asyncio.wait_for(asyncio.to_thread(_init_kg_and_query), timeout=15.0)
                if rows:
                    if rows[0].get("kg_has_api"): has_api = True
                    if rows[0].get("kg_has_cli"): has_cli = True
                    if rows[0].get("kg_has_tests"): has_tests = True
            except Exception as e:
                logger.warning("Failed to query KG for task_data traits: %s", e)

        project_types = list(task.config.get("project_types") or [])
        tech_stack = list(task.config.get("tech_stack") or [])
        if has_api and "api" not in project_types:
            project_types.append("api")
        if has_cli and "cli" not in project_types:
            project_types.append("cli")

        def _fetch_agent_configs(repo_id: str | None) -> dict:
            if not repo_id:
                return {}
            try:
                from app.infrastructure.persistence.relational_db.repository_store import RepositoryStore
                return RepositoryStore.get_repository_config(repo_id)
            except Exception as e:
                logger.warning("Failed to fetch repository config from DB: %s", e)
                return {}

        db_configs = await asyncio.to_thread(_fetch_agent_configs, repo_config_id or task.repository.full_name)
        agent_configs = dict(db_configs) if db_configs else {}
        agent_configs.update(task.config.get("agent_configs", {}))

        logger.info("Main: Resolved final agent configs from DB and Payload: %s", agent_configs)

        return {
            "repository": {
                "name": task.repository.name,
                "owner": task.repository.owner,
                "full_name": task.repository.full_name,
                "description": task.repository.description or "",
                "language": task.repository.language or "",
                "topics": task.repository.topics,
                "default_branch": task.repository.default_branch,
                "clone_url": task.repository.clone_url,
                "html_url": task.repository.html_url,
                "has_api": has_api,
                "has_cli": has_cli,
                "has_tests": has_tests,
                "project_types": project_types,
                "tech_stack": tech_stack,
            },
            "commits": commits,
            "added": list(task.added_nodes or []),
            "modified": list(task.modified_nodes or []),
            "deleted": list(task.deleted_nodes or []),
            "files": task.files,
            "current_readme_files": current_readme_contents,
            "current_diagram_files": current_diagram_contents,
            "current_api_doc_files": current_api_doc_files,
            "current_change_log_file": current_changelog_content,
            "agent_configs": agent_configs,
            "project_id": task.config.get("project_id")
        }

    @staticmethod
    def _extract_comment_generated_files(orchestrator_result: Dict[str, Any]) -> List[DocumentationFile]:
        generated: List[Dict[str, Any]] = []

        agent_results = orchestrator_result.get("agent_results")
        if not isinstance(agent_results, dict):
            return generated

        doc_result = agent_results.get("doc_synthesizer")
        if not isinstance(doc_result, dict):
            return generated

        metadata = doc_result.get("metadata")
        if not isinstance(metadata, dict):
            return generated

        sub_agent_results = metadata.get("sub_agent_results")
        if not isinstance(sub_agent_results, dict):
            return generated

        comments_result = sub_agent_results.get("comments")
        if not isinstance(comments_result, dict):
            return generated

        file_results = comments_result.get("file_results")
        if not isinstance(file_results, list):
            return generated

        for file_result in file_results:
            if not isinstance(file_result, dict):
                continue

            file_path = str(file_result.get("file_path") or "").strip()
            if not file_path:
                continue

            updated_content = file_result.get("updated_content")
            if updated_content is None:
                continue

            patches = file_result.get("patches")
            patch_count = len(patches) if isinstance(patches, list) else 0
            generated.append(
                DocumentationFile(
                    path = file_path,
                    content = str(updated_content),
                    doc_type = DocumentationType.CODE_FILE,
                    format = OutputFormat.code,
                    metadata = {
                        "artifact_type": "commented_source",
                        "source_agent": "comments",
                        "patch_count": str(patch_count),
                    },
                )
            )

        return generated

    @staticmethod
    def _extract_diagram_generated_files(orchestrator_result: Dict[str, Any]) -> List[DocumentationFile]:
        generated: List[DocumentationFile] = []

        agent_results = orchestrator_result.get("agent_results")
        if not isinstance(agent_results, dict):
            return generated

        doc_result = agent_results.get("doc_synthesizer")
        if not isinstance(doc_result, dict):
            return generated

        metadata = doc_result.get("metadata")
        if not isinstance(metadata, dict):
            return generated

        generated_diagrams = metadata.get("generated_diagrams", {})
        if not isinstance(generated_diagrams, dict) or not generated_diagrams:
            return generated

        sub_agent_results = metadata.get("sub_agent_results", {})
        diagrams_result = sub_agent_results.get("diagrams", {})
        if not diagrams_result or diagrams_result.get("status") != "success":
            return generated

        content_str = diagrams_result.get("content")
        if not content_str:
            return generated

        try:
            diagrams_content = json.loads(content_str)
        except Exception:
            # could not parse json
            logger.error("Failed to parse diagram content as JSON: %s", content_str)
            return generated

        if not isinstance(diagrams_content, dict):
            return generated

        base_url = "https://kroki.io"
        env_url = os.environ.get("KROKI_URL", "").strip()
        if env_url and env_url.lower() not in ("disabled", "false", "0", "off"):
            base_url = env_url.rstrip("/")

        context = ssl.create_default_context()
        for key, path in generated_diagrams.items():
            if key not in diagrams_content:
                continue

            diagram_raw = diagrams_content[key]
            
            # Determine syntax from diagram spec metadata
            diagram_spec = None
            if isinstance(metadata, dict):
                sub_results = metadata.get("sub_agent_results", {})
                if isinstance(sub_results, dict):
                    diagrams_meta = sub_results.get("diagrams", {})
                    if isinstance(diagrams_meta, dict):
                        diagram_spec = diagrams_meta.get("metadata", {}).get("diagram_specs", {}).get(key)
            
            # Default to mermaid if syntax not specified
            syntax = "mermaid"
            if diagram_spec and isinstance(diagram_spec, dict):
                syntax = str(diagram_spec.get("syntax", "mermaid")).lower()
            
            # 1. Always commit the raw DSL
            out_format = OutputFormat.MERMAID if "mermaid" in syntax else OutputFormat.PLANTUML
            ext = ".mmd" if "mermaid" in syntax else (".puml" if "plantuml" in syntax else ".txt")
            mmd_path = os.path.splitext(path)[0] + ext
            generated.append(DocumentationFile(
                path=mmd_path,
                content=diagram_raw,
                format=out_format,
                doc_type=DocumentationType.DIAGRAM,
                metadata={
                    "artifact_type": "diagram_source",
                    "source_agent": "uml_agent",
                    "diagram_key": key,
                }
            ))

            # KROKI SVG RENDERING BYPASSED:
            # The user prefers to always send the raw diagram DSL (e.g. .mmd, .puml) directly 
            # as it is natively supported by GitHub and avoids unuseful Kroki rendering/network dependencies.
            # To revert back to Kroki SVG rendering, simply uncomment the try-except block below:
            # 
            # try:
            #     # Route to correct Kroki endpoint based on syntax
            #     if "plantuml" in syntax:
            #         url = f"{base_url}/plantuml/svg"
            #     else:
            #         url = f"{base_url}/mermaid/svg"
            #         
            #     body = diagram_raw.encode("utf-8")
            #     req = urllib.request.Request(
            #         url,
            #         data=body,
            #         method="POST",
            #         headers={
            #             "Content-Type": "text/plain; charset=utf-8",
            #             "Accept": "image/svg+xml"
            #         }
            #     )
            #     with urllib.request.urlopen(req, timeout=30, context=context) as resp:
            #         if resp.status == 200:
            #             svg_content = resp.read().decode("utf-8")
            #             generated.append(DocumentationFile(
            #                 path=path,
            #                 content=svg_content,
            #                 format=OutputFormat.HTML, # SVG mapping
            #                 doc_type=DocumentationType.DIAGRAM,
            #                 metadata={
            #                     "artifact_type": "diagram",
            #                     "source_agent": "uml_agent",
            #                 }
            #             ))
            # except Exception as e:
            #     logger.error("Failed to render diagram '%s' with Kroki: %s. Preserving source file.", key, e)
            #     # No fallback .md file is generated, since we already output the DSL file above,
            #     # which GitHub natively supports. This avoids cluttering the user's PR.

        return generated

    @staticmethod
    def _extract_generated_files(
        orchestrator_result: Dict[str, Any],
        existing_files: Optional[List[Dict[str, Any]]] = None,
    ) -> List[DocumentationFile]:
        generated: List[DocumentationFile] = []
        documentation = orchestrator_result.get("documentation")
        changelog = orchestrator_result.get("changelog")

        if documentation:
            generated.append(DocumentationFile(path="README.md", content= documentation, doc_type=DocumentationType.README, format=OutputFormat.MARKDOWN, is_main_readme=True))
        if changelog:
            generated.append(DocumentationFile(path="CHANGELOG.md", content= changelog, doc_type=DocumentationType.CHANGELOG, format=OutputFormat.MARKDOWN))
        
        # Extract project-level README if present (only for main repos)
        try:
            agent_results = orchestrator_result.get("agent_results") or {}
            doc_result = agent_results.get("doc_synthesizer") if isinstance(agent_results, dict) else {}
            doc_meta = doc_result.get("metadata") if isinstance(doc_result, dict) else {}
            if isinstance(doc_meta, dict):
                project_readme = doc_meta.get("project_readme")
                topology_snapshot = doc_meta.get("topology_edge_snapshot") or []
                if project_readme and isinstance(project_readme, str) and project_readme.strip():
                    generated.append(DocumentationFile(
                        path="PROJECT_README.md",
                        content=project_readme,
                        doc_type=DocumentationType.README,
                        format=OutputFormat.MARKDOWN,
                        is_main_readme=False,
                        metadata={
                            "artifact_type": "project_readme",
                            "topology_edge_snapshot": topology_snapshot,
                        }
                    ))
        except Exception as exc:
            logger.warning("Failed to extract project README: %s", exc)

        # Include additional markdown files (module READMEs, feature docs, etc.)
        # from readme_outputs produced by the README agent's markdown_outputs config.
        try:
            agent_results = orchestrator_result.get("agent_results") or {}
            doc_result = agent_results.get("doc_synthesizer") if isinstance(agent_results, dict) else {}
            doc_meta = doc_result.get("metadata") if isinstance(doc_result, dict) else {}
            if isinstance(doc_meta, dict):
                readme_outputs = doc_meta.get("readme_outputs") or []
                for idx, ro in enumerate(readme_outputs):
                    if not isinstance(ro, dict):
                        continue
                    file_path = ro.get("file_path") or ""
                    content = ro.get("content") or ""
                    # Skip the primary README.md — already added above via `documentation`
                    if not file_path or not content or file_path.lower() in ("readme.md", ""):
                        continue
                    generated.append(DocumentationFile(
                        path=file_path,
                        content=content,
                        doc_type=DocumentationType.README,
                        format=OutputFormat.MARKDOWN,
                        is_main_readme=False,
                    ))
        except Exception:
            pass  # non-fatal — additional MDs are supplementary

        # Include API documentation if present in doc_synthesizer metadata
        try:
            agent_results = orchestrator_result.get("agent_results") or {}
            doc_result = agent_results.get("doc_synthesizer") if isinstance(agent_results, dict) else {}
            doc_meta = doc_result.get("metadata") if isinstance(doc_result, dict) else {}
            api_content = ""
            if isinstance(doc_meta, dict):
                api_content = str(doc_meta.get("api_documentation") or "")
            # Fallback: top-level api_documentation key (older shape)
            if not api_content:
                api_content = str(orchestrator_result.get("api_documentation") or "")
            def _normalize_text(value: str) -> str:
                if not isinstance(value, str):
                    return value
                return value.replace("\\r\\n", "\n").replace("\\n", "\n").replace("\\r", "\n")

            if api_content.strip():
                generated.append(DocumentationFile(path="api_documentation.yaml", content= _normalize_text(api_content), doc_type=DocumentationType.API_REFERENCE, format=OutputFormat.YAML))
        except Exception:
            # non-fatal — if structure unexpected, skip API file
            pass

        generated.extend(WorkflowRuntime._extract_comment_generated_files(orchestrator_result))
        generated.extend(WorkflowRuntime._extract_diagram_generated_files(orchestrator_result))

        # Merge unchanged files from current PR branch to prevent deletion on PR update
        if existing_files:
            generated_paths = {f.path.lower() for f in generated}
            for ext_file in existing_files:
                path = ext_file.get("path")
                content = ext_file.get("content")
                if path and content and path.lower() not in generated_paths:
                    # Determine doc type and format based on file path
                    doc_type = DocumentationType.README
                    fmt = OutputFormat.MARKDOWN
                    
                    lower_path = path.lower()
                    if lower_path.endswith("changelog.md"):
                        doc_type = DocumentationType.CHANGELOG
                    elif lower_path.endswith(".mmd") or lower_path.endswith(".puml") or "diagram" in lower_path:
                        doc_type = DocumentationType.DIAGRAM
                        fmt = OutputFormat.MERMAID if lower_path.endswith(".mmd") else OutputFormat.PLANTUML
                    elif lower_path.endswith(".py") or lower_path.endswith(".js") or lower_path.endswith(".ts"):
                        doc_type = DocumentationType.CODE_FILE
                        fmt = OutputFormat.code
                    elif "api" in lower_path:
                        doc_type = DocumentationType.API_REFERENCE
                        fmt = OutputFormat.YAML if (lower_path.endswith(".yaml") or lower_path.endswith(".yml")) else OutputFormat.MARKDOWN
                    
                    generated.append(DocumentationFile(
                        path=path,
                        content=content,
                        doc_type=doc_type,
                        format=fmt,
                        is_main_readme=(path.lower() == "readme.md")
                    ))

        return generated

    async def _run_task_async(self, task: DocumentationTask) -> Dict[str, Any]:
        repository_full_name = task.repository.full_name
        repository_uri = repository_full_name
        task_type = self._resolve_task_type(task)
        
        # Start tracking metrics early to capture full end-to-end latency
        emitter = None
        try:
            settings = get_settings()
            artifacts_root = Path(settings.artifacts_root)
            repo_folder_name = repository_full_name.replace("/", "_").replace(":", "_")
            emitter = create_emitter_for_repo(repo_folder_name, artifacts_root)
            emitter.start_run(repository_full_name)
        except Exception as exc:
            logger.warning(f"Failed to initialize CLEAR metrics emitter: {exc}")

        task_data = await self._build_task_data_async(task)
        logger.debug("Task Files: %s", task_data["files"])
        user_id = task.config.get("user_id")

        agent_feedback = task.config.get("agent_feedback")
        pr_review_comments = task.config.get("pr_review_comments")
        
        logger.debug(
            "Main: Checking task.config for feedback. "
            "Task ID: %s, Task Type: %s, Repository: %s, "
            "agent_feedback present: %s, pr_review_comments present: %s",
            task.task_id,
            task_type,
            repository_full_name,
            agent_feedback is not None,
            pr_review_comments is not None
        )
        
        # Validate feedback transmission for REGENERATE tasks
        if task.metadata.task_type == TaskType.REGENERATE:
            is_rejection = task.config.get("is_rejection", False)
            pr_number = task.config.get("pr_number")
            original_commit_sha = task.config.get("original_commit_sha")
            
            logger.info(
                "Main: Processing REGENERATE task. "
                "Task ID: %s, Repository: %s, Is Rejection: %s, PR Number: %s, "
                "Original Commit SHA: %s, Feedback present: %s",
                task.task_id,
                repository_full_name,
                is_rejection,
                pr_number,
                original_commit_sha,
                agent_feedback is not None or pr_review_comments is not None
            )
            
            if not agent_feedback and not pr_review_comments:
                logger.warning(
                    "Main: REGENERATE task received without feedback data. "
                    "This may indicate a data transmission issue from Github-Integration-Service. "
                    "Task ID: %s, Repository: %s, Is Rejection: %s, PR Number: %s, "
                    "Original Commit SHA: %s, Config keys: %s",
                    task.task_id,
                    repository_full_name,
                    is_rejection,
                    pr_number,
                    original_commit_sha,
                    list(task.config.keys())
                )
            else:
                feedback_summary = ""
                if agent_feedback:
                    feedback_text = agent_feedback.get("feedback", "")
                    feedback_summary = f"agent_feedback length: {len(feedback_text)} chars"
                if pr_review_comments:
                    feedback_summary += f", pr_review_comments count: {len(pr_review_comments)}"
                
                logger.info(
                    "Main: REGENERATE task with feedback received. "
                    "Task ID: %s, Repository: %s, PR Number: %s, Is Rejection: %s, %s",
                    task.task_id,
                    repository_full_name,
                    pr_number,
                    is_rejection,
                    feedback_summary
                )
        else:
            logger.debug(
                "Main: Non-REGENERATE task, skipping feedback validation. "
                "Task ID: %s, Task Type: %s",
                task.task_id,
                task_type
            )
        
        # Add feedback to task_data for agents that need it
        if agent_feedback:
            task_data["agent_feedback"] = agent_feedback
            logger.debug(
                "Main: Added agent_feedback to task_data. "
                "Task ID: %s, Feedback length: %d chars",
                task.task_id,
                len(agent_feedback.get("feedback", ""))
            )
        if pr_review_comments:
            task_data["pr_review_comments"] = pr_review_comments
            logger.debug(
                "Main: Added pr_review_comments to task_data. "
                "Task ID: %s, Comments count: %d",
                task.task_id,
                len(pr_review_comments)
            )

        orchestrator = await self._get_orchestrator(repository_full_name)
        try:
            result = await orchestrator.run(
                task_id=str(task.task_id),
                repository_id=repository_uri,
                task_type=task_type,
                task_data=task_data,
                user_id=user_id,
                agent_feedback=agent_feedback,
                pr_review_comments=pr_review_comments,
            )

            generated_files = self._extract_generated_files(result, task.config.get("current_readme_files"))

            # Emit CLEAR metrics for evaluation and monitoring
            try:
                if emitter is not None:
                    # Set milestones based on orchestrator execution
                    emitter.set_milestone("M1_task_classified", True)
                    emitter.set_milestone("M2_kg_context_retrieved", True)
                    
                    final_output = result.get("final_output", {}) or result
                    if final_output.get("documentation") or final_output.get("changelog") or final_output.get("agent_results"):
                        emitter.set_milestone("M3_all_agents_produced_output", True)
                    
                    # Extract QA results and set M4/M5 milestones
                    agent_results = result.get("agent_results", {})
                    
                    # Collect QA results from both orchestrator-level QA (changelog) and DocSynthesizer internal QA
                    all_qa_results = []
                    
                    # 1. Orchestrator-level QA (changelog verifier)
                    qa_result = agent_results.get("qa_verifier", {})
                    qa_metadata = qa_result.get("metadata", {})
                    if qa_metadata:
                        all_qa_results.append(qa_metadata)
                    
                    # 2. DocSynthesizer internal QA (readme, diagrams, api, comments)
                    doc_result = agent_results.get("doc_synthesizer", {})
                    doc_metadata = doc_result.get("metadata", {})
                    doc_qa_results = doc_metadata.get("qa_results", {}) if isinstance(doc_metadata, dict) else {}
                    for agent_qa in doc_qa_results.values():
                        if isinstance(agent_qa, dict) and agent_qa.get("verification_passed") is not None:
                            all_qa_results.append(agent_qa)
                    
                    # Aggregate QA outcomes across all verified artifacts
                    total_artifacts_evaluated = len(all_qa_results)
                    actual_total_artifacts = len(generated_files) if generated_files else total_artifacts_evaluated
                    
                    tier1_pass = 0
                    tier2_pass = 0
                    tier3_pass = 0
                    overall_scores = []
                    
                    for qa_meta in all_qa_results:
                        tier1_result = qa_meta.get("tier1_result", {})
                        if tier1_result and tier1_result.get("passed"):
                            tier1_pass += 1
                        
                        tier2_result = qa_meta.get("tier2_result", {})
                        if tier2_result and tier2_result.get("passed"):
                            tier2_pass += 1
                        
                        tier3_result = qa_meta.get("tier3_result", {})
                        if tier3_result and tier3_result.get("passed"):
                            tier3_pass += 1
                        
                        score = qa_meta.get("overall_score", 0.0)
                        if score is not None:
                            overall_scores.append(score)
                    
                    # Set M4: tier1 syntax passed (if any artifact passed tier1)
                    m4_passed = tier1_pass > 0 if total_artifacts_evaluated > 0 else False
                    emitter.set_milestone("M4_qa_tier1_syntax_passed", m4_passed)
                    
                    # Set M5: tier2 semantic passed (if any artifact passed tier2)
                    m5_passed = tier2_pass > 0 if total_artifacts_evaluated > 0 else False
                    emitter.set_milestone("M5_qa_tier2_semantic_passed", m5_passed)
                    
                    # Set M6: PR opened (check if pull_request_url exists in result)
                    pull_request_url = result.get("pull_request_url") or final_output.get("pull_request_url")
                    m6_passed = bool(pull_request_url)
                    emitter.set_milestone("M6_pr_opened", m6_passed)
                    
                    # Set QA outcomes if available
                    if actual_total_artifacts > 0 and overall_scores:
                        overall_score = sum(overall_scores) / len(overall_scores)
                        
                        emitter.set_qa_outcomes(
                            pass_rate=overall_score,
                            tier1_pass=tier1_pass,
                            tier2_pass=tier2_pass,
                            tier3_pass=tier3_pass,
                            total_artifacts=actual_total_artifacts,
                        )
                    
                    # Record agent failures for reliability metrics
                    failed_agents = result.get("agents_failed", [])
                    for agent in failed_agents:
                        emitter.record_agent_failure(agent)
                    
                    # Recursive function to record sub-agents and top-level agents' metrics
                    def record_agent_metrics(name: str, agent_result_data: dict):
                        if not isinstance(agent_result_data, dict):
                            return
                        
                        status = agent_result_data.get("status")
                        if status in ("failed", "error"):
                            emitter.record_agent_failure(name)
                            
                        metadata = agent_result_data.get("metadata", {})
                        if not isinstance(metadata, dict):
                            metadata = {}
                            
                        # Record latency
                        execution_time = metadata.get("execution_time_seconds")
                        if execution_time is not None:
                            emitter.record_agent_latency(name, execution_time)
                        # Record cost
                        estimated_cost = metadata.get("estimated_cost_usd")
                        if estimated_cost is not None:
                            emitter.record_agent_cost(name, estimated_cost)
                        # Record retries
                        retry_count = metadata.get("retry_count", 0)
                        if retry_count > 0:
                            for _ in range(retry_count):
                                emitter.record_retry()
                                
                        # Recursively check for sub-agents
                        sub_agent_results = metadata.get("sub_agent_results", {})
                        if isinstance(sub_agent_results, dict):
                            for sub_name, sub_data in sub_agent_results.items():
                                record_agent_metrics(sub_name, sub_data)

                    # Record agent latency, cost, retry, and failure metrics from agent results
                    agent_results = result.get("agent_results", {})
                    for agent_name, agent_data in agent_results.items():
                        record_agent_metrics(agent_name, agent_data)
                    
                    # Emit the CLEAR metrics sidecar
                    clear_path = emitter.emit()
                    logger.info(f"CLEAR metrics saved to: {clear_path}")
            except Exception as exc:
                logger.warning(f"Failed to emit CLEAR metrics for {repository_full_name}: {exc}")

            failed_agents = result.get("agents_failed", [])
            if failed_agents and generated_files:
                status = TaskStatus.PARTIAL_SUCCESS
            elif failed_agents:
                status = TaskStatus.FAILED
            else:
                status = TaskStatus.COMPLETED

            return {
                "status": status,
                "generated_files": generated_files,
                "repo_id": task.config.get("repo_id") or task.repository.full_name,
                "project_id": task.config.get("project_id"),
            }
        finally:
            kg_client = task_data.get("kg")
            if kg_client and hasattr(kg_client, "close"):
                kg_client.close()

    def handle_task(self, task: DocumentationTask) -> Dict[str, Any]:
        try:
            return asyncio.run(self._run_task_async(task))
        except Exception as exc:
            logger.exception("Workflow execution failed for task %s", task.task_id)
            return {
                "status": TaskStatus.FAILED,
                "generated_files": [],
                "repo_id": task.config.get("repo_id") or task.repository.full_name,
                "project_id": task.config.get("project_id"),
                "errors": [{"code": "WORKFLOW_ERROR", "message": str(exc)}],
            }


def main() -> None:
    setup_logging()
    runtime = WorkflowRuntime()
    mq_service = get_mq_service()

    logger.info("Starting workflow service consumer (async mode)")
    try:
        asyncio.run(mq_service.start_consuming_async(runtime._run_task_async))
    except KeyboardInterrupt:
        logger.info("🛑 Service shutting down gracefully")


if __name__ == "__main__":
    main()
