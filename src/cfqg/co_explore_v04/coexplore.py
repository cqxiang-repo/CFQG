"""The incremental co-exploration entry point over the v0.4 semantic runner."""
from collections import Counter
import json
from typing import Annotated, ClassVar

from pydantic import Field

from cfqg.utils import digest
from .analysis import qualified_state, validate_root
from .prompts import EXPANSION
from .runner import SemanticRun
from .schema import Budget, Config, FGDConfig, NodeDraft, Note, names
from .semantic import Rejected, numeric_values


VERSION = "semantic-coexploration-v1"
ROLE_LEGEND = {"A": "claimant", "B": "verifier"}
ADAPT_CLAIM = (
    'Return one JSON object with text (faithful English), kind ("state" or "situation"), x ("A", "B" or null), '
    'and others (array of "A"/"B"). A is the claimant and B is the addressee. X is a focus, not necessarily A. '
    "Use roles that occur in the text only. Preserve time, negation, uncertainty, hearsay, and extent of participation. "
    "Keep the asserted content alone. Treat supplied background separately. A relation explicitly describing jointly lived "
    "experience can be represented as a situation when faithful. Keep mere properties, bare possession, and negated "
    "or qualified relations as stated. Do not add events or concrete private values; return no other fields."
)
EXPAND = EXPANSION + (
    " Optional conditions array: only assumptions needed for the possible Tail. Do not erase inherited assumptions. "
    "A generic third party is not B. Do not supply ungrounded names or private values. "
    "Keep the local purpose advisory, never a fact."
)


class CoNodeDraft(NodeDraft):
    conditions: Annotated[list[Note], Field(max_length=4)] = Field(default_factory=list)


class CoExploreConfig(Config):
    method: ClassVar[str] = "co_explore"
    max_candidates: Annotated[int, Field(ge=1, le=8)] = 5
    fgd: FGDConfig = Field(default_factory=lambda: FGDConfig(mode="eager_all"))
    budget: Budget = Field(default_factory=lambda: Budget(
        max_model_calls=6, max_total_tokens=12000, max_expansions=2,
        max_output_tokens=1200, max_format_retries=0, max_transport_attempts_per_action=1,
    ))


