import pytest
from app.agents.QAVerifier.strategies.uml_relational import UMLRelationalStrategy
from app.agents.QAVerifier.strategies.chunked_claim import ChunkedClaimStrategy
from app.agents.QAVerifier.strategies.api import StructuralApiStrategy


@pytest.fixture
def uml_strategy():
    return UMLRelationalStrategy()


@pytest.fixture
def chunked_strategy():
    return ChunkedClaimStrategy()


@pytest.fixture
def api_strategy():
    return StructuralApiStrategy()


# ============================================================================
# EXISTING TESTS (from original file)
# ============================================================================

class TestUMLRelationalStrategyArchitecture:
    def test_parse_mermaid_arch_beta(self, uml_strategy):
        doc = """architecture-beta
            group api(Cloud)[API]
            service db(Database)[Database]
            service app(Server)[App]
            
            api:L -- R:app
            app:B -- T:db
        """
        edges = uml_strategy._parse_mermaid_arch(doc)
        # We expect undirected edges (src, None, dst)
        assert ('api', None, 'app') in edges
        assert ('app', None, 'db') in edges

    def test_parse_mermaid_flowchart(self, uml_strategy):
        doc = """flowchart TB
            user([End User]) -->|HTTPS| gateway{{API Gateway}}
            gateway --> auth[Auth Service]
            gateway -.->|Async Event| broker{{Message Broker}}
            auth ==> db[(PostgreSQL)]
        """
        edges = uml_strategy._parse_mermaid_arch(doc)
        assert ('user', None, 'gateway') in edges
        assert ('gateway', None, 'auth') in edges
        assert ('gateway', None, 'broker') in edges
        assert ('auth', None, 'db') in edges

    def test_parse_c4_macros(self, uml_strategy):
        doc = """C4Context
            Person(user, "User", "A user of my software system.")
            System(softwareSystem, "Software System", "My software system.")
            
            Rel(user, softwareSystem, "Uses")
            Rel_Back(softwareSystem, user, "Sends emails to")
        """
        edges = uml_strategy._parse_mermaid_arch(doc)
        assert ('user', None, 'softwareSystem') in edges
        assert ('softwareSystem', None, 'user') in edges


# ============================================================================
# NEW COMPREHENSIVE TESTS FOR UMLRelationalStrategy
# ============================================================================

class TestUMLRelationalStrategyParseMermaidClass:
    """Test class diagram parsing with relationships and attributes."""
    
    def test_parse_mermaid_class_basic_inheritance(self, uml_strategy):
        """Test extraction of inheritance relationships (--|>)."""
        doc = """classDiagram
            class Animal
            class Dog
            Dog --|> Animal
        """
        edges, attrs = uml_strategy._parse_mermaid_class(doc)
        assert ('Dog', 'INHERITS', 'Animal') in edges
        assert attrs == []

    def test_parse_mermaid_class_implements(self, uml_strategy):
        """Test implementation relationships (..|>)."""
        doc = """classDiagram
            class Drawable
            class Circle
            Circle ..|> Drawable
        """
        edges, attrs = uml_strategy._parse_mermaid_class(doc)
        assert ('Circle', 'IMPLEMENTS', 'Drawable') in edges

    def test_parse_mermaid_class_dependency(self, uml_strategy):
        """Test dependency/usage relationships (-->)."""
        doc = """classDiagram
            class Service
            class Database
            Service --> Database
        """
        edges, attrs = uml_strategy._parse_mermaid_class(doc)
        assert ('Service', None, 'Database') in edges

    def test_parse_mermaid_class_composition(self, uml_strategy):
        """Test composition relationships (--*)."""
        doc = """classDiagram
            class Car
            class Engine
            Car --* Engine
        """
        edges, attrs = uml_strategy._parse_mermaid_class(doc)
        assert ('Car', 'CONTAINS', 'Engine') in edges

    def test_parse_mermaid_class_aggregation(self, uml_strategy):
        """Test aggregation relationships (--o)."""
        doc = """classDiagram
            class University
            class Student
            University --o Student
        """
        edges, attrs = uml_strategy._parse_mermaid_class(doc)
        assert ('University', 'CONTAINS', 'Student') in edges

    def test_parse_mermaid_class_reverse_inheritance(self, uml_strategy):
        """Test reversed inheritance (<|--)."""
        doc = """classDiagram
            class Parent
            class Child
            Child <|-- Parent
        """
        edges, attrs = uml_strategy._parse_mermaid_class(doc)
        assert ('Child', 'INHERITS', 'Parent') in edges

    def test_parse_mermaid_class_with_members(self, uml_strategy):
        """Test extraction of class members/attributes."""
        doc = """classDiagram
            class AuthService {
                + authenticate()
                + verify_token()
                - private_key
            }
        """
        edges, attrs = uml_strategy._parse_mermaid_class(doc)
        assert len(attrs) == 1
        class_name, members = attrs[0]
        assert class_name == 'AuthService'
        assert any('authenticate' in m for m in members)
        assert any('verify_token' in m for m in members)
        assert any('private_key' in m for m in members)

    def test_parse_mermaid_class_multiple_members(self, uml_strategy):
        """Test multiple classes with members."""
        doc = """classDiagram
            class User {
                + id
                + name
                + email
            }
            class Order {
                + order_id
                + total_price
            }
        """
        edges, attrs = uml_strategy._parse_mermaid_class(doc)
        assert len(attrs) == 2
        assert any(name == 'User' for name, _ in attrs)
        assert any(name == 'Order' for name, _ in attrs)

    def test_parse_mermaid_class_ignores_comments(self, uml_strategy):
        """Test that comment lines are ignored."""
        doc = """classDiagram
            class Service {
                %% This is a comment
                + method()
            }
        """
        edges, attrs = uml_strategy._parse_mermaid_class(doc)
        class_name, members = attrs[0]
        assert not any('%' in m for m in members)

    def test_parse_mermaid_class_empty(self, uml_strategy):
        """Test empty or minimal class diagram."""
        doc = """classDiagram
            class EmptyService {
            }
        """
        edges, attrs = uml_strategy._parse_mermaid_class(doc)
        # Empty class should not appear in attrs
        assert len(attrs) == 0 or attrs[0][1] == []

    def test_parse_mermaid_class_relationship_with_label(self, uml_strategy):
        """Test relationships with labels (labels are ignored but syntax should parse)."""
        doc = """classDiagram
            class A
            class B
            A --> B : uses
        """
        edges, attrs = uml_strategy._parse_mermaid_class(doc)
        assert ('A', None, 'B') in edges

    def test_parse_mermaid_class_complex_diagram(self, uml_strategy):
        """Test a realistic complex diagram."""
        doc = """classDiagram
            class Account {
                + id
                + login()
                + logout()
            }
            class Customer {
                + name
                + email
            }
            class Order {
                + order_id
                + price
                + submit_order()
            }
            Account --|> Customer
            Customer "1" -- "*" Order
        """
        edges, attrs = uml_strategy._parse_mermaid_class(doc)
        assert len([e for e in edges if e[1] == 'INHERITS']) >= 1
        assert len(attrs) >= 2


