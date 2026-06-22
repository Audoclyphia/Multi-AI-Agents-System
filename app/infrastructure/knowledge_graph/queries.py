"""Centralised Cypher snippets for knowledge-graph access.

All DocSynth agents (README, UML, etc.) should import queries from here so
migrating to a different backend only requires touching this module.
"""

from __future__ import annotations

from typing import Optional


def get_cross_repo_outbound_edges() -> str:
    """Outbound: this repo calls others"""
    return """
    MATCH (a:KGNode)-[r:EXTERNAL_REPO_CALL|USES]->(b:KGNode)
    WHERE a.repo_id = $repo_id AND b.repo_id <> $repo_id
    RETURN a.file_path AS from_file, type(r) AS call_type,
           b.repo_id AS target_repo_id, b.name AS target_name
    LIMIT 200
    """


def get_cross_repo_inbound_edges() -> str:
    """Inbound: others call this repo"""
    return """
    MATCH (a:KGNode)-[r:EXTERNAL_REPO_CALL|USES]->(b:KGNode)
    WHERE b.repo_id = $repo_id AND a.repo_id <> $repo_id
    RETURN a.repo_id AS source_repo_id, a.name AS source_name,
           type(r) AS call_type, b.file_path AS to_file
    LIMIT 200
    """


# ---------------------------------------------------------------------------
# README bulk retrieval
# ---------------------------------------------------------------------------

def classes_and_interfaces() -> str:
    return """
    MATCH (n:KGNode)
    WHERE n.repo_id = $repo_id
      AND n.kind IN ['CLASS', 'INTERFACE']
    OPTIONAL MATCH (n)-[r2:INHERITS|IMPLEMENTS]->(parent:KGNode)
    RETURN n.name        AS name,
           n.kind        AS kind,
           n.file_path   AS file_path,
           n.summary_purpose        AS purpose,
           n.summary_feature_domain AS feature_domain,
           collect(DISTINCT {rel_kind: type(r2), target: parent.name}) AS hierarchy
    LIMIT 50
    """


def module_hierarchy() -> str:
    return """
    MATCH (m:KGNode {kind:'MODULE'})
    WHERE m.repo_id = $repo_id
    OPTIONAL MATCH (m)-[:CONTAINS]->(sub:KGNode {kind:'MODULE'})
    RETURN m.name AS module, collect(DISTINCT sub.name) AS submodules
    """

def entity_resolution_query() -> str:
    return """
    MATCH (n:KGNode)
    WHERE n.repo_id = $repo_id
      AND toLower(n.name) CONTAINS toLower($name)
      AND ($file_path = '' OR n.file_path CONTAINS $file_path)
      AND ($kind = '' OR n.kind = $kind)
    RETURN n.name AS name,
           n.uri AS uri,
           n.file_path AS file_path,
           n.kind AS kind,
           n.summary_feature_domain AS summary_feature_domain
    ORDER BY n.file_path ASC, n.name ASC
    LIMIT 20
    """


def get_function_implementations() -> str:
    """
    Fetch all enclosed FUNCTION implementations for a given FILE or CLASS URI.

        Cypher parameters
        -----------------
        $repo_id : str – repository identifier.
        $uri     : str – URI of the FILE or CLASS node.
    """
    return """
    MATCH (n:KGNode {uri: $uri})
        WHERE (n.kind IN ['FILE', 'CLASS'])
            AND n.repo_id = $repo_id
    MATCH (n)-[:CONTAINS*1..2]->(f:KGNode {kind: 'FUNCTION'})
    RETURN f.name AS name,
           f.code_snippet AS implementation,
           f.summary_purpose AS purpose
    """


def entry_points_and_snippets() -> str:
    return """
    MATCH (n:KGNode)
    WHERE n.repo_id = $repo_id
      AND n.kind IN ['CLASS', 'FILE']
      AND (n.name CONTAINS 'Main' OR n.name CONTAINS 'App'
           OR n.name CONTAINS 'main' OR n.name CONTAINS 'index'
           OR n.file_path CONTAINS 'main')
    OPTIONAL MATCH (n)-[:CONTAINS*1..2]->(f:KGNode {kind:'FUNCTION'})
    WITH n, collect(f.code_snippet) AS function_snippets
    RETURN n.uri        AS uri,
           n.name       AS name,
           n.kind       AS kind,
           n.file_path  AS file_path,
           n.code_snippet + '\\n\\n' + reduce(s = '', snippet IN function_snippets | s + snippet + '\\n\\n') AS code_snippet,
           n.summary_purpose AS purpose
    LIMIT 8
    """


def file_summaries() -> str:
    return """
    MATCH (f:KGNode {kind:'FILE'})
    WHERE f.repo_id = $repo_id
    RETURN f.file_path      AS file_path,
           f.language       AS language,
           f.summary_purpose AS purpose,
           f.summary_feature_domain AS feature_domain,
           f.summary_is_cross_repo_candidate AS is_cross_repo_candidate,
           f.summary_outbound_calls AS outbound_calls,
           f.summary_inbound_contracts AS inbound_contracts
    LIMIT 60
    """

