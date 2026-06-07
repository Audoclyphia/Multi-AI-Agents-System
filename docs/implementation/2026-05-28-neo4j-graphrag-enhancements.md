# Neo4j GraphRAG Enhancements Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Offload semantic embeddings generation to Neo4j, optimize queries to use CYPHER 25, and enhance execution resilience/directed routing in the graphRAG multi-agent system.

**Architecture:** Integrate the Neo4j GenAI plugin `ai.text.embed` to generate query embeddings inside the database; apply the `CYPHER 25` prefix and modern `SEARCH` syntax to core retrieval paths; restrict undirected relations to directed ones to eliminate query fan-out.

**Tech Stack:** Neo4j (>=5.20, Cypher 25), LangGraph, LangChain, Pydantic settings.

---

## Proposed Changes

We will introduce enhancements across five targeted components. These changes will offload vector calculation overhead from Python to the Neo4j server, apply GQL-conforming Cypher 25 compiler optimizations, and restrict undirected relationship traversal to mitigate query fan-out and token bloat.

```mermaid
graph TD
    subgraph Python Runtime
        App[GraphRAG Agent / DocSynthesizer] -->|1. Invokes Tool| Tool[semantic_search Tool]
        Tool -->|2. Toggle = False| ST[sentence-transformers Local Embed]
        ST -->|3. Pass Vector Parameter| CypherOld[Old db.index.vector query]
    end

    subgraph Neo4j Database Server
        Tool -->|2. Toggle = True| CypherNew[CYPHER 25 ai.text.embed Query]
        CypherNew -->|4. Call GenAI Provider| Provider[GenAI Embed Provider]
        Provider -->|5. Return Vector| IndexSearch[Standard Vector Index Search]
    end
```

---

### Task 1: Configuration & Settings Extension