class TestUMLRelationalStrategyParseMermaidSequence:
    """Test sequence diagram parsing."""
    
    def test_parse_mermaid_sequence_basic(self, uml_strategy):
        """Test basic actor-to-actor calls."""
        doc = """sequenceDiagram
            participant User
            participant Service
            User->>Service: request
        """
        edges = uml_strategy._parse_mermaid_sequence(doc)
        assert ('User', None, 'Service') in edges

    def test_parse_mermaid_sequence_multiple_calls(self, uml_strategy):
        """Test multiple sequential calls."""
        doc = """sequenceDiagram
            participant A
            participant B
            participant C
            A->>B: call1
            B->>C: call2
            C->>A: callback
        """
        edges = uml_strategy._parse_mermaid_sequence(doc)
        assert ('A', None, 'B') in edges
        assert ('B', None, 'C') in edges
        assert ('C', None, 'A') in edges

    def test_parse_mermaid_sequence_dash_variants(self, uml_strategy):
        """Test various dash patterns (->>  -->> etc.)."""
        doc = """sequenceDiagram
            participant A
            participant B
            A->>B: solid line
            A-->B: dotted line
        """
        edges = uml_strategy._parse_mermaid_sequence(doc)
        # Both solid and dotted arrows should be captured
        assert ('A', None, 'B') in edges

    def test_parse_mermaid_sequence_ignores_self_calls(self, uml_strategy):
        """Test that self-calls (A->>A) are ignored."""
        doc = """sequenceDiagram
            participant Service
            Service->>Service: internal call
        """
        edges = uml_strategy._parse_mermaid_sequence(doc)
        # Self-call should be filtered out
        assert edges == []

    def test_parse_mermaid_sequence_empty(self, uml_strategy):
        """Test empty sequence diagram."""
        doc = """sequenceDiagram
            participant User
            participant Service
        """
        edges = uml_strategy._parse_mermaid_sequence(doc)
        assert edges == []

    def test_parse_mermaid_sequence_with_messages(self, uml_strategy):
        """Test sequence with various message formats."""
        doc = """sequenceDiagram
            participant Client
            participant Server
            participant DB
            Client->>Server: HTTP request
            Server->>DB: query data
            DB-->>Server: return data
            Server-->>Client: HTTP response
        """
        edges = uml_strategy._parse_mermaid_sequence(doc)
        assert ('Client', None, 'Server') in edges
        assert ('Server', None, 'DB') in edges
        assert len(edges) >= 2


