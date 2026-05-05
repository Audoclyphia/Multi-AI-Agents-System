"""Workflow service entrypoint.

Consumes inbound TaskResult protobuf messages from RabbitMQ and runs the
multi-agent orchestration workflow.
"""

from __future__ import annotations

import asyncio
import json
import os
import ssl
import urllib.error
import urllib.request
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
from app.infrastructure.persistence.relational_db.document_store import DocumentStore


logger = get_logger(__name__)


class WorkflowRuntime:
    """Runtime container for orchestrator dependencies and task handling."""

    def __init__(self) -> None:
        self._llm = get_chat_model()
        self._orchestrator_cache: Dict[str, OrchestratorAgent] = {}

    def _build_orchestrator(self, repository_full_name: str) -> OrchestratorAgent:
        kg: Optional[Neo4jKG] = None
        try:
            kg = Neo4jKG(repo_id=repository_full_name)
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
        )
        
        # Orchestrator-level QA specifically for Changelog
        orchestrator.register_qa_verifier(
            QAVerifierAgent(llm=self._llm, requesting_agent=AgentType.CHANGELOG_GENERATOR, knowledge_graph=kg)
        )
        
        return orchestrator

    def _get_orchestrator(self, repository_full_name: str) -> OrchestratorAgent:
        orchestrator = self._orchestrator_cache.get(repository_full_name)
        if orchestrator is None:
            orchestrator = self._build_orchestrator(repository_full_name)
            self._orchestrator_cache[repository_full_name] = orchestrator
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
    def _build_task_data(task: DocumentationTask) -> Dict[str, Any]:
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
        readme_candidates = ["README", "readme", "README.md"]
        changelog_candidates = ["CHANGELOG", "changelog", "CHANGELOG.md"]
        api_candidates = ["API_REFERENCE", "API_DOCUMENTATION", "API", "api"]
        diagram_candidates = ["DIAGRAM", "DIAGRAMS", "diagram", "diagrams", "uml"]

        current_readme_contents = _latest_contents_list(repo_config_id, readme_candidates)
        current_diagram_contents = _latest_contents_list(repo_config_id, diagram_candidates)
        current_api_contents = _latest_contents_list(repo_config_id, api_candidates)
        current_changelog_content = _latest_content_for_types(repo_config_id, changelog_candidates) or {}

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
            },
            "commits": commits,
            "added": list(task.added_nodes or []),
            "modified": list(task.modified_nodes or []),
            "deleted": list(task.deleted_nodes or []),
            "files": list(task.files or []),
            "current_readme_files": current_readme_contents,
            "current_diagram_files": current_diagram_contents,
            "current_api_doc_files": current_api_contents,
            "current_change_log_file": current_changelog_content,
            "agent_configs": task.config.get("agent_configs", {}),
        }

    @staticmethod
    def _normalize_repository_uri(full_name: str) -> str:
        return full_name if full_name.startswith("repo://") else f"repo://{full_name}"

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
    def _extract_diagram_generated_files(orchestrator_result: Dict[str, Any]) -> List[Dict[str, Any]]:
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
            
            try:
                # Route to correct Kroki endpoint based on syntax
                if "plantuml" in syntax:
                    url = f"{base_url}/plantuml/svg"
                else:
                    url = f"{base_url}/mermaid/svg"
                    
                body = diagram_raw.encode("utf-8")
                req = urllib.request.Request(
                    url,
                    data=body,
                    method="POST",
                    headers={
                        "Content-Type": "text/plain; charset=utf-8",
                        "Accept": "image/svg+xml"
                    }
                )
                with urllib.request.urlopen(req, timeout=30, context=context) as resp:
                    if resp.status == 200:
                        svg_content = resp.read().decode("utf-8")
                        generated.append({
                            "path": path,
                            "content": svg_content,
                            "format": "svg",
                            "metadata": {
                                "artifact_type": "diagram",
                                "source_agent": "uml_agent",
                            }
                        })
            except Exception as e:
                logger.error("Failed to render diagram '%s' with Kroki: %s", key, e)

        return generated

    @staticmethod
    def _extract_generated_files(orchestrator_result: Dict[str, Any]) -> List[Dict[str, Any]]:
        generated: List[DocumentationFile] = []
        documentation = orchestrator_result.get("documentation")
        changelog = orchestrator_result.get("changelog")

        if documentation:
            generated.append(DocumentationFile(path="README.md", content= documentation, doc_type=DocumentationType.README, format=OutputFormat.MARKDOWN, is_main_readme=True))
        if changelog:
            generated.append(DocumentationFile(path="CHANGELOG.md", content= changelog, doc_type=DocumentationType.CHANGELOG, format=OutputFormat.MARKDOWN))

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
        # generated.extend(WorkflowRuntime._extract_diagram_generated_files(orchestrator_result))

        return generated

    async def _run_task_async(self, task: DocumentationTask) -> Dict[str, Any]:
        repository_full_name = task.repository.full_name
        repository_uri = self._normalize_repository_uri(repository_full_name)
        task_type = self._resolve_task_type(task)
        task_data = self._build_task_data(task)
        logger.debug("Task Files: %s", task_data["files"])
        user_id = task.config.get("user_id")

        orchestrator = self._get_orchestrator(repository_full_name)
        result = await orchestrator.run(
            task_id=str(task.task_id),
            repository_id=repository_uri,
            task_type=task_type,
            task_data=task_data,
            user_id=user_id,
        )

        generated_files = self._extract_generated_files(result)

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

    logger.info("Starting workflow service consumer")
    mq_service.start_consuming(runtime.handle_task)


if __name__ == "__main__":
    main()
