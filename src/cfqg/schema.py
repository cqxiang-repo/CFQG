from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Node:
    id: str
    text: str
    kind: str
    predicate: str | None = None
    roles: dict = field(default_factory=lambda: {"x": "none", "others": []})
    entity_subkind: str = "unknown"
    atomic_depth: int = 0
    created_at_step: int = 0
    creation_ref: str | None = None
    decomposition_status: str = "pending"
    entity_mentions: list = field(default_factory=list)
    epistemic_status: str = "asserted"
    modality: list[str] = field(default_factory=list)
    semantic_status: str = "unverified"
    duplicate_exact: list[str] = field(default_factory=list)
    potential_duplicate: list[str] = field(default_factory=list)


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
class Slot:
    id: str
    source_node_id: str
    role: str
    meaning: str
    status: str
    value_hint: str | None = None
    created_at_step: int = 0


@dataclass
class Candidate:
    id: str
    candidate_kind: str
    text: str
    source_node_id: str
    discovery_path: list
    discovered_at_step: int
    slot_id: str | None = None
    epistemic_status: str = "asserted"
    modality: list[str] = field(default_factory=list)
    claim_context_relations: list = field(default_factory=list)
    provenance: list = field(default_factory=list)
    source_candidate_ids: list[str] = field(default_factory=list)
    anchor_value: str | None = None
    semantic_status: str = "unverified"
    duplicate_exact: list[str] = field(default_factory=list)


@dataclass
class FeasibilityResult:
    candidate_id: str
    checkable_aspect: str
    relevance: bool
    accessibility: bool
    false_premise: bool
    reason: str
    valid: bool
    objective: str = "identity"
    target: str = ""
    claim_scope: str = ""
    applicability_conditions: list[str] = field(default_factory=list)
    reference_status: str = "unconfirmed"
    construction_basis: str = ""
    generic_only: bool = False
    conditional: bool = False


@dataclass
class VerificationTarget:
    id: str
    target: str
    objective: str
    source_candidate_ids: list[str]
    source_path: list
    claim_scope: str
    applicability_conditions: list[str]
    reference_status: str
    valid: bool
    construction_basis: str
    epistemic_status: str
    modality: list[str]
    provenance: list = field(default_factory=list)


@dataclass
class ChallengeFamily:
    id: str
    experience: str
    tested_relation: str
    variable: str
    false_premise_pattern: str
    members: list[str]
    objective: str = "identity"
    applicability_conditions: list[str] = field(default_factory=list)


@dataclass
class Challenge:
    claim_id: str
    family_id: str
    candidate_id: str
    variant_index: int
    false_premise: str
    question: str
    generation_status: str
    warnings: list[str] = field(default_factory=list)
    error: str | None = None
    call_id: str | None = None
    objective: str = "identity"
    target_id: str | None = None
    applicability_conditions: list[str] = field(default_factory=list)
    reference_status: str = "unconfirmed"
    format_success: bool = False
    target_alignment_pass: bool | None = None
    single_false_premise_pass: bool | None = None
    premise_in_question_pass: bool | None = None
    verified_false_in_scenario: bool | None = None
    semantic_quality_status: str = "unverified"


def plain(value: Any) -> Any:
    if hasattr(value, "__dataclass_fields__"):
        return plain(asdict(value))
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [plain(v) for v in value]
    return value