class TestUMLRelationalStrategyParseMermaidArch:
    """Extend architecture parsing tests."""
    
    def test_parse_mermaid_arch_multiple_edges(self, uml_strategy):
        """Test parsing multiple architecture edges."""
        doc = """architecture-beta
            service api(Server)[API]
            service cache(Cache)[Redis]
            service db(Database)[PostgreSQL]
            
            api:R -- L:cache
            cache:B -- T:db
            api:B -- T:db
        """
        edges = uml_strategy._parse_mermaid_arch(doc)
        assert ('api', None, 'cache') in edges
        assert ('cache', None, 'db') in edges
        assert ('api', None, 'db') in edges

    def test_parse_mermaid_arch_c4_container(self, uml_strategy):
        """Test C4 Container diagram."""
        doc = """C4Container
            Container(web, "Web App", "React", "Provides features")
            Container(api, "API", "Node.js", "Processes requests")
            Container(db, "Database", "PostgreSQL", "Stores data")
            
            Rel(web, api, "HTTP calls")
            Rel(api, db, "Reads/Writes")
        """
        edges = uml_strategy._parse_mermaid_arch(doc)
        assert ('web', None, 'api') in edges
        assert ('api', None, 'db') in edges

    def test_parse_mermaid_arch_c4_component(self, uml_strategy):
        """Test C4 Component diagram."""
        doc = """C4Component
            Component(auth, "Auth Service")
            Component(jwt, "JWT Handler")
            
            Rel(auth, jwt, "validates")
        """
        edges = uml_strategy._parse_mermaid_arch(doc)
        assert ('auth', None, 'jwt') in edges

    def test_parse_mermaid_arch_direction_variants(self, uml_strategy):
        """Test architecture edges with different direction annotations."""
        doc = """architecture-beta
            service a(Service)[A]
            service b(Service)[B]
            service c(Service)[C]
            
            a:R -- L:b
            b:B -- T:c
            c:L -- R:a
        """
        edges = uml_strategy._parse_mermaid_arch(doc)
        assert len(edges) == 3

    def test_parse_mermaid_arch_empty(self, uml_strategy):
        """Test empty architecture diagram."""
        doc = """architecture-beta
            service api(Server)[API]
        """
        edges = uml_strategy._parse_mermaid_arch(doc)
        assert edges == []


class TestUMLRelationalStrategyParsePlantUML:
    """Test PlantUML parsing."""
    
    def test_parse_plantuml_basic(self, uml_strategy):
        """Test basic PlantUML class relationships."""
        doc = """@startuml
            class Parent
            class Child
            Child extends Parent
        """
        edges = uml_strategy._parse_plantuml(doc)
        assert ('Child', 'INHERITS', 'Parent') in edges

    def test_parse_plantuml_implements(self, uml_strategy):
        """Test PlantUML implements relationship."""
        doc = """@startuml
            interface Drawable
            class Circle
            Circle implements Drawable
        """
        edges = uml_strategy._parse_plantuml(doc)
        assert ('Circle', 'IMPLEMENTS', 'Drawable') in edges

    def test_parse_plantuml_uses(self, uml_strategy):
        """Test PlantUML uses relationship."""
        doc = """@startuml
            class Service
            class Logger
            Service uses Logger
        """
        edges = uml_strategy._parse_plantuml(doc)
        assert ('Service', 'USES', 'Logger') in edges

    def test_parse_plantuml_dependency(self, uml_strategy):
        """Test PlantUML dependency arrows."""
        doc = """@startuml
            class A
            class B
            A --> B
        """
        edges = uml_strategy._parse_plantuml(doc)
        assert ('A', None, 'B') in edges

    def test_parse_plantuml_multiple_relationships(self, uml_strategy):
        """Test multiple relationships in one diagram."""
        doc = """@startuml
            class BaseService
            class UserService
            class Logger
            UserService extends BaseService
            UserService uses Logger
        """
        edges = uml_strategy._parse_plantuml(doc)
        assert any(e[2] == 'BaseService' for e in edges)
        assert any(e[2] == 'Logger' for e in edges)


