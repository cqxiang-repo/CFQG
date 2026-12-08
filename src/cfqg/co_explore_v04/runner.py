"""One claim, local FE attachments and bounded semantic operations."""
from random import Random
from time import perf_counter

from pydantic import ValidationError

from cfqg.co_explore_v03.semantic import load_registry
from cfqg.co_explore_v03.trace import Trace, revision
from cfqg.utils import digest, utc_now
from .analysis import validate_root, view_of
from .fgd import configure
from .model import Calls, provider_transport
from .prompts import ANALYSIS, EXPANSION, VERSION
from .schema import ClaimDraft, Config, Expansion
from .semantic import Graph, NODE_KINDS


class SemanticRun:
    def __init__(self, claim, config, *, claim_id="C001", output_dir="runs", registry=None, local=None,
                 legacy=None, transport=None):
        if not isinstance(claim, str) or not claim.strip():
            raise ValueError("Claim must be nonempty text.")
        self.claim, self.claim_id, self.config = claim, claim_id, config
        self.trace = Trace(config, claim_id, output_dir)
        self.registry = registry or load_registry()
        self.graph = Graph(self.registry, config.max_depth)
        self.local = local if local is not None else configure(config.fgd)
        self.actions, self.fgd_events, self.attempted = [], [], set()
        self.status = "started"
        self.finished_at = None
        self.view_reason = "analysis_pending"
        self.config_hash = digest(config.model_dump(mode="json"))
        if transport is None and legacy is None:
            raise ValueError("Supply provider config or an explicit mock transport.")
        self.mode = "real" if transport is None else getattr(transport, "mode", "mock")
        self.transport = transport if transport is not None else provider_transport(legacy, config, self.trace)
        self.calls = Calls(config.budget, self.trace, self.transport, self.mode)
        self.revision = revision()
        self.trace.event("run_started", mode=self.mode, config_hash=self.config_hash, fgd=self.local.describe())
        self.save()

    def initialize(self):
        if self.status != "started":
            raise ValueError("Initialization has already been attempted.")

        def validate(raw):
            if isinstance(raw, dict) and set(raw) == {"unsupported"} and isinstance(raw["unsupported"], str):
                return raw["unsupported"][:400] or "unsupported claim"
            draft = ClaimDraft.model_validate(raw)
            validate_root(self.claim, draft)
            return draft

        draft, ids, status = self.calls.ask("analysis", ANALYSIS, self.claim, validate)
        if status != "ok" or isinstance(draft, str):
            self.status = "unsupported_claim" if isinstance(draft, str) else f"analysis_{status}"
            self.trace.event("analysis_stopped", status=self.status, call_ids=ids, reason=draft)
            self.save()
            return False
        root = self.graph.add_node(draft, step=0, origin="claim")
        view, self.view_reason = view_of(draft)
        self.status = "ready"
        self.trace.event("claim_initialized", node_id=root.id, role_view=self.view_reason, call_ids=ids)
        self.attach_fgd(root)
        if view:
            node = self.graph.add_node(view, step=0, origin="contextual_view", head=root, relation="contextual_view")
            self.trace.event("contextual_view_added", head=root.id, node_id=node.id)
            self.attach_fgd(node)
        self.save()
        return True

    def attach_fgd(self, node):
        started = perf_counter()
        self.trace.event("local_fgd_started", node_id=node.id, mode=self.local.mode)
        try:
            result = self.local.extract(node.text, self.config.fgd.max_slots_per_node)
        except KeyboardInterrupt:
            event = dict(node_id=node.id, status="fgd_interrupted", frames=[], slot_ids=[], cached=False,
                         model_version=self.local.version, errors=[], seconds=perf_counter() - started)
            self.fgd_events.append(event)
            self.trace.event("local_fgd", **event)
            raise
        slots = [self.graph.add_slot(node, slot) for slot in result["slots"]]
        event = dict({key: value for key, value in result.items() if key != "slots"}, node_id=node.id,
                     slot_ids=[slot for slot in slots if slot], model_version=self.local.version)
        self.fgd_events.append(event)
        self.trace.event("local_fgd", **event)

    def get_root_and_claim(self):
        return self.claim, self.graph.nodes.get("N0")

    def get_new_semantic_items(self, since_step):
        return self.graph.new_items(since_step)

    def get_legal_relations(self, node_id):
        return self.graph.legal_relations(node_id)

    def get_local_context(self, node_id):
        return self.graph.local_context(node_id)

    def expansion_user(self, head, name):
        relation = self.registry.by_name[name]
        context = self.get_local_context(head.id)
        subject = self.graph.subject(head, name)
        kinds = sorted(NODE_KINDS.intersection(self.registry.target_kinds(name)))
        return "\n".join(filter(None, (
            f"Original claim: {self.claim}", f"Current node {head.id} ({head.kind}): {head.text}",
            "Recent path:\n" + context if context else "",
            f"Relation: {name} (Head → Tail)",
            f"Definition: {relation['atomic_meaning_zh']}", f"Guard: {relation['expansion_guard']}",
            f"Relation subject from Head: {subject}" if subject else "",
            f"Generate up to {self.config.max_candidates} candidates with Tail kind: {', '.join(kinds)}.",
        )))

    def expand(self, node_id, relation):
        head = self.graph.nodes.get(node_id)
        key = (node_id, relation)
        result = dict(node_id=node_id, relation=relation, added=[], rejected=[], call_ids=[])
        if self.status != "ready":
            return self.record_action(result, "not_initialized")
        if head is None:
            return self.record_action(result, "unknown_node")
        reason = self.graph.eligibility(head, relation)
        if reason:
            return self.record_action(result, reason)
        if key in self.attempted:
            return self.record_action(result, "already_attempted")
        if len(self.attempted) >= self.config.budget.max_expansions:
            return self.record_action(result, "expansion_budget")

        self.trace.step += 1
        self.trace.event("action_started", node_id=node_id, relation=relation)
        try:
            envelope, ids, status = self.calls.ask("expansion", EXPANSION, self.expansion_user(head, relation),
                                                   Expansion.model_validate)
        except KeyboardInterrupt:
            self.attempted.add(key)
            result["call_ids"] = [f"L{self.calls.usage['model_calls']:05}"]
            self.record_action(result, "interrupted")
            raise
        result["call_ids"] = ids
        if ids:
            self.attempted.add(key)
        if status != "ok":
            return self.record_action(result, status)
        for index, candidate in enumerate(envelope.candidates):
            if index >= self.config.max_candidates:
                result["rejected"].append(dict(index=index, reason="candidate_limit"))
                continue
            try:
                node = self.graph.admit(candidate, head, relation, self.trace.step, self.claim)
            except ValueError as exc:
                reason = str(exc)
                if isinstance(exc, ValidationError):
                    reason = "; ".join(error["msg"] for error in exc.errors(include_input=False, include_url=False))
                result["rejected"].append(dict(index=index, reason=reason))
                continue
            result["added"].append(node.id)
            try:
                self.attach_fgd(node)
            except KeyboardInterrupt:
                self.record_action(result, "interrupted")
                raise
        status = "ok" if result["added"] else ("rejected_candidates" if result["rejected"] else "empty")
        return self.record_action(result, status)

    def record_action(self, result, status):
        result.update(status=status, step=self.trace.step)
        self.actions.append(result)
        self.trace.event("action_finished", **result)
        self.save()
        return result

    def smoke(self, count):
        if not 0 <= count <= 3:
            raise ValueError("Open smoke supports at most three actions.")
        random = Random(self.config.seed)
        for _ in range(count):
            available = [(node_id, name) for node_id in self.graph.nodes for name in self.get_legal_relations(node_id)
                         if (node_id, name) not in self.attempted]
            if not available:
                break
            if self.expand(*random.choice(available))["status"] in {"budget", "expansion_budget"}:
                break

    def manifest(self):
        return dict(schema_version="0.4-phase1", run_id=self.trace.run_id, code_revision=self.revision,
                    started_at=self.trace.started_at, finished_at=self.finished_at, mode=self.mode,
                    config_hash=self.config_hash, registry_hash=self.registry.hash, prompt_version=VERSION,
                    prompt_hash=digest([ANALYSIS, EXPANSION]), seed=self.config.seed,
                    model=getattr(self.transport, "model", None),
                    provider=getattr(self.transport, "contract", None), fgd=self.local.describe())

    def snapshot(self):
        graph = self.graph.export()
        graph["eligibility"] = {node.id: {r: self.graph.eligibility(node, r) or "eligible"
                                         for r in sorted(self.registry.by_name)} for node in self.graph.nodes.values()}
        return dict(manifest=self.manifest(), claim_id=self.claim_id, claim=self.claim, status=self.status,
                    situation_view_reason=self.view_reason, graph=graph, actions=self.actions, fgd=self.fgd_events,
                    usage=dict(self.calls.usage, expansions=len(self.attempted),
                               local_fgd_seconds=sum(item["seconds"] for item in self.fgd_events)))

    def save(self):
        self.trace.snapshot("semantic_run.json", self.snapshot())

    def finish(self, status=None):
        if status:
            self.status = status
        self.finished_at = utc_now()
        self.trace.event("run_finished", status=self.status, usage=self.calls.usage)
        self.save()


def run(claim, config=None, *, actions=(), open_steps=0, **kwargs):
    session = SemanticRun(claim, config if config is not None else Config(), **kwargs)
    try:
        if session.initialize():
            for node_id, relation in actions:
                if node_id == "@view":
                    node_id = next((node.id for node in session.graph.nodes.values()
                                    if node.origin == "contextual_view"), "@view")
                session.expand(node_id, relation)
            session.smoke(open_steps)
    except KeyboardInterrupt:
        session.finish("interrupted")
        raise
    except Exception:
        session.finish("error")
        raise
    session.finish()
    return session