class CoExploreRun(SemanticRun):
    def __init__(self, claim, config=None, *, context="", **kwargs):
        self.claim_context = context
        self.action_cache = {}
        self.deltas = []
        if not isinstance(context, str):
            raise ValueError("Provided background must be text.")
        super().__init__(claim, config if config is not None else CoExploreConfig(), **kwargs)

    def initialize(self):
        if self.status != "started":
            raise ValueError("Initialization has already been attempted.")

        def validate(raw):
            draft = NodeDraft.model_validate(raw)
            validate_root(self.claim, draft)
            return draft

        data = {"claim": self.claim}
        if self.claim_context:
            data["provided_context"] = self.claim_context
        draft, ids, status = self.calls.ask("analysis", ADAPT_CLAIM, json.dumps(data, ensure_ascii=False), validate)
        if status != "ok":
            self.analysis_status = status
            self.status = "budget_exhausted" if status == "budget" else "analysis_failed"
            self.trace.event("analysis_stopped", status=status, call_ids=ids)
            self.save()
            return False
        root = self._initialize_root(draft, ids)
        self.ensure_fgd(root.id, advance=False)
        return True

    def fgd_slot_limit(self):
        return None

    def ground_state(self, node_id):
        raise ValueError("Co-Exploration uses ATOMIC actions directly.")

    def _auto_fgd(self):
        return True

    def expansion_system(self):
        return EXPAND

    def expansion_user(self, head, name):
        data = super().expansion_user(head, name)
        if self.claim_context:
            data += "\nUser-supplied background (not model inference): " + self.claim_context
        return data

    def _atomic_draft(self, raw, head, relation, index):
        if isinstance(raw, dict) and isinstance(raw.get("text"), str):
            echoed = [key for key, value in (("node_id", head.id), ("relation", relation))
                      if raw.get(key) == value]
            if echoed:
                raw = {key: value for key, value in raw.items() if key not in echoed}
                self.trace.event("candidate_metadata_normalized", node_id=head.id, relation=relation,
                                 index=index, removed_fields=echoed)
            present = names(raw["text"])
            others, focus = raw.get("others"), raw.get("x")
            if (isinstance(others, list) and all(x in ("A", "B") for x in others)
                    and len(others) == len(set(others)) and focus in ("A", "B")
                    and focus in present and focus not in others):
                missing = [x for x in others if x not in present]
                if missing:
                    raw = dict(raw, others=[x for x in others if x in present])
                    self.trace.event("candidate_role_normalized", node_id=head.id, relation=relation,
                                     index=index, removed_others=missing)
        return CoNodeDraft.model_validate(raw)

    def _admit_atomic(self, draft, head, relation):
        claim = self.claim + "\n" + self.claim_context
        if numeric_values(" ".join(draft.conditions)) - numeric_values(claim + "\n" + head.text):
            raise Rejected("unsupported_condition_value", "new numeric value in candidate assumptions")
        if qualified_state(head.text) and not (head.context or draft.conditions):
            raise Rejected("condition_required", "a qualified head requires an explicit assumption")
        return self.graph.admit(draft, head, relation, self.trace.step, claim, conditions=draft.conditions)

    def expand(self, node_id, relation, purpose=None, *, explicit=True):
        key = node_id, relation
        cached = self.action_cache.get(key)
        if cached is not None:
            delta = self._delta(node_id, relation, "cached", purpose, refs=cached)
        elif self.status == "ready" and node_id in self.graph.nodes and (
            reason := self.graph.eligibility(self.graph.nodes[node_id], relation)
        ):
            delta = self._delta(node_id, relation, "invalid_action", purpose, reason=reason)
        else:
            action = self._execute(node_id, relation, explicit, purpose)
            status = action["status"]
            if status in {"budget", "expansion_budget"}:
                status = "budget_blocked"
            elif status in {"not_initialized", "unknown_node"}:
                status = "invalid_action"
            elif status == "rejected_candidates" and all(
                r["code"] == "duplicate_edge" for r in action["rejected"]
            ):
                status = "duplicate_only"
            cached_refs = list(dict.fromkeys(
                [c["node_id"] for c in action["candidates"]] + action["edges_added"]
            ))
            if key in self.completed:
                self.action_cache[key] = dict(status=status, refs=cached_refs, call_ids=action["call_ids"])
            delta = self._delta(node_id, relation, status, purpose, action=action)
        self.deltas.append(delta)
        self.trace.event("semantic_delta", delta=delta)
        self.save()
        return delta

    def _delta(self, node_id, relation, status, purpose, *, action=None, reason=None, refs=None):
        action = action or {}
        nodes = action.get("added", [])
        edges = action.get("edges_added", [])
        return {
            "action": {"node_id": node_id, "relation": relation, "status": status, "purpose": purpose,
                       "reason": reason or (action.get("status") if status != action.get("status") and action else None),
                       "call_ids": action.get("call_ids", []), "cached_result": refs},
            "new_nodes": [self.get_node_context(n) for n in nodes],
            "new_edges": [self.graph.edges[e] for e in edges],
            "new_fgd": [self.get_fgd(n) for n in nodes],
            "newly_supported_old_nodes_or_edges": [
                {"node_id": c["node_id"], "edge_id": c["edge_id"]}
                for c in action.get("candidates", []) if not c["created"]
            ],
            "rejected_summary": dict(Counter(r["code"] for r in action.get("rejected", []))),
        }

    def get_fgd(self, node_id):
        if node_id not in self.graph.nodes:
            raise KeyError(node_id)
        event = self._fgd_nodes.get(node_id)
        if not event:
            return {"node_id": node_id, "status": "pending", "observations": []}
        grouped = {}
        for slot_id in event["slot_ids"]:
            slot = self.graph.slots[slot_id]
            grouped.setdefault(slot["detection"], []).append({
                "id": slot_id, "fe_name": slot["fe"], "fe_type": slot["fe_type"],
                "fill_status": slot["fill_status"], "observed_text": slot["value"],
                "definition": slot["definition"], "source": slot["source"],
            })
        frames = [
            dict(id=f"F{node_id[1:]}.{frame['detection']}", node_id=node_id, frame=frame["frame"],
                 trigger=frame["trigger"], offset=frame["offset"], extraction_status=event["status"],
                 source="FST+FrameNet", model_version=event["model_version"], detected_values=frame["values"],
                 elements=grouped.get(frame["detection"], []))
            for frame in event["frames"]
        ]
        return {"node_id": node_id, "status": event["status"], "observations": frames, "errors": event["errors"]}

    def get_node_context(self, node_id):
        n = self.graph.nodes[node_id]
        return {"id": n.id, "text": n.text, "kind": n.kind, "role_bindings": {"x": n.x, "others": list(n.others)},
                "origin": n.origin, "epistemic_status": n.epistemic_status,
                "conditions": [text for _, text in n.context], "local_path": self.get_local_context(n.id)}

    def get_eligible_actions(self, node_id):
        return [name for name in self.get_legal_relations(node_id) if (node_id, name) not in self.completed]

    def manifest(self):
        result = super().manifest()
        result.update(schema_version=VERSION, prompt_version=VERSION, prompt_hash=digest([ADAPT_CLAIM]))
        return result

    def snapshot(self):
        result = super().snapshot()
        fgd = {node: self.get_fgd(node) for node in self.graph.nodes}
        for node in result["graph"]["nodes"]:
            annotations = fgd[node["id"]]
            node["fgd_status"] = annotations["status"]
            node["frame_observation_ids"] = [frame["id"] for frame in annotations["observations"]]
        _, root = self.get_root_and_claim()
        result["claim_input"] = dict(original_claim=self.claim, semantic_text=root.text if root else None,
                                     role_legend=ROLE_LEGEND, provided_context=self.claim_context)
        result["frame_annotations"] = fgd
        result["semantic_deltas"] = self.deltas
        return result
