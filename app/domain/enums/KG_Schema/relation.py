from dataclasses import dataclass, field
from typing import Dict, Any, Optional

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
    dist: str
    type: str  # e.g., "USES", "INHERITS"
    line_num: Optional[int] = None