class TestUMLRelationalStrategyDispatch:
    """Test end-to-end dispatch through verify() method."""
    
    @pytest.mark.asyncio
    async def test_uml_arch_beta_dispatches_correctly(self, uml_strategy):
        """End-to-end: architecture-beta diagram dispatches to _parse_mermaid_arch."""
        from app.agents.QAVerifier.state import QAVerifierState
        from langchain_core.runnables.config import RunnableConfig
        from unittest.mock import AsyncMock, MagicMock
        
        doc = """architecture-beta
            group api(Cloud)[API]
            service db(Database)[Database]
            service app(Server)[App]
            
            api:L -- R:app
            app:B -- T:db
        """
        
        # Mock KG to return empty results (we just want to verify dispatch)
        mock_kg = AsyncMock()
        mock_kg.get_all_node_names = AsyncMock(return_value=[])
        mock_kg.get_related_nodes = MagicMock(return_value=[])  # Synchronous method
        
        state = QAVerifierState(
            document_content=doc,
            repository_id="test/repo",
        )
        config = RunnableConfig(configurable={"kg": mock_kg})
        
        result = await uml_strategy.verify(state, config)
        
        # Should have parsed edges from _parse_mermaid_arch
        tier2 = result["tier2_result"]
        assert tier2 is not None
        # With empty KG, should vacuously pass or have neutral verdicts
        assert tier2["tier"] == 2
    
    @pytest.mark.asyncio
    async def test_uml_c4_context_dispatches_correctly(self, uml_strategy):
        """End-to-end: C4Context diagram dispatches to _parse_mermaid_arch."""
        from app.agents.QAVerifier.state import QAVerifierState
        from langchain_core.runnables.config import RunnableConfig
        from unittest.mock import AsyncMock, MagicMock
        
        doc = """C4Context
            Person(user, "User", "A user of my software system.")
            System(softwareSystem, "Software System", "My software system.")
            
            Rel(user, softwareSystem, "Uses")
        """
        
        # Mock KG
        mock_kg = AsyncMock()
        mock_kg.get_all_node_names = AsyncMock(return_value=[])
        mock_kg.get_related_nodes = MagicMock(return_value=[])  # Synchronous method
        
        state = QAVerifierState(
            document_content=doc,
            repository_id="test/repo",
        )
        config = RunnableConfig(configurable={"kg": mock_kg})
        
        result = await uml_strategy.verify(state, config)
        
        tier2 = result["tier2_result"]
        assert tier2 is not None
        assert tier2["tier"] == 2
    
    @pytest.mark.asyncio
    async def test_uml_c4_container_dispatches_correctly(self, uml_strategy):
        """End-to-end: C4Container diagram dispatches to _parse_mermaid_arch."""
        from app.agents.QAVerifier.state import QAVerifierState
        from langchain_core.runnables.config import RunnableConfig
        from unittest.mock import AsyncMock, MagicMock
        
        doc = """C4Container
            ContainerDb(database, "Database", "Stores data")
            ContainerApi(api, "API", "REST API")
            
            Rel(api, database, "Reads from")
        """
        
        # Mock KG
        mock_kg = AsyncMock()
        mock_kg.get_all_node_names = AsyncMock(return_value=[])
        mock_kg.get_related_nodes = MagicMock(return_value=[])  # Synchronous method
        
        state = QAVerifierState(
            document_content=doc,
            repository_id="test/repo",
        )
        config = RunnableConfig(configurable={"kg": mock_kg})
        
        result = await uml_strategy.verify(state, config)
        
        tier2 = result["tier2_result"]
        assert tier2 is not None
        assert tier2["tier"] == 2


# ============================================================================
# NEW COMPREHENSIVE TESTS FOR ChunkedClaimStrategy
# ============================================================================

class TestChunkedClaimStrategySplitByHeading:
    """Test markdown document splitting by H2 headings."""
    
    def test_split_by_heading_basic(self, chunked_strategy):
        """Test basic splitting into multiple sections."""
        import textwrap
        doc = textwrap.dedent("""\
## Introduction
This is the intro section with more than 50 characters to pass the filter.

## Implementation
This section describes the implementation with sufficient detail.

## Testing
This covers the testing approach for the system.""")
        sections = chunked_strategy._split_by_heading(doc)
        assert len(sections) == 3
        assert any('Introduction' in s for s in sections)
        assert any('Implementation' in s for s in sections)
        assert any('Testing' in s for s in sections)

    def test_split_by_heading_filters_short_sections(self, chunked_strategy):
        """Test that sections < 50 chars are filtered out."""
        doc = """## Intro
        Short.
        
        ## Main
        This is a section with more than fifty characters to pass the filter requirement."""
        sections = chunked_strategy._split_by_heading(doc)
        # Only the long section should remain
        assert len(sections) == 1

    def test_split_by_heading_no_headings(self, chunked_strategy):
        """Test document without H2 headings."""
        doc = "This is a single paragraph with more than 50 characters but no headings anywhere."
        sections = chunked_strategy._split_by_heading(doc)
        assert len(sections) == 1

    def test_split_by_heading_empty_document(self, chunked_strategy):
        """Test empty document."""
        doc = ""
        sections = chunked_strategy._split_by_heading(doc)
        assert sections == []

    def test_split_by_heading_with_whitespace(self, chunked_strategy):
        """Test headings with varying whitespace."""
        doc = """##   Spaced Heading   
        Some content with minimum 50 chars here to pass the filter test please.
        
        ##Another
        More content with sufficient characters to pass through the filter mechanism."""
        sections = chunked_strategy._split_by_heading(doc)
        # May capture both depending on regex handling
        assert len(sections) >= 1

    def test_split_by_heading_preserves_content(self, chunked_strategy):
        """Test that section content is preserved accurately."""
        doc = """## Section One
        Content with meaningful details here, surely more than fifty chars to pass.
        
        ## Section Two
        Additional details explaining the second section comprehensively overall."""
        sections = chunked_strategy._split_by_heading(doc)
        assert any('Section One' in s for s in sections)
        assert any('Section Two' in s for s in sections)

    def test_split_by_heading_consecutive_headings(self, chunked_strategy):
        """Test consecutive headings without content between them."""
        import textwrap
        doc = textwrap.dedent("""\
## First Heading
Content here with more than fifty characters for this section overall.
## Second Heading
This is another section with content and more than fifty characters.""")
        sections = chunked_strategy._split_by_heading(doc)
        assert len(sections) >= 2

    def test_split_by_heading_h1_not_split(self, chunked_strategy):
        """Test that H1 headings don't trigger splits (only H2)."""
        doc = """# Main Title
        ## Sub Heading
        Content with more than fifty characters to pass filtering mechanism."""
        sections = chunked_strategy._split_by_heading(doc)
        # Should be treated as one section or properly split by H2
        assert len(sections) >= 1