**Files:**
- Modify: [app/config/settings.py](file:///d:/FCAI%20materials/Graduation%20Project/Code/Multi-AI-Agents-System/app/config/settings.py)
- Create: [tests/test_neo4j_provider_p2_enhancements.py](file:///d:/FCAI%20materials/Graduation%20Project/Code/Multi-AI-Agents-System/tests/test_neo4j_provider_p2_enhancements.py)

- [ ] **Step 1: Write a failing test for settings loading**
  
  Write a test that verifies the new setting fields `neo4j_genai_provider`, `neo4j_genai_model`, `neo4j_genai_token`, and `use_in_graph_embeddings` are successfully loaded by `KnowledgeGraphSettings`.
  
  Code in `tests/test_neo4j_provider_p2_enhancements.py`:
  ```python
  import os
  from app.config.settings import get_settings

  def test_kg_settings_p2_fields():
      os.environ["KNOWLEDGEGRAPH_NEO4J_GENAI_PROVIDER"] = "openai"
      os.environ["KNOWLEDGEGRAPH_NEO4J_GENAI_MODEL"] = "text-embedding-3-small"
      os.environ["KNOWLEDGEGRAPH_NEO4J_GENAI_TOKEN"] = "sk-test-token"
      os.environ["KNOWLEDGEGRAPH_USE_IN_GRAPH_EMBEDDINGS"] = "true"
      
      # Clear cache to reload settings
      get_settings.cache_clear()
      settings = get_settings()
      
      assert settings.knowledge_graph.neo4j_genai_provider == "openai"
      assert settings.knowledge_graph.neo4j_genai_model == "text-embedding-3-small"
      assert settings.knowledge_graph.neo4j_genai_token == "sk-test-token"
      assert settings.knowledge_graph.use_in_graph_embeddings is True
  ```

- [ ] **Step 2: Run test to verify it fails**
  
  Run: `pytest tests/test_neo4j_provider_p2_enhancements.py::test_kg_settings_p2_fields`
  Expected: FAIL with `AttributeError` (settings attributes do not exist)

- [ ] **Step 3: Implement minimal code to load settings**
  
  Add fields to `KnowledgeGraphSettings` in `app/config/settings.py`:
  ```python
  neo4j_genai_provider: str = Field(
      default="openai",
      validation_alias=AliasChoices("NEO4J_GENAI_PROVIDER", "KNOWLEDGEGRAPH_NEO4J_GENAI_PROVIDER"),
  )
  neo4j_genai_model: str = Field(
      default="text-embedding-3-small",
      validation_alias=AliasChoices("NEO4J_GENAI_MODEL", "KNOWLEDGEGRAPH_NEO4J_GENAI_MODEL"),
  )
  neo4j_genai_token: Optional[str] = Field(
      default=None,
      validation_alias=AliasChoices("NEO4J_GENAI_TOKEN", "KNOWLEDGEGRAPH_NEO4J_GENAI_TOKEN"),
  )
  use_in_graph_embeddings: bool = Field(
      default=False,
      validation_alias=AliasChoices("USE_IN_GRAPH_EMBEDDINGS", "KNOWLEDGEGRAPH_USE_IN_GRAPH_EMBEDDINGS"),
  )
  ```

- [ ] **Step 4: Run test to verify it passes**
  
  Run: `pytest tests/test_neo4j_provider_p2_enhancements.py::test_kg_settings_p2_fields`
  Expected: PASS

- [ ] **Step 5: Commit**
  
  Run:
  ```bash
  git add app/config/settings.py tests/test_neo4j_provider_p2_enhancements.py
  git commit -m "feat: add config settings for neo4j genai plugin"
  ```

---

### Task 2: Injecting CYPHER 25 Prefix across Core Retrieval Paths

**Files:**
- Modify: [app/infrastructure/knowledge_graph/queries.py](file:///d:/FCAI%20materials/Graduation%20Project/Code/Multi-AI-Agents-System/app/infrastructure/knowledge_graph/queries.py)

- [ ] **Step 1: Write a failing test for query parsing**
  
  Write a test verifying that all queries exported by `queries.py` begin with the `CYPHER 25` compiler prefix.
  
  Add to `tests/test_neo4j_provider_p2_enhancements.py`:
  ```python
  from app.infrastructure.knowledge_graph import queries

  def test_cypher_25_prefix_enforced():
      query_funcs = [
          queries.get_cross_repo_outbound_edges,
          queries.get_cross_repo_inbound_edges,
          queries.classes_and_interfaces,
          queries.module_hierarchy,
          queries.entity_resolution_query,
          queries.get_function_implementations,
          queries.entry_points_and_snippets,
          queries.file_summaries,
          queries.api_endpoints_and_routes,
          queries.architecture_components,
          queries.class_members,
          queries.cluster_summaries,
      ]
      
      for func in query_funcs:
          q = func() if func.__code__.co_argcount == 0 else func(1)
          assert q.strip().startswith("CYPHER 25"), f"Query from {func.__name__} is missing CYPHER 25 prefix!"
  ```

- [ ] **Step 2: Run test to verify it fails**
  
  Run: `pytest tests/test_neo4j_provider_p2_enhancements.py::test_cypher_25_prefix_enforced`
  Expected: FAIL on the first query without a `CYPHER 25` prefix.

- [ ] **Step 3: Implement minimal code to add prefix**
  
  Prepend `CYPHER 25` to every query definition in `app/infrastructure/knowledge_graph/queries.py`.
  For example, change:
  ```python
  def get_cross_repo_outbound_edges() -> str:
      return """
      MATCH (a:KGNode)-[r:EXTERNAL_REPO_CALL|USES]->(b:KGNode)
      ...
  ```
  to:
  ```python
  def get_cross_repo_outbound_edges() -> str:
      return """CYPHER 25
      MATCH (a:KGNode)-[r:EXTERNAL_REPO_CALL|USES]->(b:KGNode)
      ...
  ```

- [ ] **Step 4: Run test to verify it passes**
  
  Run: `pytest tests/test_neo4j_provider_p2_enhancements.py::test_cypher_25_prefix_enforced`
  Expected: PASS

- [ ] **Step 5: Commit**
  
  Run:
  ```bash
  git add app/infrastructure/knowledge_graph/queries.py
  git commit -m "perf: enforce CYPHER 25 prefix on all core retrieval queries"
  ```

---

### Task 3: Migrating Semantic Search to in-graph GenAI Embeddings

**Files:**
- Modify: [app/infrastructure/knowledge_graph/queries.py](file:///d:/FCAI%20materials/Graduation%20Project/Code/Multi-AI-Agents-System/app/infrastructure/knowledge_graph/queries.py)
- Modify: [app/infrastructure/knowledge_graph/neo4j.py](file:///d:/FCAI%20materials/Graduation%20Project/Code/Multi-AI-Agents-System/app/infrastructure/knowledge_graph/neo4j.py)
- Modify: [app/agents/DocSynthesizer/graph_tools.py](file:///d:/FCAI%20materials/Graduation%20Project/Code/Multi-AI-Agents-System/app/agents/DocSynthesizer/graph_tools.py)

- [ ] **Step 1: Write a failing test for in-graph embeddings query generation**
  
  Write a test verifying that `semantic_vector_query` supports generating vector embeddings directly via Cypher 25 when requested.
  
  Add to `tests/test_neo4j_provider_p2_enhancements.py`:
  ```python
  def test_semantic_vector_query_uses_in_graph_embed():
      # When we pass in_graph=True, it should call ai.text.embed
      q = queries.semantic_vector_query(kind_filter="", in_graph=True)
      assert "ai.text.embed($search_text" in q
      assert "CYPHER 25" in q
  ```

- [ ] **Step 2: Run test to verify it fails**
  
  Run: `pytest tests/test_neo4j_provider_p2_enhancements.py::test_semantic_vector_query_uses_in_graph_embed`
  Expected: FAIL (argument `in_graph` is not supported)

- [ ] **Step 3: Implement minimal code for in-graph embeddings in query.py**
  
  Update `semantic_vector_query` in `app/infrastructure/knowledge_graph/queries.py`:
  ```python
  def semantic_vector_query(kind_filter: str, in_graph: bool = False) -> str:
      """Vector-index semantic search.
      
      If in_graph is True, leverages the Neo4j GenAI plugin to compute the embedding
      directly inside Cypher using ai.text.embed().
      """
      if in_graph:
          return f"""CYPHER 25
          WITH ai.text.embed($search_text, $genai_provider, {{
              token: $genai_token,
              model: $genai_model
          }}) AS query_vec
          CALL db.index.vector.queryNodes($index_name, $top_k, query_vec)
          YIELD node AS n, score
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
          
      return f"""CYPHER 25
      CALL db.index.vector.queryNodes($index_name, $top_k, $query_vec)
      YIELD node AS n, score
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
  ```

- [ ] **Step 4: Update neo4j.py to load GenAI parameters**
  
  Update `Neo4jKG.__init__` in `app/infrastructure/knowledge_graph/neo4j.py` to parse new configuration fields:
  ```python
  self.genai_provider = os.getenv("NEO4J_GENAI_PROVIDER", "openai")
  self.genai_model = os.getenv("NEO4J_GENAI_MODEL", "text-embedding-3-small")
  self.genai_token = os.getenv("NEO4J_GENAI_TOKEN")
  self.use_in_graph_embeddings = self._parse_bool_env(
      ("USE_IN_GRAPH_EMBEDDINGS", "KNOWLEDGEGRAPH_USE_IN_GRAPH_EMBEDDINGS"),
      default=False
  )
  ```

- [ ] **Step 5: Refactor semantic_search tool to leverage in-graph embeddings**
  
  In `app/agents/DocSynthesizer/graph_tools.py`, update `semantic_search` tool:
  Check if `ctx.kg_client.use_in_graph_embeddings` is `True`.
  If `True`, construct the query using `in_graph=True` and pass `$search_text`, `$genai_provider`, `$genai_model`, and `$genai_token` parameters, bypassing Python sentence-transformers encoding.
  
  ```python
  # In graph_tools.py inside semantic_search tool:
  use_in_graph = getattr(ctx.kg_client, "use_in_graph_embeddings", False)
  if use_in_graph:
      q = kg_queries.semantic_vector_query(kind_filter, in_graph=True)
      params = {
          "index_name": ctx.vector_index_name,
          "top_k": limit * 3,
          "search_text": search_text,
          "genai_provider": getattr(ctx.kg_client, "genai_provider", "openai"),
          "genai_model": getattr(ctx.kg_client, "genai_model", "text-embedding-3-small"),
          "genai_token": getattr(ctx.kg_client, "genai_token", None),
          "repo_id": repo_id,
          "limit": limit,
      }
      rows = await ctx.execute(q, params)
      # Truncate and return results as usual...
  ```

- [ ] **Step 6: Run tests to verify implementation**
  
  Run: `pytest tests/test_neo4j_provider_p2_enhancements.py`
  Expected: PASS

- [ ] **Step 7: Commit**
  
  Run:
  ```bash
  git add app/infrastructure/knowledge_graph/neo4j.py app/agents/DocSynthesizer/graph_tools.py
  git commit -m "feat: implement in-graph semantic embedding retrieval via Neo4j GenAI plugin"
  ```

---

### Task 4: Mitigating Query Fan-out & Token Bloat

**Files:**
- Modify: [app/infrastructure/persistence/knowledge_graph/neo4j_service.py](file:///d:/FCAI%20materials/Graduation%20Project/Code/Multi-AI-Agents-System/app/infrastructure/persistence/knowledge_graph/neo4j_service.py)
- Modify: [app/infrastructure/knowledge_graph/queries.py](file:///d:/FCAI%20materials/Graduation%20Project/Code/Multi-AI-Agents-System/app/infrastructure/knowledge_graph/queries.py)

- [ ] **Step 1: Write a failing test for directed queries**
  
  Write a test verifying that `get_entity_relationships` uses a directed query pattern rather than an undirected `-[r]-` match to prevent circular/combinatorial fan-out.
  
  Add to `tests/test_neo4j_provider_p2_enhancements.py`:
  ```python
  from app.infrastructure.persistence.knowledge_graph.neo4j_service import Neo4jService

  def test_neo4j_service_uses_directed_relationships():
      # Inspect the method's code
      import inspect
      source = inspect.getsource(Neo4jService.get_entity_relationships)
      assert "-[r]-" not in source, "get_entity_relationships is still using undirected relationships!"
  ```

- [ ] **Step 2: Run test to verify it fails**
  
  Run: `pytest tests/test_neo4j_provider_p2_enhancements.py::test_neo4j_service_uses_directed_relationships`
  Expected: FAIL

- [ ] **Step 3: Implement directed relationship traversal**
  
  In `app/infrastructure/persistence/knowledge_graph/neo4j_service.py`, modify line 110 of `get_entity_relationships`:
  Change `-{rel_filter}-` (undirected) to `-{rel_filter}->` (directed) to only follow relationships in the outbound direction, or add direction parameters.
  
  ```python
  # Change:
  # MATCH (entity:{entity_type} {{name: $entity_name}})-{rel_filter}-(related)
  # To:
  MATCH (entity:{entity_type} {{name: $entity_name}})-{rel_filter}->(related)
  ```

- [ ] **Step 4: Optimize dependencies retrieval to return specific attributes**
  
  In `app/infrastructure/persistence/knowledge_graph/neo4j_service.py`, update `get_code_dependencies` to return specific attributes (`source.name`, `source.file_path`, `target.name`, `target.file_path`) instead of returning full node objects or large properties dicts.
  (Currently it does return `source.name` and specific fields, which is good, but make sure it uses the `CYPHER 25` prefix and does not leak large arrays).
  
  Also, update `add_code_entity` to return `elementId(e) AS id` instead of the full node `RETURN e` which wastes token bandwidth:
  ```python
  # In neo4j_service.py line 213:
  # Change:
  # RETURN e
  # To:
  RETURN elementId(e) AS id, e.name AS name
  ```

- [ ] **Step 5: Run tests and verify they pass**
  
  Run: `pytest tests/test_neo4j_provider_p2_enhancements.py`
  Expected: PASS

- [ ] **Step 6: Commit**
  
  Run:
  ```bash
  git add app/infrastructure/persistence/knowledge_graph/neo4j_service.py
  git commit -m "perf: mitigate query fan-out by enforcing directed matches and specific attribute returns"
  ```

---

## Verification Plan

### Automated Tests
- Run all unit and integration tests under `tests/` folder:
  ```bash
  pytest tests/test_neo4j_provider_p0.py tests/test_neo4j_provider_p1.py tests/test_neo4j_provider_p2_enhancements.py
  ```
- Run the full evaluation suite to check if accuracy, truthfulness, and performance are maintained or improved:
  ```bash
  python scripts/run_evaluation_suite.py --mode comprehensive --output-prefix latest-enhancements
  ```

### Manual Verification
- Deploy to a local Neo4j Docker sandbox with GenAI plugin enabled:
  ```bash
  docker run -p 7474:7474 -p 7687:7687 --env NEO4J_PLUGINS='["genai"]' neo4j:5.20
  ```
- Verify the system functions correctly using:
  ```bash
  python -m app.main
  ```
- Inspect Neo4j Query logs to confirm `ai.text.embed` is called during semantic searches and that queries are successfully executed using `CYPHER 25` optimization.
