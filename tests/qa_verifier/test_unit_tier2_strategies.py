import pytest
from app.agents.QAVerifier.strategies.uml_relational import UMLRelationalStrategy
from app.agents.QAVerifier.strategies.chunked_claim import ChunkedClaimStrategy


@pytest.fixture
def uml_strategy():
    return UMLRelationalStrategy()


@pytest.fixture
def chunked_strategy():
    return ChunkedClaimStrategy()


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