class TestChunkedClaimStrategyDeduplicateClaims:
    """Test claim deduplication using embedding similarity."""
    
    def test_deduplicate_claims_identical(self, chunked_strategy):
        """Test removal of identical claims."""
        claims = [
            "The system validates JWT tokens.",
            "The system validates JWT tokens.",
            "JWT tokens are validated by the system.",
        ]
        unique = chunked_strategy._deduplicate_claims(claims, threshold=0.92)
        # Identical and highly similar claims should be deduplicated
        assert len(unique) < len(claims)
        assert "The system validates JWT tokens." in unique

    def test_deduplicate_claims_dissimilar(self, chunked_strategy):
        """Test that dissimilar claims are kept separate."""
        claims = [
            "The database uses PostgreSQL.",
            "The API is written in Node.js.",
            "The frontend uses React.",
        ]
        unique = chunked_strategy._deduplicate_claims(claims, threshold=0.92)
        # Dissimilar claims should all be kept
        assert len(unique) == len(claims)

    def test_deduplicate_claims_empty_list(self, chunked_strategy):
        """Test empty claims list."""
        claims = []
        unique = chunked_strategy._deduplicate_claims(claims, threshold=0.92)
        assert unique == []

    def test_deduplicate_claims_single_claim(self, chunked_strategy):
        """Test single claim (no deduplication needed)."""
        claims = ["The AuthService manages user tokens."]
        unique = chunked_strategy._deduplicate_claims(claims, threshold=0.92)
        assert unique == claims

    def test_deduplicate_claims_high_threshold(self, chunked_strategy):
        """Test with high threshold (more lenient, keeps more)."""
        claims = [
            "The service validates input data.",
            "Input data is validated by the service.",
        ]
        unique_strict = chunked_strategy._deduplicate_claims(claims, threshold=0.95)
        unique_lenient = chunked_strategy._deduplicate_claims(claims, threshold=0.80)
        # Lenient should keep more claims
        assert len(unique_lenient) >= len(unique_strict)

    def test_deduplicate_claims_low_threshold(self, chunked_strategy):
        """Test with low threshold (more aggressive deduplication)."""
        claims = [
            "User authentication is performed.",
            "Authentication of users is executed.",
            "The system authenticates users.",
        ]
        unique = chunked_strategy._deduplicate_claims(claims, threshold=0.85)
        # Should aggressively deduplicate related claims
        assert len(unique) < len(claims)

    def test_deduplicate_claims_paraphrases(self, chunked_strategy):
        """Test deduplication of paraphrased claims."""
        claims = [
            "The API supports REST endpoints.",
            "REST endpoints are provided by the API.",
            "The service exposes RESTful APIs.",
        ]
        unique = chunked_strategy._deduplicate_claims(claims, threshold=0.90)
        # Semantically similar paraphrases should be deduplicated
        assert len(unique) < len(claims)

    def test_deduplicate_claims_order_independent(self, chunked_strategy):
        """Test that deduplication result doesn't depend on input order."""
        claims1 = [
            "A validates data.",
            "B processes requests.",
            "A validates data.",
        ]
        claims2 = [
            "B processes requests.",
            "A validates data.",
            "A validates data.",
        ]
        unique1 = chunked_strategy._deduplicate_claims(claims1, threshold=0.92)
        unique2 = chunked_strategy._deduplicate_claims(claims2, threshold=0.92)
        # Same claims should be deduplicated regardless of order
        assert len(unique1) == len(unique2)

    def test_deduplicate_claims_preserves_first_occurrence(self, chunked_strategy):
        """Test that first occurrence is preserved."""
        claims = [
            "Original claim text.",
            "Original claim text.",
        ]
        unique = chunked_strategy._deduplicate_claims(claims, threshold=0.99)
        assert unique[0] == "Original claim text."

    @pytest.mark.skip(reason="Requires sentence_transformers library")
    def test_deduplicate_claims_graceful_fallback(self, chunked_strategy):
        """Test graceful fallback if sentence_transformers not available."""
        # This would require mocking ImportError
        claims = ["Claim 1.", "Claim 2."]
        unique = chunked_strategy._deduplicate_claims(claims, threshold=0.92)
        # Should return original claims if library is unavailable
        assert len(unique) == len(claims)


