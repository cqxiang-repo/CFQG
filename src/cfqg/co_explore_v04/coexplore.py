"""The incremental co-exploration entry point over the v0.4 semantic runner."""
import json
from typing import Annotated, ClassVar

from pydantic import Field

from cfqg.utils import digest
from .analysis import validate_root
from .runner import SemanticRun
from .schema import Budget, Config, FGDConfig, NodeDraft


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
        return result