def api_endpoints_and_routes() -> str:
    """Return ENDPOINT and FUNCTION nodes that live in api/route source files.

    Used by the README agent to populate the API section with real endpoint
    data instead of letting the LLM infer (and hallucinate) route shapes.

    metadata_json is returned as a raw JSON string and parsed in Python
    (same pattern as function_body() and class_members()).

    Cypher parameters
    -----------------
    $repo_id : str – repository identifier.

    Returns columns
    ---------------
    file_path    – source file the handler belongs to
    handler_name – function/endpoint node name
    kind         – ENDPOINT | FUNCTION
    purpose      – LLM purpose summary
    metadata_json – raw JSON string (may contain route_path, http_method, etc.)
    code_snippet – first 500 chars of the handler source
    """
    return """
    MATCH (n:KGNode)
    WHERE n.repo_id = $repo_id
      AND (
        n.kind = 'ENDPOINT'
        OR (
          n.kind = 'FUNCTION'
          AND (
             toLower(n.file_path) CONTAINS 'api'
             OR toLower(n.file_path) CONTAINS 'route'
             OR toLower(n.file_path) CONTAINS 'endpoint'
             OR toLower(n.file_path) CONTAINS 'view'
             OR toLower(n.file_path) CONTAINS 'handler'
          )
        )
      )
    RETURN n.file_path                              AS file_path,
           n.name                                   AS handler_name,
           n.kind                                   AS kind,
           n.summary_purpose                        AS purpose,
           n.metadata_json                          AS metadata_json,
           left(coalesce(n.code_snippet, ''), 500)  AS code_snippet
    ORDER BY n.file_path, n.name
    LIMIT 40
    """

def changed_files_detail() -> str:
    return """
    MATCH (f:KGNode {kind: 'FILE'})
    WHERE f.repo_id = $repo_id
    And f.file_path IN $file_paths
    OPTIONAL MATCH (f)-[:CONTAINS]->(child:KGNode)
    RETURN f.file_path      AS file_path,
           f.language       AS language,
           f.summary_purpose AS purpose,
           f.summary_feature_domain AS feature_domain,
           collect(DISTINCT {name: child.name, kind: child.kind,
                              purpose: child.summary_purpose})[0..10] AS children
    """


def changed_files_neighbors() -> str:
    return """
    MATCH (f:KGNode {kind: 'FILE'})
    WHERE f.repo_id = $repo_id
    AND f.file_path IN $file_paths
    OPTIONAL MATCH (f)-[rel]-(n:KGNode)
    RETURN f.file_path AS file_path,
           [neighbor IN collect(DISTINCT CASE
               WHEN n IS NOT NULL AND n.kind <> 'REPOSITORY' THEN {
                   name: n.name,
                   kind: n.kind,
                   file_path: n.file_path,
                   purpose: n.summary_purpose,
                   rel: type(rel)
               }
           END) WHERE neighbor IS NOT NULL][0..20] AS neighbors
    """


# ---------------------------------------------------------------------------
# UML diagram helpers
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Diagram: Architecture
# ---------------------------------------------------------------------------

def architecture_components() -> str:
    """
    Return the most-connected MODULE and FILE nodes in a repository, together
    with their outgoing USES/DEPENDS edges to other modules/files.

    Cypher parameters
    -----------------
    $repo_id : str  – repo short-name (e.g. "myrepo") OR full name
                      (e.g. "owner/myrepo") OR full URI
                      ("repo://owner/myrepo").  All three forms are handled.
    $limit   : int  – max number of components to return (default 40).

    Returns columns
    ---------------
    component      – node name
    kind           – MODULE | FILE
    file_path      – relative path from repo root
    summary        – LLM purpose summary
    feature_domain – feature domain label
    degree         – in + out degree on USES/DEPENDS edges
    edges          – list of {k, n, fp, rel} dicts for outgoing neighbours
    """
    return """
    MATCH (n:KGNode)
    WHERE n.repo_id = $repo_id
      AND n.kind IN ['MODULE', 'FILE']

    // Degree = total USES/DEPENDS edges touching this node (in + out)
    WITH n,
         COUNT { MATCH (n)-[:USES|DEPENDS]->(:KGNode) } +
         COUNT { MATCH (:KGNode)-[:USES|DEPENDS]->(n) } AS degree

    ORDER BY degree DESC
    LIMIT $limit

    // Collect outgoing inter-component edges for diagram arrows
    OPTIONAL MATCH (n)-[rel:USES|DEPENDS]->(m:KGNode)
    WHERE m.kind IN ['MODULE', 'FILE']

    WITH n, degree,
         collect(DISTINCT {
             k:   m.kind,
             n:   m.name,
             fp:  m.file_path,
             rel: type(rel)
         }) AS edges

    RETURN n.name                   AS component,
           n.kind                   AS kind,
           n.file_path              AS file_path,
           n.summary_purpose        AS summary,
           n.summary_feature_domain AS feature_domain,
           n.summary_is_cross_repo_candidate AS is_cross_repo_candidate,
           n.summary_outbound_calls AS outbound_calls,
           n.summary_inbound_contracts AS inbound_contracts,
           degree,
           edges
    ORDER BY degree DESC
    """