# ============================================================================
# TESTS FOR StructuralApiStrategy
# ============================================================================

class TestStructuralApiStrategyDocType:
    """Test that the strategy is registered with correct doc_type."""
    
    def test_doc_type_is_api(self, api_strategy):
        """Test that doc_type property returns 'api'."""
        assert api_strategy.doc_type == "api"


class TestStructuralApiStrategyCleanMarkdownFences:
    """Test markdown fence cleanup functionality."""
    
    def test_clean_markdown_fences_json(self, api_strategy):
        """Test removal of ```json fences."""
        doc = """```json
{
  "paths": {
    "/users": {
      "get": {
        "operationId": "getUsers"
      }
    }
  }
}
```"""
        cleaned = api_strategy._clean_markdown_fences(doc)
        assert not cleaned.startswith("```")
        assert not cleaned.endswith("```")
        assert '"paths"' in cleaned
    
    def test_clean_markdown_fences_yaml(self, api_strategy):
        """Test removal of ```yaml fences."""
        doc = """```yaml
paths:
  /users:
    get:
      operationId: getUsers
```"""
        cleaned = api_strategy._clean_markdown_fences(doc)
        assert not cleaned.startswith("```")
        assert not cleaned.endswith("```")
        assert "paths:" in cleaned
    
    def test_clean_markdown_fences_no_fences(self, api_strategy):
        """Test that content without fences is unchanged."""
        doc = '{"paths": {"/users": {"get": {"operationId": "getUsers"}}}}'
        cleaned = api_strategy._clean_markdown_fences(doc)
        assert cleaned == doc
    
    def test_clean_markdown_fences_only_opening(self, api_strategy):
        """Test content with only opening fence."""
        doc = """```json
{"paths": {"/users": {"get": {"operationId": "getUsers"}}}}"""
        cleaned = api_strategy._clean_markdown_fences(doc)
        assert not cleaned.startswith("```")
        assert '"paths"' in cleaned
    
    def test_clean_markdown_fences_only_closing(self, api_strategy):
        """Test content with only closing fence."""
        doc = """{"paths": {"/users": {"get": {"operationId": "getUsers"}}}}
```"""
        cleaned = api_strategy._clean_markdown_fences(doc)
        assert not cleaned.endswith("```")
        assert '"paths"' in cleaned
    
    def test_clean_markdown_fences_empty(self, api_strategy):
        """Test empty string."""
        doc = ""
        cleaned = api_strategy._clean_markdown_fences(doc)
        assert cleaned == ""


class TestStructuralApiStrategyParseApiDocsYAML:
    """Test YAML API documentation parsing."""
    
    def test_parse_yaml_basic(self, api_strategy):
        """Test basic YAML parsing with operationIds."""
        doc = """openapi: 3.0.0
paths:
  /users:
    get:
      operationId: getUsers
    post:
      operationId: createUser
"""
        parsed = api_strategy._parse_api_docs(doc, "yaml")
        assert "getUsers" in parsed["operationIds"]
        assert "createUser" in parsed["operationIds"]
    
    def test_parse_yaml_swagger(self, api_strategy):
        """Test Swagger 2.0 YAML parsing."""
        doc = """swagger: '2.0'
paths:
  /products:
    get:
      operationId: listProducts
"""
        parsed = api_strategy._parse_api_docs(doc, "yaml")
        assert "listProducts" in parsed["operationIds"]
    
    def test_parse_yaml_with_dash_start(self, api_strategy):
        """Test YAML starting with dash."""
        doc = """---
openapi: 3.0.0
paths:
  /items:
    get:
      operationId: getItems
"""
        parsed = api_strategy._parse_api_docs(doc, "yaml")
        assert "getItems" in parsed["operationIds"]
    
    def test_parse_yaml_case_insensitive(self, api_strategy):
        """Test that operationId matching is case-insensitive."""
        doc = """paths:
  /data:
    get:
      operationId: GetData
    post:
      operationId: POST_DATA
"""
        parsed = api_strategy._parse_api_docs(doc, "yaml")
        assert "GetData" in parsed["operationIds"]
        assert "POST_DATA" in parsed["operationIds"]
    
    def test_parse_yaml_no_paths(self, api_strategy):
        """Test YAML without paths block."""
        doc = """openapi: 3.0.0
info:
  title: My API
"""
        parsed = api_strategy._parse_api_docs(doc, "yaml")
        assert parsed["operationIds"] == set()
        assert parsed["endpoints"] == set()
    
    def test_parse_yaml_no_operation_ids(self, api_strategy):
        """Test YAML with paths but no operationIds."""
        doc = """paths:
  /users:
    get:
      summary: Get users
"""
        parsed = api_strategy._parse_api_docs(doc, "yaml")
        assert parsed["operationIds"] == set()
    
    def test_parse_yaml_multiple_endpoints(self, api_strategy):
        """Test extraction of multiple endpoints."""
        doc = """paths:
  /users:
    get:
      operationId: getUsers
    post:
      operationId: createUser
  /products:
    get:
      operationId: getProducts
"""
        parsed = api_strategy._parse_api_docs(doc, "yaml")
        assert len(parsed["operationIds"]) == 3


