from enum import Enum, auto


class DocumentationType(Enum):
    README = auto()
    API_REFERENCE = auto()
    CHANGELOG = auto()
    DIAGRAM = auto()
    CODE_FILE = auto()


class OutputFormat(Enum):
    MARKDOWN = "md"
    ASCIIDOC = "adoc"
    RESTRUCTURED_TEXT = "rst"
    HTML = "html"
    MERMAID = "mermaid"
    PLANTUML = "puml"
    YAML = "yaml"
    code = "code"