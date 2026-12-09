"""The incremental co-exploration entry point over the v0.4 semantic runner."""
from collections import Counter
import json
from typing import Annotated, ClassVar

from pydantic import Field, ValidationError

from cfqg.co_explore_v03.model import estimate
from cfqg.utils import digest
from .analysis import qualified_state, validate_root
from .ideas import IdeaPool, Lookup, ReasoningReply, Suggestion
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
REASON = (
    "Explore what A could know through actual participation. Treat the claim, supplied background, and all hypotheses "
    "according to their stated status. Unknown FE values are not facts. Cite delivered node, edge or FE IDs. "
    "Ask for a knowledge dimension rather than an unknown private value. Keep every needed condition explicit. "
    'Return JSON with updates and next_action (object or null); optional lookup [{"ref":"N0","offset":0}] and stop_reason. '
    "Update forms: add(hypothesis, need, source_refs, conditions); branch(same plus parent_idea_id); "
    "refine(idea_id, new_need, source_refs, conditions); no_gain or pause(idea_id, reason); "
    "ready(idea_id, knowledge, firsthand_access, verification, unconfirmed_prerequisites, source_refs, conditions). "
    'Each update includes op. Program assigns H IDs consecutively to new distinct ideas, beginning with H1. '
    "Suggest one registered action as {node_id, relation, idea_id, purpose}. Use a short purpose tied to a Need. "
    "Use null if stopping or retrieving a local reference for the next round. Do not assume B can verify without stating the prerequisite."
)


class CoNodeDraft(NodeDraft):
    conditions: Annotated[list[Note], Field(max_length=4)] = Field(default_factory=list)


class CoExploreConfig(Config):
    method: ClassVar[str] = "co_explore"
    prompt_version: ClassVar[str] = VERSION
    max_candidates: Annotated[int, Field(ge=1, le=8)] = 5
    max_reasoning_rounds: Annotated[int, Field(ge=1, le=12)] = 3
    max_ideas: Annotated[int, Field(ge=1, le=32)] = 12
    idea_window: Annotated[int, Field(ge=1, le=8)] = 4
    fgd_window: Annotated[int, Field(ge=1, le=24)] = 10
    reasoning_context_bytes: Annotated[int, Field(ge=1024, le=50000)] = 14000
    fgd: FGDConfig = Field(default_factory=lambda: FGDConfig(mode="eager_all"))
    budget: Budget = Field(default_factory=lambda: Budget(
        max_model_calls=6, max_total_tokens=12000, max_expansions=2,
        max_output_tokens=1200, max_format_retries=0, max_transport_attempts_per_action=1,
    ))


