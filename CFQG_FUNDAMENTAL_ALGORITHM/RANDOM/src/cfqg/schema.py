from dataclasses import asdict, dataclass, field
from typing import Any

PROTOCOL_VERSION = "auto_objective_v4"
CONTRACT_REVISION = "frame_guided_v4_search_trace_v1"
OBJECTIVES = {"identity", "veracity"}


@dataclass
class Node:
    id: str
    text: str
    kind: str
    predicate: str | None = None
    roles: dict = field(default_factory=lambda: {"x": "none", "others": [], "semantic_roles": {}})
    epistemic_status: str = "asserted"
    atomic_depth: int = 0
    created_at_step: int = 0
    creation_ref: str | None = None
    decomposition_status: str = "pending"


@dataclass
class Edge:
    source_id: str
    target_id: str
    relation: str
    edge_type: str
    created_at_step: int


@dataclass
class FrameDefinition:
    local_id: str
    name: str
    evoking_span: str
    meaning: str


@dataclass
class FrameElement:
    frame_id: str
    role: str
    value: str | None
    meaning: str


@dataclass
class OpenSlotSpec:
    anchor_frame_id: str
    anchor_role: str
    origin: str
    target: str
    known_constraint: str


@dataclass
class EntityMention:
    text: str


@dataclass
class Slot:
    id: str
    source_node_id: str
    frame_id: str
    anchor_role: str
    origin: str
    target: str
    known_constraint: str
    created_at_step: int = 0


@dataclass
class InitializationResult:
    objective: str
    nodes: list[dict]


@dataclass
class Candidate:
    id: str
    slot_id: str
    source_node_id: str
    frame_id: str
    anchor_role: str
    target: str
    known_constraint: str
    source_type: str
    discovery_path: list
    epistemic_status: str
    discovered_at_step: int
    original_candidate_ids: list[str] = field(default_factory=list)
    source_slot_ids: list[str] = field(default_factory=list)

    @property
    def anchor(self):
        return self.frame_id + "." + self.anchor_role


@dataclass
class FeasibilityResult:
    candidate_id: str
    target: str
    relevant: bool
    checkable: bool
    counterfactual_usable: bool
    reason: str
    potentially_checkable: bool = field(init=False)

    def __post_init__(self):
        self.potentially_checkable = bool(self.relevant and self.checkable and self.counterfactual_usable)


@dataclass
class ChallengeFamily:
    id: str
    description: str
    members: list[str]


@dataclass
class Challenge:
    claim_id: str
    family_id: str
    generation_status: str
    selected_candidate_id: str | None = None
    template: str = ""
    verifier_fill_rule: str = ""
    illustrative_example: str = ""
    reason: str | None = None
    error: str | None = None
    call_id: str | None = None
    format_success: bool = False
    requires_verifier_confirmation: bool = True
    exact_duplicate_of: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    semantic_status: str = "not_assessed"


def plain(value: Any) -> Any:
    if hasattr(value, "__dataclass_fields__"):
        return plain(asdict(value))
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [plain(v) for v in value]
    return value