def scoped_architecture_components() -> str:
    """
    Same as architecture_components() but restricted to a sub-tree of the
    repository (e.g. a single service directory "src/services").

    Cypher parameters
    -----------------
    $repo_id    : str  – repository identifier (same rules as above).
    $scope_path : str  – file_path of the MODULE / FILE that acts as the root
                         of the sub-tree (e.g. "src/services").
    $limit      : int  – max number of components to return (default 30).

    Returns columns: same as architecture_components().
    """
    return """
    // Locate the scoping root (MODULE or FILE at the given path)
    MATCH (scope_root:KGNode)
    WHERE scope_root.repo_id = $repo_id
    AND scope_root.kind IN ['MODULE', 'FILE']
      AND scope_root.file_path = $scope_path

    // Everything inside that sub-tree (depth 0 = the root itself)
    MATCH (scope_root)-[:CONTAINS*0..]->(n:KGNode)
    WHERE n.kind IN ['MODULE', 'FILE']

    WITH n,
         COUNT { MATCH (n)-[:USES|DEPENDS]->(:KGNode) } +
         COUNT { MATCH (:KGNode)-[:USES|DEPENDS]->(n) } AS degree

    ORDER BY degree DESC
    LIMIT $limit

    OPTIONAL MATCH (n)-[rel:USES|DEPENDS]->(m:KGNode)
    WHERE m.kind IN ['MODULE', 'FILE']

    WITH n, degree,
         collect(DISTINCT {
             k:   m.kind,
             n:   m.name,
             fp:  m.file_path,
             rel: type(rel)
         }) AS edges

    RETURN n.name                   AS component,
           n.kind                   AS kind,
           n.file_path              AS file_path,
           n.summary_purpose        AS summary,
           n.summary_feature_domain AS feature_domain,
           n.summary_is_cross_repo_candidate AS is_cross_repo_candidate,
           n.summary_outbound_calls AS outbound_calls,
           n.summary_inbound_contracts AS inbound_contracts,
           degree,
           edges
    ORDER BY degree DESC
    """


# ---------------------------------------------------------------------------
# Diagram: Class
# ---------------------------------------------------------------------------

def class_members() -> str:
    """
    Return every CLASS and INTERFACE in a repository with mixed FILE+CLASS snippet
    fusion, plus all their directly contained FUNCTION / ENDPOINT methods.

    Cypher parameters
    -----------------
    $repo_id : str – repository identifier.

    Returns columns
    ---------------
    uri          – stable URI of the class/interface
    class_name   – display name
    kind         – CLASS | INTERFACE
    file_path    – source file
    summary      – LLM purpose summary
    class_meta   – metadata_json of the class itself
    methods      – list of {name, purpose, kind, uri, metadata} dicts
    code_fragment– combined structural codebase for context (file imports + class definition)
    """
    return """
    // All classes and interfaces anywhere in the repo
    MATCH (cls:KGNode)
    WHERE cls.repo_id = $repo_id
    AND cls.kind IN ['CLASS', 'INTERFACE']

    // Grab parent file to borrow its structural imports/header
    OPTIONAL MATCH (file:KGNode {kind: 'FILE'})-[:CONTAINS*1..2]->(cls)

    // Direct members only (one CONTAINS hop)
    OPTIONAL MATCH (cls)-[:CONTAINS]->(member:KGNode)
    WHERE member.kind IN ['FUNCTION', 'ENDPOINT']

    WITH cls, file, coalesce(file.code_snippet, '') AS file_code,
         collect({
             name:     member.name,
             purpose:  member.summary_purpose,
             kind:     member.kind,
             uri:      member.uri,
             metadata: member.metadata_json
         }) AS methods

    // Use only class code if file isn't found
    WITH cls, methods,
         CASE WHEN file_code <> '' 
              THEN left(file_code, 400) + '\\n... [class snippet] ...\\n' + coalesce(cls.code_snippet, '')
              ELSE coalesce(cls.code_snippet, '') END AS code_fragment

    RETURN cls.uri           AS uri,
           cls.name          AS class_name,
           cls.kind          AS kind,
           cls.file_path     AS file_path,
           cls.summary_purpose AS summary,
           cls.metadata_json AS class_meta,
           methods,
           left(code_fragment, 1500) AS code_fragment
    ORDER BY cls.file_path, cls.name
    """


def class_relationships(depth: int = 1) -> str:
    """
    Return every CLASS / INTERFACE in a repository together with its
    structural (INHERITS / IMPLEMENTS) and dependency (USES) relationships
    to other classes.

    Two relationship categories are returned separately so the diagram agent
    can draw arrows differently:
      • hierarchy   – direct INHERITS / IMPLEMENTS edges
      • dependencies – USES edges, both direct class-level and indirect
                       (class → method → class, up to `depth` hops).

    Parameters
    ----------
    depth : int – how many USES hops away from a class member to chase
                  indirect class dependencies (default 1 = direct method
                  calls only).

    Cypher parameters
    -----------------
    $repo_id : str – repository identifier.

    Returns columns
    ---------------
    uri          – stable URI of the class
    class_name   – display name
    kind         – CLASS | INTERFACE
    file_path    – source file
    summary      – LLM purpose summary
    hierarchy    – list of {target, target_fp, target_uri, rel} dicts
                   rel ∈ {INHERITS, IMPLEMENTS}
    dependencies – list of {target, target_fp, target_uri, rel:'USES'} dicts
                   (items already in hierarchy are excluded to avoid duplicates)
    """
    return f"""
    MATCH (cls:KGNode)
    WHERE cls.repo_id = $repo_id
        AND cls.kind IN ['CLASS', 'INTERFACE']

    // ── 1. Structural: inheritance / interface implementation ─────────────
    OPTIONAL MATCH (cls)-[hier_rel:INHERITS|IMPLEMENTS]->(parent:KGNode)
    WHERE parent.kind IN ['CLASS', 'INTERFACE']

    // ── 2. Direct class-level USES (e.g. field type / import detected by linker)
    OPTIONAL MATCH (cls)-[:USES]->(dep_direct:KGNode)
    WHERE dep_direct.kind IN ['CLASS', 'INTERFACE']
      AND dep_direct <> cls

    // ── 3. Indirect: class → (method)+ → class  (composition via method calls)
    OPTIONAL MATCH (cls)-[:CONTAINS]->(method:KGNode)-[:USES*1..{depth}]->(dep_indirect:KGNode)
    WHERE dep_indirect.kind IN ['CLASS', 'INTERFACE']
      AND dep_indirect <> cls

    WITH cls,
         collect(DISTINCT {{
             target:     parent.name,
             target_fp:  parent.file_path,
             target_uri: parent.uri,
             rel:        type(hier_rel)
         }}) AS hierarchy,
         collect(DISTINCT {{
             target:     dep_direct.name,
             target_fp:  dep_direct.file_path,
             target_uri: dep_direct.uri,
             rel:        'USES'
         }}) +
         collect(DISTINCT {{
             target:     dep_indirect.name,
             target_fp:  dep_indirect.file_path,
             target_uri: dep_indirect.uri,
             rel:        'USES'
         }}) AS all_deps

    // Remove from deps anything already expressed as hierarchy
    WITH cls, hierarchy,
         [d IN all_deps
          WHERE d.target IS NOT NULL
            AND NOT d.target IN [h IN hierarchy | h.target]] AS dependencies

    RETURN cls.uri            AS uri,
           cls.name           AS class_name,
           cls.kind           AS kind,
           cls.file_path      AS file_path,
           cls.summary_purpose AS summary,
           hierarchy,
           dependencies
    ORDER BY cls.file_path, cls.name
    """


