from dataclasses import asdict, dataclass, field
from typing import Any

PROTOCOL_VERSION = "auto_objective_v3"
CONTRACT_REVISION = "minimal_prompt_v3"
OBJECTIVES = {"identity", "veracity", "ambiguous"}
ENTITY_TYPES = {"object", "artifact", "tool", "place", "person", "animal", "natural_force"}


@dataclass
class Node:
    id: str
    text: str
    kind: str
    predicate: str | None = None
    roles: dict = field(default_factory=lambda: {"x": "none", "others": []})
    entity_type: str | None = None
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
class CoreFE:
    role: str
    status: str
    value: str | None
    meaning: str


@dataclass
class EntityMention:
    text: str
    entity_type: str


@dataclass
class Slot:
    id: str
    source_node_id: str
    role: str
    meaning: str
    status: str
    value_hint: str | None = None
    created_at_step: int = 0


@dataclass
class InitializationResult:
    objective: str
    nodes: list[dict]
    relations: list[tuple[int, str, int]]


@dataclass
class Candidate:
    id: str
    role: str
    meaning: str
    value_hint: str | None
    slot_id: str | None
    source_node_id: str
    source_type: str
    discovery_path: list
    epistemic_status: str
    discovered_at_step: int
    original_candidate_ids: list[str] = field(default_factory=list)
    source_slot_ids: list[str] = field(default_factory=list)


@dataclass
class FeasibilityResult:
    candidate_id: str
    target: str
    relevant: bool
    verifier_can_check: bool
    false_premise_possible: bool
    conditions: list[str]
    reason: str
    potentially_checkable: bool = field(init=False)

    def __post_init__(self):
        self.potentially_checkable = bool(self.relevant and self.verifier_can_check and
                                         self.false_premise_possible and self.conditions)


@dataclass
class ChallengeFamily:
    id: str
    tested_relation: str
    variable: str
    false_premise_pattern: str
    members: list[str]
    representative_candidate_id: str | None = None


@dataclass
class Challenge:
    claim_id: str
    family_id: str
    representative_candidate_id: str
    generation_status: str
    false_premise: str = ""
    question: str = ""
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
