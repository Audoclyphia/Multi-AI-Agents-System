"""
UML relational verification strategy.

Verification approach:
1. Parse Mermaid syntax to extract claimed edges (src, rel, dst)
   and claimed class attributes (class_name, [members])
2. Resolve entity names to KG URIs via entity_resolution.resolve_entity()
3. For each claimed edge: call Neo4jKG.get_related_nodes(src_uri) and check
   whether dst_uri appears in the result (forward check), or vice-versa
   (reverse check at reduced confidence).
4. For each claimed class attribute: check whether the KG node for that class
   has a child FUNCTION/INTERFACE node with the matching name.
5. Score = (verified_edges + verified_attrs) / (total_edges + total_attrs)

Why NOT NLI here:
  NLI models are trained on natural language entailment, not graph topology.
  "AuthService --> JwtValidator" is a structural assertion, not a semantic one.
  The correct verifier is get_related_nodes(), not a cross-encoder.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.runnables.config import RunnableConfig

from ..state import QAVerifierState, ClaimVerdict, TierResult
from ..verifier_config import TIER2_PASS_SCORE
from .base import DocVerificationStrategy
from .registry import StrategyRegistry
from app.infrastructure.knowledge_graph.entity_resolution import resolve_entity

logger = logging.getLogger(__name__)

# Mermaid relationship syntax → KG relation type mapping
# "any" means we accept any relationship type (undirected check)
_MERMAID_REL_TO_KG: Dict[str, Optional[str]] = {
    "--|>":  "INHERITS",
    "..|>":  "IMPLEMENTS",
    "-->":   None,          # dependency / usage — accept any KG edge
    "--*":   "CONTAINS",
    "--o":   "CONTAINS",
    "<|--":  "INHERITS",    # reversed direction in diagram
    "..>":   None,
}

# PlantUML equivalents (isn't even implemented/supported yet)
_PLANTUML_REL_TO_KG: Dict[str, Optional[str]] = {
    "extends":    "INHERITS",
    "implements": "IMPLEMENTS",
    "uses":       "USES",
    "-->":        None,
    "<--":        None,
}


@StrategyRegistry.register
class UMLRelationalStrategy(DocVerificationStrategy):

    @property
    def doc_type(self) -> str:
        return "uml"

    async def verify(
        self,
        state: QAVerifierState,
        config: RunnableConfig,
    ) -> Dict[str, Any]:
        kg = config["configurable"].get("kg")
        doc = state.get("document_content", "")
        repo_id = state.get("repository_id", "")

        if not doc.strip():
            return self._vacuous_pass()

        # Detect diagram type and parse accordingly
        if "classDiagram" in doc:
            edges, attr_claims = self._parse_mermaid_class(doc)
        elif "sequenceDiagram" in doc:
            edges = self._parse_mermaid_sequence(doc)
            attr_claims = []
        elif any(kw in doc for kw in ["architecture-beta", "flowchart", "graph"]) or any(c4 in doc for c4 in ["C4Context", "C4Container", "C4Component"]):
            edges = self._parse_mermaid_arch(doc)
            attr_claims = []
        else:
            # PlantUML or unknown — attempt generic edge extraction
            edges = self._parse_plantuml(doc)
            attr_claims = []

        if not edges and not attr_claims:
            logger.info("UMLRelationalStrategy: no parseable edges, passing vacuously")
            return self._vacuous_pass()

        verdicts: List[ClaimVerdict] = []
        used_uris: List[str] = []

        # --- Edge verification ---
        for src_name, kg_rel, dst_name in edges:
            verdict = await self._verify_edge(
                src_name, kg_rel, dst_name, kg, repo_id
            )
            verdicts.append(verdict)
            if verdict.get("source_node_uri"):
                used_uris.append(verdict["source_node_uri"])

        # --- Attribute / member verification ---
        for class_name, members in attr_claims:
            attr_verdicts = await self._verify_class_members(
                class_name, members, kg, repo_id
            )
            verdicts.extend(attr_verdicts)

        # --- Scoring ---
        if not verdicts:
            return self._vacuous_pass()

        n_verified = sum(1 for v in verdicts if v.get("label") == "entailment")
        score = n_verified / len(verdicts)
        passed = score >= TIER2_PASS_SCORE

        issues = []
        if not passed:
            failed = [v["claim"] for v in verdicts if v.get("label") == "contradiction"]
            issues.append(
                f"UML relationship/attribute mismatch ({len(failed)} of {len(verdicts)} checks failed). "
                f"Examples: {failed[:3]}"
            )

        logger.info(
            "UMLRelationalStrategy: score=%.2f passed=%s edges=%d attrs=%d",
            score, passed, len(edges), sum(len(m) for _, m in attr_claims),
        )
        return {
            "tier2_result": TierResult(
                tier=2, passed=passed, score=score,
                issues=issues, used_node_uris=list(set(used_uris)),
                claim_verdicts=verdicts,
            )
        }

    # ------------------------------------------------------------------
    # Edge verification
    # ------------------------------------------------------------------

    async def _verify_edge(
        self,
        src_name: str,
        kg_rel: Optional[str],
        dst_name: str,
        kg,
        repo_id: str,
    ) -> ClaimVerdict:
        claim_text = f"{src_name} -[{kg_rel or 'any'}]-> {dst_name}"

        if not kg:
            return ClaimVerdict(claim=claim_text, label="neutral", score=0.5,
                                rationale="no KG client available")

        # Resolve entity names to URIs
        src_rows = await resolve_entity(kg, src_name, repo_id)
        dst_rows = await resolve_entity(kg, dst_name, repo_id)

        if not src_rows or not dst_rows:
            missing = []
            if not src_rows: missing.append(src_name)
            if not dst_rows: missing.append(dst_name)
            return ClaimVerdict(
                claim=claim_text, label="neutral", score=0.5,
                rationale=f"entity not found in KG: {missing}",
            )

        src_uri = src_rows[0]["uri"]
        dst_uri = dst_rows[0]["uri"]

        # Forward check: src → dst
        related_fwd = kg.get_related_nodes(src_uri, kg_rel)
        fwd_uris = {n.uri for n in related_fwd}

        if dst_uri in fwd_uris:
            return ClaimVerdict(
                claim=claim_text, source_node_uri=src_uri,
                label="entailment", score=1.0,
                rationale=f"KG confirms {src_name} → {dst_name}",
            )

        # Reverse check: dst → src (diagram might have drawn it backwards)
        related_rev = kg.get_related_nodes(dst_uri, kg_rel)
        rev_uris = {n.uri for n in related_rev}

        if src_uri in rev_uris:
            return ClaimVerdict(
                claim=claim_text, source_node_uri=src_uri,
                label="entailment", score=0.75,   # penalised: direction is wrong
                rationale=f"KG confirms reverse: {dst_name} → {src_name} (diagram direction inverted)",
            )

        # No relationship found in either direction
        return ClaimVerdict(
            claim=claim_text, source_node_uri=src_uri,
            label="contradiction", score=0.0,
            rationale=f"KG has no edge between {src_name} and {dst_name}",
        )

    # ------------------------------------------------------------------
    # Class attribute / member verification
    # ------------------------------------------------------------------

    async def _verify_class_members(
        self,
        class_name: str,
        members: List[str],
        kg,
        repo_id: str,
    ) -> List[ClaimVerdict]:
        """
        Check whether the claimed class members (methods/fields) exist
        as child FUNCTION nodes of the CLASS node in the KG.
        """
        if not kg or not members:
            return []

        class_rows = await resolve_entity(kg, class_name, repo_id, kind="CLASS")
        if not class_rows:
            return []

        class_uri = class_rows[0]["uri"]
        child_nodes = kg.get_related_nodes(class_uri)
        child_names = {n.name.lower() for n in child_nodes if n.name}

        verdicts = []
        for member in members:
            member_clean = member.lstrip("+-~ #").split("(")[0].strip()
            if not member_clean:
                continue
            found = member_clean.lower() in child_names
            verdicts.append(ClaimVerdict(
                claim=f"{class_name}.{member_clean}",
                source_node_uri=class_uri,
                label="entailment" if found else "contradiction",
                score=1.0 if found else 0.0,
                rationale=f"{'Found' if found else 'Not found'} as child node of {class_name}",
            ))
        return verdicts

    # ------------------------------------------------------------------
    # Diagram parsers
    # ------------------------------------------------------------------

    def _parse_mermaid_class(self, doc: str) -> Tuple[List, List]:
        """Extract edges and class member claims from Mermaid classDiagram."""
        edges = []
        attr_claims = []

        # Relationship pattern: ClassA --|> ClassB or ClassA --> ClassB : label
        rel_re = re.compile(
            r'^\s*(\w+)\s*(--\|>|\.\.\|>|-->|--\*|--o|<\|--)\s*(\w+)(?:\s*:[^\n]*)?\s*$',
            re.MULTILINE,
        )
        for m in rel_re.finditer(doc):
            src, rel_sym, dst = m.group(1), m.group(2), m.group(3)
            if src and rel_sym and dst:
                kg_rel = _MERMAID_REL_TO_KG.get(rel_sym)
                edges.append((src.strip(), kg_rel, dst.strip()))

        # Class member pattern: class ClassName { members }
        class_re = re.compile(r'class\s+(\w+)\s*\{([^}]*)\}', re.DOTALL)
        for m in class_re.finditer(doc):
            class_name = m.group(1)
            raw_members = m.group(2).strip().splitlines()
            members = [
                line.strip()
                for line in raw_members
                if line.strip() and not line.strip().startswith("%%")
            ]
            if members:
                attr_claims.append((class_name, members))

        return edges, attr_claims

    def _parse_mermaid_sequence(self, doc: str) -> List:
        """Extract actor→actor call edges from Mermaid sequenceDiagram."""
        edges = []
        # Pattern: ActorA->>ActorB: message or ActorA->ActorB: message
        call_re = re.compile(r'(\w+)\s*(?:->>?|-->>?)\s*(\w+)\s*:', re.MULTILINE)
        for m in call_re.finditer(doc):
            src, dst = m.group(1), m.group(2)
            if src != dst:  # skip self-calls
                edges.append((src, None, dst))
        return edges

    def _parse_mermaid_arch(self, doc: str) -> List:
        """Extract node→node edges from architecture-beta, flowchart, or C4 diagrams."""
        edges = []
        
        # 1. Parse architecture-beta edges: e.g. api:L -- R:app
        # Format is generally: node1[:dir] -- [dir:]node2
        # Use regex to find `node1 -- node2` and strip orientations
        arch_re = re.compile(r'(\w+)(?:\:[LRTB])?\s*--\s*(?:[LRTB]\:)?(\w+)', re.MULTILINE)
        for m in arch_re.finditer(doc):
            src, dst = m.group(1), m.group(2)
            if src != dst:
                edges.append((src, None, dst))
                
        # 2. Parse flowchart/graph edges: e.g. A --> B, A -.->|label| B, A ==> B, A <--> B
        flowchart_re = re.compile(
            r'(\w+)(?:\([^)]+\)|\[[^\]]+\]|\{[^}]+\})?\s*(?:-->|-\.->|<-->|==>)\s*(?:\|[^|]+\|\s*)?(\w+)(?:\([^)]+\)|\[[^\]]+\]|\{[^}]+\})?',
            re.MULTILINE,
        )
        for m in flowchart_re.finditer(doc):
            src, dst = m.group(1), m.group(2)
            if src != dst:
                edges.append((src, None, dst))

        # 3. Parse C4 macros: e.g. Rel(user, system, "Uses"), Rel_Back(system, user, "Sends emails to")
        # Handles any Rel_*(src, dst, ...)
        c4_re = re.compile(r'Rel(?:_[A-Za-z]+)?\(\s*([\w]+)\s*,\s*([\w]+)\s*,', re.MULTILINE)
        for m in c4_re.finditer(doc):
            src, dst = m.group(1), m.group(2)
            # In C4, Rel_Back(from, to) creates an arrow pointing from `to` back to `from` visually,
            # but the semantic source of the relation is still `from` and destination is `to`.
            edges.append((src, None, dst))
                
        return edges

    def _parse_plantuml(self, doc: str) -> List:
        """Best-effort PlantUML edge extraction."""
        edges = []
        # @startuml patterns
        rel_re = re.compile(
            r'(\w+)\s+(extends|implements|uses|-->|<--)\s+(\w+)', re.MULTILINE
        )
        for m in rel_re.finditer(doc):
            src, rel_word, dst = m.group(1), m.group(2), m.group(3)
            kg_rel = _PLANTUML_REL_TO_KG.get(rel_word.lower())
            edges.append((src, kg_rel, dst))
        return edges

    @staticmethod
    def _vacuous_pass() -> Dict[str, Any]:
        return {
            "tier2_result": TierResult(
                tier=2, passed=True, score=0.75,
                issues=[], used_node_uris=[], claim_verdicts=[],
            )
        }