# ---------------------------------------------------------------------------
# Diagram: Sequence
# ---------------------------------------------------------------------------

def call_chain(direction: str = "outbound", depth: int = 3) -> str:
    """
    Return every direct function-to-function USES edge reachable from a
    starting node within `depth` hops, for use in Mermaid sequence diagrams.

    The query first collects all reachable FUNCTION / ENDPOINT nodes, then
    returns only the *direct* edges among them so the diagram agent gets a
    clean edge-list rather than all path expansions.

    For each edge the parent CLASS or FILE of both caller and callee is
    returned — these become the Mermaid `participant` labels.

    Parameters
    ----------
    direction : "outbound" | "inbound" | "both"
        outbound – functions the start node calls (default, most useful for
                   sequence diagrams).
        inbound  – functions that call the start node.
        both     – the full neighbourhood in either direction.
    depth : int – maximum USES hops from the starting node (default 3).

    Cypher parameters
    -----------------
    $node_uri : str – URI of the entry-point FUNCTION or ENDPOINT.
    $repo_id  : str – repository identifier.
    $limit    : int – maximum number of direct call edges to return.

    Returns columns
    ---------------
    from_func   – caller function name
    from_class  – parent CLASS / FILE of the caller
    from_file   – file_path of the caller
    to_func     – callee function name
    to_class    – parent CLASS / FILE of the callee
    to_file     – file_path of the callee
    to_summary  – LLM purpose of the callee
    ORDER: from_file, from_func, to_func
    """
    _dir_map = {
        "outbound": f"-[:USES*0..{depth}]->",
        "inbound":  f"<-[:USES*0..{depth}]-",
        "both":     f"-[:USES*0..{depth}]-",
    }
    traverse = _dir_map.get(direction, _dir_map["outbound"])

    return f"""
    // ── Step 1: collect all reachable function nodes ─────────────────────
    MATCH (start:KGNode)
    WHERE start.uri = $node_uri
      AND start.kind IN ['FUNCTION', 'ENDPOINT']
            AND start.repo_id = $repo_id

    MATCH (start){traverse}(reachable:KGNode)
    WHERE reachable.kind IN ['FUNCTION', 'ENDPOINT']
            AND reachable.repo_id = $repo_id

    WITH collect(DISTINCT reachable) AS chain_nodes

    // ── Step 2: return only the direct edges within that set ──────────────
    UNWIND chain_nodes AS caller
    MATCH (caller)-[:USES]->(callee:KGNode)
    WHERE callee IN chain_nodes
      AND callee.kind IN ['FUNCTION', 'ENDPOINT']
            AND callee.repo_id = $repo_id

    // Resolve the owning CLASS or FILE for Mermaid participant labels
    OPTIONAL MATCH (caller_parent:KGNode)-[:CONTAINS]->(caller)
    WHERE caller_parent.kind IN ['CLASS', 'FILE']
            AND caller_parent.repo_id = $repo_id

    OPTIONAL MATCH (callee_parent:KGNode)-[:CONTAINS]->(callee)
    WHERE callee_parent.kind IN ['CLASS', 'FILE']
            AND callee_parent.repo_id = $repo_id

    RETURN DISTINCT
           caller.name         AS from_func,
           caller_parent.name  AS from_class,
           caller.file_path    AS from_file,
           callee.name         AS to_func,
           callee_parent.name  AS to_class,
           callee.file_path    AS to_file,
           callee.summary_purpose AS to_summary
    ORDER BY from_file, from_func, to_func
    LIMIT $limit
    """


def resolve_function_uri() -> str:
    """Resolve a function or endpoint name to a URI within one repository.

    Cypher parameters
    -----------------
    $repo_id       : str – repository identifier.
    $function_name : str – function name or scope string.

    Returns columns
    ---------------
    uri       – stable URI for downstream call-chain / function-body queries
    name      – function name
    file_path – source file
    """
    return """
        MATCH (fn:KGNode)
        WHERE fn.repo_id = $repo_id
        AND fn.kind IN ['FUNCTION', 'ENDPOINT']
            AND (
                    toLower(fn.name) = toLower($function_name)
                    OR toLower(fn.file_path) CONTAINS toLower($function_name)
                    OR toLower(coalesce(fn.summary_purpose, '')) CONTAINS toLower($function_name)
            )
        RETURN fn.uri AS uri,
               fn.name AS name,
               fn.file_path AS file_path
        ORDER BY
            CASE WHEN toLower(fn.name) = toLower($function_name) THEN 0 ELSE 1 END,
            fn.name
        LIMIT 1
    """