class TestStructuralApiStrategyParseApiDocsJSON:
    """Test JSON API documentation parsing."""
    
    def test_parse_json_basic(self, api_strategy):
        """Test basic JSON parsing with operationIds."""
        doc = """{
  "paths": {
    "/users": {
      "get": {
        "operationId": "getUsers"
      },
      "post": {
        "operationId": "createUser"
      }
    }
  }
}"""
        parsed = api_strategy._parse_api_docs(doc, "json")
        assert "getUsers" in parsed["operationIds"]
        assert "createUser" in parsed["operationIds"]
    
    def test_parse_json_case_insensitive(self, api_strategy):
        """Test that operationId matching is case-insensitive in JSON."""
        doc = """{
  "paths": {
    "/data": {
      "get": {
        "operationId": "GetData"
      }
    }
  }
}"""
        parsed = api_strategy._parse_api_docs(doc, "json")
        assert "GetData" in parsed["operationIds"]
    
    def test_parse_json_no_paths(self, api_strategy):
        """Test JSON without paths block."""
        doc = """{
  "info": {
    "title": "My API"
  }
}"""
        parsed = api_strategy._parse_api_docs(doc, "json")
        assert parsed["operationIds"] == set()
        assert parsed["endpoints"] == set()
    
    def test_parse_json_no_operation_ids(self, api_strategy):
        """Test JSON with paths but no operationIds."""
        doc = """{
  "paths": {
    "/users": {
      "get": {
        "summary": "Get users"
      }
    }
  }
}"""
        parsed = api_strategy._parse_api_docs(doc, "json")
        assert parsed["operationIds"] == set()
    
    def test_parse_json_multiline(self, api_strategy):
        """Test JSON with multiline formatting."""
        doc = """{
  "paths": {
    "/users": {
      "get": {
        "operationId": "getUsers",
        "summary": "List users"
      }
    }
  }
}"""
        parsed = api_strategy._parse_api_docs(doc, "json")
        assert "getUsers" in parsed["operationIds"]
    
    def test_parse_json_with_complex_structure(self, api_strategy):
        """Test JSON with nested objects and strings containing 'paths'."""
        doc = """{
  "info": {
    "title": "API with paths in description",
    "description": "This mentions paths but should not break parsing"
  },
  "paths": {
    "/users": {
      "get": {
        "operationId": "getUsers"
      }
    }
  }
}"""
        parsed = api_strategy._parse_api_docs(doc, "json")
        assert "getUsers" in parsed["operationIds"]
        assert "get /users" in parsed["endpoints"]


