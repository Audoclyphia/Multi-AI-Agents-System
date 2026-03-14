from dataclasses import dataclass, field
from typing import Dict, Any

@dataclass
class Relation:
    src: str  # stable_uri
    dst: str  # stable_uri
    type: str  # e.g., "USES", "INHERITS"
    props: Dict[str, Any] = field(default_factory=dict)
    
@dataclass
class UnClearRelation:
    src: str  # stable_uri
    node_name: str
    dst: str
    type: str  # e.g., "USES", "INHERITS"

    @property
    def dist(self) -> str:
        """
        Backwards-compatible alias for the 'dst' field.
        """
        return self.dst

    @dist.setter
    def dist(self, value: str) -> None:
        self.dst = value