def function_body_by_name() -> str:
    """Fetch function body by repository + function name/scope hint.

    Cypher parameters
    -----------------
    $repo_id       : str – repository identifier.
    $function_name : str – function name or scope hint.
    """
    return """
        MATCH (fn:KGNode)
        WHERE fn.repo_id = $repo_id
        AND fn.kind IN ['FUNCTION', 'ENDPOINT']
            AND (
                    toLower(fn.name) = toLower($function_name)
                    OR toLower(fn.file_path) CONTAINS toLower($function_name)
                    OR toLower(coalesce(fn.summary_purpose, '')) CONTAINS toLower($function_name)
            )
        OPTIONAL MATCH (parent:KGNode)-[:CONTAINS]->(fn)
        WHERE parent.kind IN ['CLASS', 'FILE']
        RETURN fn.uri           AS uri,
               fn.name          AS name,
               fn.kind          AS kind,
               fn.file_path     AS file_path,
               fn.language      AS language,
               fn.code_snippet  AS code,
               fn.metadata_json AS metadata,
               fn.summary_purpose AS summary,
               parent.name      AS parent_name,
               parent.kind      AS parent_kind
        ORDER BY
            CASE WHEN toLower(fn.name) = toLower($function_name) THEN 0 ELSE 1 END,
            fn.name
        LIMIT 1
    """


# ---------------------------------------------------------------------------
# Shared utilities (used by all diagram types)
# ---------------------------------------------------------------------------

def function_body() -> str:
    """
    Fetch the full source code and metadata for a single FUNCTION or ENDPOINT.

    Used by the sequence-diagram agent to embed actual code context when the
    call chain alone is insufficient for accurate diagram generation.

    Cypher parameters
    -----------------
    $node_uri : str – URI of the function / endpoint.
    $repo_id  : str – repository identifier.

    Returns columns
    ---------------
    uri         – stable URI
    name        – display name
    kind        – FUNCTION | ENDPOINT
    file_path   – source file
    language    – programming language
    code        – full source code snippet
    metadata    – metadata_json string (parameters, start/end lines, http info)
    summary     – LLM purpose summary
    parent_name – name of the containing CLASS or FILE
    parent_kind – CLASS | FILE
    """
    return """
    MATCH (fn:KGNode)
    WHERE fn.uri = $node_uri
      AND fn.kind IN ['FUNCTION', 'ENDPOINT']
            AND fn.repo_id = $repo_id

    // Walk up one CONTAINS step to find the owning class or file
    OPTIONAL MATCH (parent:KGNode)-[:CONTAINS]->(fn)
    WHERE parent.kind IN ['CLASS', 'FILE']

    RETURN fn.uri           AS uri,
           fn.name          AS name,
           fn.kind          AS kind,
           fn.file_path     AS file_path,
           fn.language      AS language,
           fn.code_snippet  AS code,
           fn.metadata_json AS metadata,
           fn.summary_purpose AS summary,
           parent.name      AS parent_name,
           parent.kind      AS parent_kind
    """


def node_code_snippets() -> str:
    """
    Bulk-fetch code snippets for an arbitrary list of node URIs.

    Works for any node kind (CLASS, FUNCTION, FILE, etc.).  Useful when the
    diagram agent has already determined which nodes it needs and just wants
    their source code in one round-trip.

    Cypher parameters
    -----------------
    $node_uris : List[str] – list of URIs to fetch.
    $repo_id   : str – repository identifier.

    Returns columns
    ---------------
    uri          – stable URI
    name         – display name
    kind         – node kind
    file_path    – source file
    language     – programming language
    code_snippet – raw source code
    summary      – LLM purpose summary
    parent_name  – owning CLASS or FILE name (null for top-level nodes)
    parent_kind  – CLASS | FILE | null
    ORDER: kind, file_path, name
    """
    return """
    MATCH (n:KGNode)
        WHERE n.uri IN $node_uris
            AND n.repo_id = $repo_id

    OPTIONAL MATCH (parent:KGNode)-[:CONTAINS]->(n)
    WHERE parent.kind IN ['CLASS', 'FILE']

    RETURN n.uri           AS uri,
           n.name          AS name,
           n.kind          AS kind,
           n.file_path     AS file_path,
           n.language      AS language,
           n.code_snippet  AS code_snippet,
           n.summary_purpose AS summary,
           parent.name     AS parent_name,
           parent.kind     AS parent_kind
    ORDER BY n.kind, n.file_path, n.name
    """


# ---------------------------------------------------------------------------
# Shared KG tool queries (previously inline in graph_tools)
# ---------------------------------------------------------------------------

def cluster_summaries() -> str:
    return """
    MATCH (c:KGNode {kind: 'CLUSTER'})
    WHERE c.repo_id = $repo_id
    RETURN c.name                    AS cluster_name,
           c.summary_purpose         AS purpose,
           c.summary_feature_domain  AS feature_domain
    ORDER BY c.name
    """


def cluster_summaries_fallback() -> str:
    return """
    MATCH (c:KGNode {kind: 'CLUSTER'})
    WHERE c.repo_id = $repo_id
    RETURN c.name                    AS cluster_name,
           c.summary_purpose         AS purpose,
           c.summary_feature_domain  AS feature_domain
    ORDER BY c.name
    """