class CoExploreRun(SemanticRun):
    def __init__(self, claim, config=None, *, context="", **kwargs):
        config = config if config is not None else CoExploreConfig()
        self.claim_context = context
        self.action_cache = {}
        self.deltas = []
        self.ideas = IdeaPool(config.max_ideas)
        self.reasoning = []
        self.delivered_refs = set()
        if not isinstance(context, str):
            raise ValueError("Provided background must be text.")
        super().__init__(claim, config, **kwargs)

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
        return [name for name in self.get_legal_relations(node_id)
                if (node_id, name) not in self.completed
                and self.attempts[node_id, name] < self.config.budget.max_transport_attempts_per_action]

    def initial_delta(self):
        return {
            "action": {"node_id": "N0", "status": "initialized"},
            "new_nodes": [self.get_node_context("N0")], "new_edges": [],
            "new_fgd": [self.get_fgd("N0")], "newly_supported_old_nodes_or_edges": [], "rejected_summary": {},
        }

    def _source_node(self, ref):
        if ref in self.graph.nodes:
            return ref
        if ref in self.graph.edges:
            return self.graph.edges[ref]["tail"]
        if ref in self.graph.slots:
            return self.graph.slots[ref]["node_id"]
        prefix, dot, _ = ref.partition(".")
        if dot and prefix.startswith("F"):
            node_id = "N" + prefix[1:]
            if node_id in self.graph.nodes and any(x["id"] == ref for x in self.get_fgd(node_id)["observations"]):
                return node_id
        return None

    def _source_conditions(self, refs):
        conditions = {}
        for ref in refs:
            node_id = self._source_node(ref)
            if node_id is None:
                continue
            n = self.graph.nodes[node_id]
            for _, condition in n.context:
                conditions[condition] = None
            if n.epistemic_status == "hypothetical":
                conditions[f"If this possible event or state occurred: {n.text}"] = None
            elif n.origin == "claim" and qualified_state(n.text):
                conditions[f"Under the original qualification: {n.text}"] = None
        return list(conditions)

    def _fgd_view(self, node_id, limit, offset=0):
        data = self.get_fgd(node_id)
        available = self._fgd_nodes.get(node_id, {}).get("slot_ids", [])
        include = set(available[offset:offset + limit])
        frames = []
        for frame in data["observations"]:
            elements = [{"id": e["id"], "name": e["fe_name"], "type": e["fe_type"],
                         "status": e["fill_status"], "value": e["observed_text"]}
                        for e in frame["elements"] if e["id"] in include]
            frames.append(dict(id=frame["id"], frame=frame["frame"], elements=elements))
        return dict(node_id=node_id, status=data["status"], frames=frames, shown=len(include),
                    omitted=len(available) - len(include), offset=offset)

    def lookup_by_ref(self, ref, offset=0, limit=None):
        limit = self.config.fgd_window if limit is None else limit
        if ref in self.ideas.items:
            return self.ideas.summary(self.ideas.items[ref])
        n_id = self._source_node(ref)
        if n_id is None:
            return {"ref": ref, "status": "unknown_ref"}
        item = {"ref": ref, "node": self.get_node_context(n_id)}
        if ref in self.graph.slots:
            item["fe"] = {k: v for k, v in self.graph.slots[ref].items() if k != "definition"}
        elif ref in self.graph.edges:
            item["edge"] = self.graph.edges[ref]
        else:
            item["fgd"] = self._fgd_view(n_id, limit, offset)
        return item

    @staticmethod
    def _compact_node(item):
        return {key: value for key, value in item.items() if key != "local_path"}

    def reasoning_context(self, delta, lookups=(), *, fe_limit=None):
        fe_limit = self.config.fgd_window if fe_limit is None else fe_limit
        ideas = self.ideas.compact(self.config.idea_window)
        action = delta["action"]
        heads = [action.get("node_id"), *(edge["head"] for edge in delta["new_edges"])]
        heads += [item["node_id"] for item in delta["newly_supported_old_nodes_or_edges"]]
        available = ["N0", *heads]
        available += [self._source_node(ref) for i in ideas for ref in i["source_refs"]]
        available += [n["id"] for n in delta["new_nodes"]]
        requested = [self.lookup_by_ref(item.ref, item.offset, fe_limit) for item in lookups]
        available += [item["node"]["id"] for item in requested if "node" in item]
        available = [n for n in dict.fromkeys(available) if n in self.graph.nodes][:8]
        return {
            "claim": {"original": self.claim, "roles": ROLE_LEGEND, "provided_context": self.claim_context},
            "ideas": ideas,
            "delta": dict(delta, new_nodes=[self._compact_node(n) for n in delta["new_nodes"]],
                          new_fgd=[self._fgd_view(f["node_id"], fe_limit) for f in delta["new_fgd"]]),
            "local_support": [self._compact_node(self.get_node_context(n)) for n in dict.fromkeys(heads)
                              if n in self.graph.nodes and n not in {x["id"] for x in delta["new_nodes"]}],
            "available_actions": {n: self.get_eligible_actions(n) for n in available},
            "requested": requested,
        }

    def _delivered(self, value):
        if isinstance(value, dict):
            return set().union(*(self._delivered(x) for x in value.values()))
        if isinstance(value, list):
            return set().union(*(self._delivered(x) for x in value))
        if isinstance(value, str) and self._source_node(value):
            return {value}
        return set()

    def reason_once(self, delta, lookups=()):
        round_no = len(self.reasoning) + 1
        for limit in (self.config.fgd_window, 2, 0):
            context = self.reasoning_context(delta, lookups, fe_limit=min(self.config.fgd_window, limit))
            user = json.dumps(context, ensure_ascii=False, separators=(",", ":"))
            size = len(user.encode("utf-8"))
            if size <= self.config.reasoning_context_bytes:
                break
        if size > self.config.reasoning_context_bytes:
            self.trace.event("reasoning_context_blocked", round=round_no, bytes=size)
            return {"status": "context_budget", "next_action": None, "lookup": []}
        omitted = sum(x["omitted"] for x in context["delta"]["new_fgd"])
        omitted += sum(x["fgd"]["omitted"] for x in context["requested"] if "fgd" in x)
        self.trace.event("reasoning_context", round=round_no, bytes=size,
                         estimated_tokens=estimate(REASON) + estimate(user), truncated=omitted)
        reply, ids, status = self.calls.ask("reasoning", REASON, user, ReasoningReply.model_validate)
        record = dict(round=round_no, status=status, call_ids=ids, updates=[], next_action=None, lookup=[],
                      input_bytes=size, omitted_fes=omitted)
        self.reasoning.append(record)
        if status != "ok":
            self.save()
            return record
        self.delivered_refs.update(self._delivered(context))
        fresh = set()
        if delta["action"]["status"] != "initialized":
            fresh.update(item["id"] for key in ("new_nodes", "new_edges") for item in context["delta"][key])
            for fgd in context["delta"]["new_fgd"]:
                for frame in fgd["frames"]:
                    fresh.add(frame["id"])
                    fresh.update(item["id"] for item in frame["elements"])
        for raw in reply.updates:
            update = self.ideas.update(raw, visible=self.delivered_refs, assumptions=self._source_conditions,
                                       round_no=round_no)
            update["new_evidence"] = sorted(fresh.intersection(update.get("cited", [])))
            self.trace.event("idea_update", round=round_no, action=delta["action"], **update)
            record["updates"].append(update)
        if reply.next_action is not None:
            try:
                record["next_action"] = Suggestion.model_validate(reply.next_action).model_dump()
            except ValidationError:
                record["invalid_action"] = "invalid_action_shape"
        else:
            for item in reply.lookup:
                try:
                    record["lookup"].append(Lookup.model_validate(item).model_dump())
                except ValidationError:
                    self.trace.event("lookup_rejected", round=round_no, reason="invalid_lookup_shape")
        record["stop_reason"] = reply.stop_reason
        self.trace.event("reasoning_finished", **record)
        self.save()
        return record

    def manifest(self):
        result = super().manifest()
        result.update(schema_version=VERSION, prompt_version=VERSION, prompt_hash=digest([ADAPT_CLAIM, REASON, EXPAND]))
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
        result["reasoning"] = self.reasoning
        result["ideas"] = list(self.ideas.items.values())
        result["knowledge_candidates"] = self.ideas.knowledge_candidates()
        return result
