from enum import Enum, auto


class DocumentationType(Enum):
    README = auto()
    API_REFERENCE = auto()
    ARCHITECTURE = auto()
    GETTING_STARTED = auto()
    CONTRIBUTING_GUIDE = auto()
    CODE_OF_CONDUCT = auto()
    CHANGELOG = auto()
    DEPLOYMENT_GUIDE = auto()
    UML_DIAGRAM = auto()
    CODE_COMMENTS = auto()


class OutputFormat(Enum):
    MARKDOWN = "md"
    ASCIIDOC = "adoc"
    RESTRUCTURED_TEXT = "rst"
    HTML = "html"
    MERMAID = "mermaid"
    PLANTUML = "puml"