def repository_overview() -> str:
    return """
    // Count files and collect languages
    CALL () {
        MATCH (f:KGNode {kind: 'FILE'})
        WHERE f.repo_id = $repo_id
        RETURN count(DISTINCT f) AS file_count,
               collect(DISTINCT f.language) AS languages
    }

    // Collect file paths (ordered, capped at 200)
    CALL () {
        MATCH (f:KGNode {kind: 'FILE'})
        WHERE f.repo_id = $repo_id
          AND f.file_path IS NOT NULL
        WITH f.file_path AS file_path
        ORDER BY file_path
        LIMIT 200
        RETURN collect(file_path) AS files
    }

    // Collect external module dependencies
    CALL () {
        MATCH (f:KGNode {kind: 'FILE'})-[:USES|DEPENDS|INHERITS|IMPLEMENTS]->(dep:KGNode {kind: 'MODULE'})
        WHERE f.repo_id = $repo_id
          AND dep.repo_id <> $repo_id
        RETURN collect(DISTINCT dep.name) AS deps
    }

    // Derive repo name from the repo_id (last path segment)
    WITH file_count, languages, files, deps,
         split($repo_id, '/') AS parts
    WITH file_count, languages, files, deps,
         parts[size(parts) - 1] AS repo_name

    RETURN repo_name     AS name,
           $repo_id      AS uri,
           file_count,
           files,
           [l IN languages WHERE l IS NOT NULL] AS languages,
           deps
    """


def repository_dependencies() -> str:
    return """
    MATCH (r:KGNode {kind: 'REPOSITORY', repo_id: $repo_id})-[:DEPENDS]->(dep:KGNode)
    RETURN dep.uri AS uri,
           dep.name AS name,
           dep.kind AS kind,
           dep.file_path AS file_path,
           dep.code_snippet AS code_snippet
    """


def repository_node_counts() -> str:
    """
    Return counts of all KGNode kinds in a repository.
    
    Cypher parameters:
        $repo_id : str – repository identifier.
    
    Returns columns:
        kind – node kind (FILE, CLASS, FUNCTION, MODULE, CLUSTER, etc.)
        count – number of nodes of that kind
        total_count – total nodes across all kinds
    """
    return """
    MATCH (n:KGNode)
    WHERE n.repo_id = $repo_id
      AND n.kind <> 'REPOSITORY'
    WITH n.kind AS kind, count(n) AS count
    WITH collect({kind: kind, count: count}) AS rows,
         reduce(total = 0, r IN collect(count) | total + r) AS total_count
    UNWIND rows AS row
    RETURN row.kind AS kind, row.count AS count, total_count
    """


def core_components() -> str:
    return """
    MATCH (f1:KGNode {kind: 'FILE'})
    WHERE f1.repo_id = $repo_id
    MATCH (f1)-[:USES|DEPENDS|INHERITS|IMPLEMENTS]->(f2:KGNode {kind: 'FILE'})
    WHERE f2.repo_id = $repo_id
    WITH f2, count(f1) AS refs
    ORDER BY refs DESC LIMIT 10
    RETURN f2.file_path AS path, f2.name AS name, refs AS references
    """


def entry_points() -> str:
    return """
    MATCH (f:KGNode {kind: 'FILE'})
    WHERE f.repo_id = $repo_id
    OPTIONAL MATCH (f)-[:CONTAINS]->(fn:KGNode)
    WHERE fn.kind = 'FUNCTION'
      AND toLower(fn.name) IN ['main','run','execute']
    WITH f, fn
    WHERE fn IS NOT NULL
       OR f.name CONTAINS 'main'
       OR f.name CONTAINS 'index'
       OR f.name CONTAINS 'app'
       OR f.name = '__main__.py'
    RETURN collect(DISTINCT f.file_path) AS entry_points
    """


def service_components() -> str:
    """
    Return service-oriented components (CLASS, INTERFACE, SERVICE, CONTROLLER)
    for service-oriented architectures like microservices.

    Cypher parameters:
        $repo_id : str – repository identifier.

    Returns columns:
        uri – stable URI of the component
        name – component name
        kind – node kind (CLASS, INTERFACE, SERVICE, CONTROLLER)
        file_path – source file
        summary_purpose – LLM purpose summary
        code_snippet – source code snippet
    """
    return """
    MATCH (n:KGNode)
    WHERE n.repo_id = $repo_id
      AND n.kind IN ['CLASS', 'INTERFACE']
    RETURN n.uri AS uri,
           n.name AS name,
           n.kind AS kind,
           n.file_path AS file_path,
           n.summary_purpose AS summary_purpose,
           n.code_snippet AS code_snippet
    LIMIT 50
    """


def file_details(include_code: bool = False) -> str:
    code_field = ", f.code_snippet AS code_snippet" if include_code else ""
    return f"""
    MATCH (f:KGNode {{kind: 'FILE'}})
    WHERE f.repo_id = $repo_id
        AND f.file_path = $file_path
    OPTIONAL MATCH (f)-[:CONTAINS]->(child:KGNode)
    OPTIONAL MATCH (f)-[:USES|DEPENDS|INHERITS|IMPLEMENTS]->(dep:KGNode)
    RETURN f.name AS name,
           f.file_path AS path,
           f.language AS language,
           f.summary_purpose AS summary,
           f.summary_feature_domain AS feature_domain
           {code_field},
           collect(DISTINCT {{kind: child.kind, name: child.name,
                               summary: child.summary_purpose}}) AS children,
           collect(DISTINCT dep.name) AS dependencies
    """


def explore_node_neighbourhood(depth: int, node_kind: str = "") -> str:
    depth = max(1, min(depth, 2))
    kind_clause = f"AND n.kind = '{node_kind.upper()}'" if node_kind.strip() else ""
    return f"""
    MATCH (n:KGNode)
    WHERE n.repo_id = $repo_id AND (n.name = $node_name OR n.file_path = $node_name) {kind_clause}
    WITH n LIMIT 1
    MATCH (n)-[rel:CONTAINS|USES|DEPENDS|INHERITS|BELONGS_TO|IMPLEMENTS*1..{depth}]-(neighbour:KGNode)
    UNWIND rel AS r2
    WITH DISTINCT neighbour, r2
    RETURN neighbour.kind          AS kind,
           neighbour.name          AS name,
           neighbour.file_path     AS file_path,
           neighbour.summary_purpose AS summary_purpose,
           type(r2)               AS relationship
    LIMIT $limit
    """