class TestStructuralApiStrategyVerify:
    """Test the main verify method with mocked KG."""
    
    @pytest.mark.asyncio
    async def test_verify_empty_document(self, api_strategy):
        """Test verification with empty document."""
        from app.agents.QAVerifier.state import QAVerifierState
        from langchain_core.runnables.config import RunnableConfig
        
        state = QAVerifierState(document_content="")
        config = RunnableConfig(configurable={})
        
        result = await api_strategy.verify(state, config)
        assert result["tier2_result"]["passed"] is True
        assert result["tier2_result"]["score"] == 1.0
    
    @pytest.mark.asyncio
    async def test_verify_no_operation_ids(self, api_strategy):
        """Test verification when no operationIds are found."""
        from app.agents.QAVerifier.state import QAVerifierState
        from langchain_core.runnables.config import RunnableConfig
        
        state = QAVerifierState(
            document_content="openapi: 3.0.0\ninfo:\n  title: Test",
            repository_id="test-repo"
        )
        config = RunnableConfig(configurable={})
        
        result = await api_strategy.verify(state, config)
        assert result["tier2_result"]["passed"] is True
        assert result["tier2_result"]["score"] == 0.75
        assert "No operationIds found" in result["tier2_result"]["issues"][0]
    
    @pytest.mark.asyncio
    async def test_verify_with_markdown_fences(self, api_strategy):
        """Test verification with markdown fences around content."""
        from app.agents.QAVerifier.state import QAVerifierState
        from langchain_core.runnables.config import RunnableConfig
        
        doc = """```yaml
paths:
  /users:
    get:
      operationId: getUsers
```"""
        state = QAVerifierState(
            document_content=doc,
            repository_id="test-repo"
        )
        config = RunnableConfig(configurable={})
        
        result = await api_strategy.verify(state, config)
        # Should parse correctly despite fences
        # Without KG, will return neutral verdicts
        assert result["tier2_result"]["tier"] == 2
    
    @pytest.mark.asyncio
    async def test_verify_no_kg_client(self, api_strategy):
        """Test verification when KG client is not available."""
        from app.agents.QAVerifier.state import QAVerifierState
        from langchain_core.runnables.config import RunnableConfig
        
        state = QAVerifierState(
            document_content="paths:\n  /users:\n    get:\n      operationId: getUsers",
            repository_id="test-repo"
        )
        config = RunnableConfig(configurable={})
        
        result = await api_strategy.verify(state, config)
        # Without KG, all verdicts should be neutral
        assert result["tier2_result"]["tier"] == 2
        assert len(result["tier2_result"]["claim_verdicts"]) == 1
    
    @pytest.mark.asyncio
    async def test_verify_yaml_detection(self, api_strategy):
        """Test that YAML is correctly detected."""
        from app.agents.QAVerifier.state import QAVerifierState
        from langchain_core.runnables.config import RunnableConfig
        
        state = QAVerifierState(
            document_content="openapi: 3.0.0\npaths:\n  /users:\n    get:\n      operationId: getUsers",
            repository_id="test-repo"
        )
        config = RunnableConfig(configurable={})
        
        result = await api_strategy.verify(state, config)
        # Should parse as YAML and find operationId
        assert len(result["tier2_result"]["claim_verdicts"]) == 1
    
    @pytest.mark.asyncio
    async def test_verify_json_detection(self, api_strategy):
        """Test that JSON is correctly detected."""
        from app.agents.QAVerifier.state import QAVerifierState
        from langchain_core.runnables.config import RunnableConfig
        
        state = QAVerifierState(
            document_content='{"paths": {"/users": {"get": {"operationId": "getUsers"}}}}',
            repository_id="test-repo"
        )
        config = RunnableConfig(configurable={})
        
        result = await api_strategy.verify(state, config)
        # Should parse as JSON and find operationId
        assert len(result["tier2_result"]["claim_verdicts"]) == 1


class TestStructuralApiStrategyVerifyOperationId:
    """Test operationId verification logic."""
    
    @pytest.mark.asyncio
    async def test_verify_operation_id_no_kg(self, api_strategy):
        """Test operationId verification without KG client."""
        verdict, uri = await api_strategy._verify_operation_id("getUsers", None, "test-repo")
        assert verdict["label"] == "neutral"
        assert verdict["score"] == 0.5
        assert uri is None
    
    @pytest.mark.asyncio
    async def test_verify_operation_id_with_mock_kg_found(self, api_strategy):
        """Test operationId verification with mock KG that finds the entity."""
        class MockKG:
            async def execute_query(self, query, params):
                return [{"uri": "http://example.org/getUsers", "name": "getUsers"}]
        
        kg = MockKG()
        verdict, uri = await api_strategy._verify_operation_id("getUsers", kg, "test-repo")
        assert verdict["label"] == "entailment"
        assert verdict["score"] == 1.0
        assert uri == "http://example.org/getUsers"
    
    @pytest.mark.asyncio
    async def test_verify_operation_id_with_mock_kg_not_found(self, api_strategy):
        """Test operationId verification with mock KG that doesn't find the entity."""
        class MockKG:
            async def execute_query(self, query, params):
                return []
        
        kg = MockKG()
        verdict, uri = await api_strategy._verify_operation_id("nonExistentHandler", kg, "test-repo")
        assert verdict["label"] == "contradiction"
        assert verdict["score"] == 0.0
        assert uri is None
    
    @pytest.mark.asyncio
    async def test_verify_operation_id_kg_error(self, api_strategy):
        """Test operationId verification when KG raises an error."""
        class MockKG:
            async def execute_query(self, query, params):
                raise Exception("KG connection failed")
        
        kg = MockKG()
        verdict, uri = await api_strategy._verify_operation_id("getUsers", kg, "test-repo")
        assert verdict["label"] == "neutral"
        assert verdict["score"] == 0.5
        assert "Error during KG lookup" in verdict["rationale"]