# ---------------------------------------------------------------------------
# Semantic search queries
# ---------------------------------------------------------------------------

def semantic_vector_query(kind_filter: str) -> str:
    """Vector-index semantic search (db.index.vector.queryNodes)."""
    return f"""
    CALL db.index.vector.queryNodes($index_name, $top_k, $query_vec)
    YIELD node AS n, score
    MATCH (n:KGNode)
    WHERE n.repo_id = $repo_id
        {kind_filter}
    RETURN n.kind AS kind, n.name AS name,
        n.file_path AS file_path,
        n.summary_purpose AS summary_purpose,
        n.summary_feature_domain AS feature_domain,
        n.code_snippet AS code_snippet,
        score
    ORDER BY score DESC LIMIT $limit
    """


def semantic_bruteforce_query(kind_filter: str) -> str:
    """Brute-force cosine similarity when no vector index exists."""
    return f"""
    MATCH (n:KGNode)
    WHERE n.repo_id = $repo_id AND n.text_embedding IS NOT NULL {kind_filter}
    WITH n,
        gds.similarity.cosine(n.text_embedding, $query_vec) AS score
    ORDER BY score DESC LIMIT $limit
    RETURN n.kind AS kind, n.name AS name,
        n.file_path AS file_path,
        n.summary_purpose AS summary_purpose,
        n.summary_feature_domain AS feature_domain,
        n.code_snippet AS code_snippet,
        score
    """


# ---------------------------------------------------------------------------
# Delta-update queries  (used by triage_node and type_retrieval_node)
# ---------------------------------------------------------------------------

def nodes_by_uris() -> str:
    """Batch URI → kind / name / file_path lookup.

    Parameters (Cypher):
        $uris:  List of KGNode URIs provided by the upstream KG indexer.
        $repo_id: Repository identifier.

    Used by ``triage_node`` to resolve raw URIs into node metadata so the
    triage logic can determine which diagram types are affected by this commit.
    Results are scoped to ``$repo_id`` to avoid cross-repo leakage.
    """
    return """
    MATCH (n:KGNode)
        WHERE n.uri IN $uris
            AND n.repo_id = $repo_id
    RETURN n.uri          AS uri,
           n.kind         AS kind,
           n.name         AS name,
           n.file_path    AS file_path,
           n.summary_purpose AS purpose
    """


def changed_node_neighborhood(depth: int = 1) -> str:
    """Delta context: changed nodes + their immediate neighbourhood.

    Parameters (Cypher):
        $uris:  List of KGNode URIs that changed in this commit.
        $limit: Maximum rows to return (default 60).
        $repo_id: Repository identifier.

    Returns the changed nodes themselves plus all nodes reachable within
    ``depth`` relationship hops via CONTAINS / USES / DEPENDS / INHERITS /
    IMPLEMENTS.  Includes code snippets (first 800 chars) so the LLM has
    enough raw material to produce an accurate incremental diagram update.

    Used by ``type_retrieval_node`` in ``delta_update`` mode as a cheap
    replacement for the full strategy retrieval calls.
    """
    depth = max(1, min(depth, 2))
    return f"""
    MATCH (n:KGNode)
        WHERE n.uri IN $uris
            AND n.repo_id = $repo_id
    WITH collect(n) AS changed_nodes
    UNWIND changed_nodes AS n
        OPTIONAL MATCH (n)-[rel:CONTAINS|USES|DEPENDS|INHERITS|IMPLEMENTS*1..{depth}]-(nb:KGNode)
        WHERE nb.repo_id = $repo_id
    WITH n, nb, rel
    UNWIND (CASE WHEN nb IS NOT NULL THEN [nb] ELSE [] END + [n]) AS node
    WITH DISTINCT node, n.uri AS source_uri
    RETURN node.uri           AS uri,
           node.kind          AS kind,
           node.name          AS name,
           node.file_path     AS file_path,
           node.summary_purpose  AS purpose,
           left(coalesce(node.code_snippet, ''), 800) AS code_snippet,
           source_uri         AS changed_uri
    LIMIT $limit
    """
# ---------------------------------------------------------------------------
# Comment Agent Queries
# ---------------------------------------------------------------------------

def comment_get_repository() -> str:
    return """
    MATCH (r:KGNode {kind: 'REPOSITORY', uri: $repo_uri})
    RETURN r.uri AS uri,
           r.name AS name,
           r.kind AS kind,
           r.language AS language,
           r.file_path AS file_path,
           r.code_hash AS code_hash,
           r.summary_purpose AS summary_purpose,
           r.summary_feature_domain AS summary_feature_domain,
           r.metadata_json AS metadata_json
    """

def comment_get_node_by_uri() -> str:
    return """
    MATCH (n:KGNode {uri: $uri})
    OPTIONAL MATCH (n)<-[:CONTAINS]-(f:KGNode {kind: 'FILE'})
    OPTIONAL MATCH (n)-[:BELONGS_TO]->(c:KGNode {kind: 'CLUSTER'})
    RETURN n.uri AS uri,
           n.name AS name,
           n.kind AS kind,
           n.language AS language,
           n.code_snippet AS code_snippet,
           n.code_hash AS code_hash,
           n.file_path AS file_path,
           n.summary_purpose AS summary_purpose,
           n.summary_feature_domain AS summary_feature_domain,
           n.summary_complexity_score AS summary_complexity_score,
           n.metadata_json AS metadata_json
    """

def comment_get_nodes_by_uris() -> str:
    return """
    UNWIND $uris AS target_uri
    MATCH (n:KGNode {uri: target_uri})
    OPTIONAL MATCH (n)-[:BELONGS_TO]->(f:KGNode {kind: 'FILE'})
    OPTIONAL MATCH (n)-[:BELONGS_TO]->(c:KGNode {kind: 'CLUSTER'})
    RETURN n.uri AS uri,
           n.name AS name,
           n.kind AS kind,
           n.language AS language,
           n.code_snippet AS code_snippet,
           n.code_hash AS code_hash,
           COALESCE(f.file_path, n.file_path) AS file_path,
           n.summary_purpose AS summary_purpose,
           n.summary_feature_domain AS summary_feature_domain,
           n.summary_complexity_score AS summary_complexity_score,
           n.metadata_json AS metadata_json,
           c.uri AS cluster_id
    """

def comment_get_modified_files() -> str:
    return """
    MATCH (n:KGNode)
    WHERE n.uri STARTS WITH $repo_prefix
      AND n.kind IN ['FUNCTION', 'CLASS', 'INTERFACE', 'MODULE', 'ENDPOINT']
      AND n.metadata_json IS NOT NULL
    OPTIONAL MATCH (n)-[:BELONGS_TO]->(f:KGNode {kind: 'FILE'})
    WITH COALESCE(f.file_path, n.file_path) AS fp
    WHERE fp IS NOT NULL
    RETURN DISTINCT fp AS file_path
    ORDER BY fp
    """

def comment_get_nodes_for_file() -> str:
    return """
    MATCH (n:KGNode)-[:BELONGS_TO]->(f:KGNode {kind: 'FILE', file_path: $file_path})
    WHERE n.uri STARTS WITH $repo_prefix
      AND n.kind IN ['FUNCTION', 'CLASS', 'INTERFACE', 'MODULE', 'ENDPOINT']
    OPTIONAL MATCH (n)-[:BELONGS_TO]->(c:KGNode {kind: 'CLUSTER'})
    RETURN n.uri AS uri,
           n.name AS name,
           n.kind AS kind,
           n.language AS language,
           n.code_snippet AS code_snippet,
           n.code_hash AS code_hash,
           f.file_path AS file_path,
           n.summary_purpose AS summary_purpose,
           n.summary_feature_domain AS summary_feature_domain,
           n.summary_complexity_score AS summary_complexity_score,
           n.metadata_json AS metadata_json,
           c.uri AS cluster_id
    """

def comment_get_file_content() -> str:
    return """
    MATCH (f:KGNode {kind: 'FILE', file_path: $file_path})
    WHERE f.uri STARTS WITH $repo_prefix
    RETURN f.code_snippet AS content
    """

# ---------------------------------------------------------------------------
# QAVerifier Agent Queries
# ---------------------------------------------------------------------------

def relationship_exists_query() -> str:
    """
    Check whether a directed or undirected relationship exists between two URIs.
    Used by UMLRelationalStrategy.
    Returns rows with rel_type and direction ('forward' | 'reverse').
    """
    return """
    OPTIONAL MATCH (src:KGNode {uri: $src_uri})-[r1]->(dst:KGNode {uri: $dst_uri})
    OPTIONAL MATCH (dst:KGNode {uri: $dst_uri})-[r2]->(src:KGNode {uri: $src_uri})
    RETURN
        type(r1) AS forward_rel,
        type(r2) AS reverse_rel,
        (r1 IS NOT NULL) AS has_forward,
        (r2 IS NOT NULL) AS has_reverse
    """

def cross_repo_calls() -> str:
    """
    Return outbound and inbound EXTERNAL_REPO_CALL edges for a repository,
    aggregated at the remote-service level for a compact topology summary.

    Params: repo_id (str)

    Returns rows with:
      direction       — "outbound" | "inbound"
      remote_repo_id  — repo_id of the connected service
      call_type       — edge property: HTTP | gRPC | QUEUE | etc.
      sample_endpoints — up to 3 distinct endpoint/topic values from edge props
      remote_summaries — up to 2 distinct summary_purpose strings from remote nodes
    """
    return """
MATCH (local:KGNode {repo_id: $repo_id})-[r:EXTERNAL_REPO_CALL]->(remote:KGNode)
WHERE local.repo_id <> remote.repo_id
WITH remote.repo_id AS remote_repo_id,
     r.evidence_type AS call_type,          
     [e IN collect(DISTINCT coalesce(
         remote.endpoint_path,              
         remote.url,
         remote.name
     )) WHERE e <> ''][0..3]  AS sample_endpoints,
     collect(DISTINCT remote.summary_purpose)[0..2] AS remote_summaries
RETURN 'outbound' AS direction, remote_repo_id, call_type,
       sample_endpoints, remote_summaries

UNION

MATCH (remote:KGNode)-[r:EXTERNAL_REPO_CALL]->(local:KGNode {repo_id: $repo_id})
WHERE remote.repo_id <> local.repo_id
WITH remote.repo_id AS remote_repo_id,
     r.evidence_type AS call_type,          
     [e IN collect(DISTINCT coalesce(
         local.endpoint_path,               
         local.url,
         local.name
     )) WHERE e <> ''][0..3]  AS sample_endpoints,
     collect(DISTINCT remote.summary_purpose)[0..2] AS remote_summaries
RETURN 'inbound' AS direction, remote_repo_id, call_type,
       sample_endpoints, remote_summaries
"""
