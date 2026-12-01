"""Learned rollout and the semantic update shared with historical replay."""
from collections import Counter
from dataclasses import asdict, replace
from importlib.metadata import version
from random import Random
from time import perf_counter

from cfqg.admission import hard_admission
from cfqg.action_outcomes import read_jsonl
from cfqg.costs import cost_view
from cfqg.expand import expand_one
from cfqg.generate import generate_families
from cfqg.graph_store import GraphStore
from cfqg.initialize import initialize_claim
from cfqg.llm_client import BudgetExhausted, LLMClient
from cfqg.logging import TraceRecorder
from cfqg.parsers import parse_expansion
from cfqg.schema import ChallengeFamily, plain
from cfqg.utils import digest

from . import VERSION
from .config import FGD_IFM_STAGES, require_asset
from .contracts import TechnicalError, action_features, labels_for, unknown_labels
from .families import FamilyState, IFMFormatError, JointProvider, update_families
from .fgd import Decomposer, FSTParser, FrameNetLookup, adapt_candidates, llm_fallback
from .mock import MockLLM
from .policy import select_action

FAILURES = (ValueError, OSError, KeyError, TypeError, RuntimeError, KeyboardInterrupt)


def new_trace(directory, record, settings, mock, behavior_policy):
    seed = int(digest([settings.data["seed"], record["claim_id"]])[:16], 16)
    trace = TraceRecorder(directory, record, settings.baseline, seed, settings.registry,
                          settings.prompts, mock)
    if settings.fgd_ifm_provider and not mock:
        # The baseline recorder has one price table. Keep mixed-provider costs unknown.
        trace.cfg = {**trace.cfg, "pricing": {**trace.cfg["pricing"],
                     "input_per_million": 0, "output_per_million": 0}}
        trace.manifest["estimated_cost_basis"] = "unconfigured_multi_provider"
    trace.manifest.update(learned=settings.manifest(mock), learned_contract=VERSION,
                          search_policy=behavior_policy, dataset_version=settings.data["dataset_version"])
    trace.dump("run_manifest.json", trace.manifest)
    return trace


class BoundedClient:
    def __init__(self, llm, max_characters, routes=None):
        self.llm, self.max_characters = llm, max_characters
        self.routes = routes or {}

    def call(self, stage, system, user):
        if len(system) + len(user) > self.max_characters:
            raise TechnicalError(f"{stage}: configured input character limit exceeded")
        return self.routes.get(stage, self.llm).call(stage, system, user)


def make_llm(settings, trace, mock, llm=None):
    routes = {}
    if llm is None:
        llm = MockLLM(trace) if mock else LLMClient(settings.baseline, trace)
        if settings.fgd_ifm_provider and not mock:
            alternate = LLMClient(settings.fgd_ifm_provider, trace)
            trace.secrets.append(alternate.api["api_key"])
            routes = dict.fromkeys(FGD_IFM_STAGES, alternate)
    return BoundedClient(llm, settings.data["limits"]["max_input_characters"], routes)


class LocalTrace:
    """Track local calls separately from API cost and tokens."""
    def __init__(self):
        self.totals = {}

    def count(self, event_type, data):
        if event_type not in {"local_inference", "fgd_cache_hit", "ifm_cache_hit"}:
            return
        stage = data.get("stage", event_type)
        entry = self.totals.setdefault(stage, {"calls": 0, "seconds": 0.0,
                                              "reported_input_tokens": 0, "unreported_calls": 0})
        entry["calls"] += 1
        entry["seconds"] += data.get("elapsed_seconds", 0.0)
        if data.get("input_tokens") is None:
            entry["unreported_calls"] += 1
        else:
            entry["reported_input_tokens"] += data["input_tokens"]


def make_decomposer(settings, mock):
    if mock:
        from .mock import parser, lookup
        return Decomposer(parser, lookup, "synthetic-fixture")
    import nltk
    nltk_path = settings.resolve(settings.data["assets"]["nltk_data"])
    nltk.data.path.insert(0, str(nltk_path))
    for resource in ("framenet_v17", "wordnet.zip", "omw-1.4.zip"):
        try:
            nltk.data.find(f"corpora/{resource}", paths=[str(nltk_path)])
        except LookupError as exc:
            raise FileNotFoundError(f"Install {resource} under {nltk_path}") from exc
    if version("frame-semantic-transformer") != settings.data["assets"]["fst"]["package_version"]:
        raise ValueError("FST package differs from the configured version")
    lookup = FrameNetLookup()
    parser = FSTParser(require_asset(settings, "fst"), settings.data["assets"]["device"])
    return Decomposer(parser, lookup, settings.environment(mock))


class SemanticSession:
    def __init__(self, settings, trace, decomposer, mock, *, llm=None, root_cache=None, confirmed=False):
        if not mock:
            settings.guard_real(confirmed)
        self.trace, self.decomposer = trace, decomposer
        self.llm = make_llm(settings, trace, mock, llm)
        self.joint = JointProvider(self.llm,
                                   settings.data["limits"]["ifm_input_characters"])
        self.retry_ifm = settings.data["ifm_format_retry"]
        self.root_cache = root_cache
        self.state = FamilyState()
        self.candidates = []
        self.max_fgd = settings.data["search"]["max_fgd_nodes"]
        self.processed_nodes = set()

    def observe(self, claim, objective, graph, new_ids, step, action_id):
        batch = []
        for nid in new_ids:
            if nid in self.processed_nodes:
                raise TechnicalError(f"Node {nid} already decomposed")
            if len(self.processed_nodes) >= self.max_fgd:
                raise TechnicalError("FGD node budget exhausted")
            node = graph.nodes[nid]
            try:
                result = self.decomposer.decompose(node, lambda n: llm_fallback(self.llm, self.trace, n),
                                                   self.trace)
            except FAILURES as exc:
                node.decomposition_status = "failed"
                graph.decompositions[nid] = {"status": "failed", "error": str(exc)}
                raise
            self.processed_nodes.add(nid)
            node.decomposition_status = "completed"
            graph.decompositions[nid] = {**asdict(result), "step": step,
                                         "source_action_id": action_id}
            batch.extend(adapt_candidates(graph, node, result, step, action_id))
            self.trace.event("fgd_completed", node_id=nid, decomposition=asdict(result), step=step)
        self.candidates.extend(batch)
        self.trace.event("candidate_batch", step=step, candidates=batch)
        if not batch:
            return []
        cache_key = digest([claim, objective, plain(batch)]) if step == 0 and self.root_cache is not None else None
        decisions = None
        self.joint.last_call_id = None
        correction = None

        def provider(*args):
            nonlocal decisions
            if cache_key and cache_key in self.root_cache:
                decisions = self.root_cache[cache_key]
                self.trace.event("ifm_cache_hit", step=step, source=decisions["source"])
                return decisions["result"]
            result = self.joint(*args, format_correction=correction)
            decisions = {"source": str(self.trace.directory), "result": result}
            return result

        diagnostics = []
        for attempt in (1, 2):
            try:
                families = update_families(claim, objective, batch, self.state, provider, step,
                                           diagnostics=diagnostics)
                break
            except FAILURES as exc:
                call_id = self.joint.last_call_id
                if call_id:
                    self.trace.record_parse("family", call_id, False, error=str(exc))
                if not (attempt == 1 and call_id and self.retry_ifm and isinstance(exc, IFMFormatError)
                        and self.trace.call_budget_available()):
                    raise
                correction = str(exc)
                self.trace.event("ifm_format_retry", step=step, rejected_call_id=call_id,
                                 next_attempt=2, reason=correction)
        if self.joint.last_call_id:
            self.trace.record_parse("family", self.joint.last_call_id, True)
        if cache_key:
            self.root_cache[cache_key] = decisions
        if diagnostics:
            self.trace.event("ifm_new_groups_split", step=step, splits=diagnostics)
        self.trace.event("ifm_completed", step=step,
                         evaluations=[self.state.evaluated[c.candidate.id] for c in batch],
                         observed_family_ids=families, family_after=self.state.snapshot())
        return families


def save_semantics(trace, graph, session, steps):
    trace.dump("graph.json", graph.snapshot())
    trace.dump("families.json", session.state.snapshot())
    trace.jsonl("steps.jsonl", steps)
    trace.jsonl("candidates.jsonl", session.candidates)
    trace.jsonl("feasibility.jsonl", list(session.state.evaluated.values()))


def attach_local_meter(trace, observer=None):
    local = LocalTrace()
    emit = trace.event

    def event(event_type, **data):
        local.count(event_type, data)
        emit(event_type, **data)
        if observer:
            observer(event_type, **data)

    trace.event = event
    return local


def expansion(runtime, claim, graph, action, step, settings):
    llm, trace = runtime.llm, runtime.trace
    depth = settings.data["search"]["max_atomic_depth"]
    response = expand_one(claim, graph, action, settings.registry, llm, settings.prompts)
    try:
        parsed = parse_expansion(response.text)
    except ValueError as exc:
        trace.record_parse("expansion", response.call_id, False, error=str(exc))
        raise
    trace.record_parse("expansion", response.call_id, True)
    admission = hard_admission(action, parsed, graph, settings.registry, depth)
    new_ids = []
    if admission["accepted"]:
        child = graph.add_node(text=parsed["text"], kind=parsed["kind"],
                               roles=parsed.get("roles") or {"x": "none", "others": [], "semantic_roles": {}},
                               atomic_depth=graph.nodes[action[0]].atomic_depth + 1,
                               created_at_step=step, creation_ref=response.call_id,
                               epistemic_status="hypothetical")
        graph.add_edge(action[0], child.id, action[1], "atomic", step)
        new_ids.append(child.id)
    return {"call_id": response.call_id, "response": response.text, "parsed": parsed,
            "admission": admission, "new_node_ids": new_ids,
            "outcome": "accepted" if new_ids else "no_tail" if parsed.get("no_expansion") else "rejected"}


def run_claim(record, directory, settings, decomposer, scorer, mock, *, llm=None, confirmed=False):
    search = settings.data["search"]
    policy = search["policy"]
    trace = new_trace(directory, record, settings, mock, policy)
    local = attach_local_meter(trace)
    session = SemanticSession(settings, trace, decomposer, mock, llm=llm, confirmed=confirmed)
    if scorer:
        scorer.trace = trace
        trace.manifest["afit_checkpoint"] = scorer.identity
    timer = perf_counter()
    rng = Random(trace.seed)
    graph = GraphStore()
    rows, counts, history, challenges = [], {}, [], []
    step_record = None
    status, stop, error = "complete", "expansion_budget", None
    search_status, search_stop = "not_run", None
    requested = search["challenge_k"] if search["challenge_enabled"] else 0
    reserved_calls = 3 + int(settings.data["ifm_format_retry"]) + requested
    generation_error, selected_count = None, 0
    cap = settings.data["limits"]["max_calls"]
    stage = "initialization"
    try:
        # Reserve initialization, one FGD fallback and the budgeted IFM attempts for step 0.
        if cap < reserved_calls:
            raise BudgetExhausted(stage, cap)
        initial = initialize_claim(record, graph, session.llm, settings.prompts, trace)
        stage = "initial_family_state"
        session.observe(record["claim"], initial.objective, graph, list(graph.nodes), 0, None)
        trace.dump("initial_state.json", {"graph": graph.snapshot(), "families": session.state.snapshot(),
                                          "cost": cost_view(trace.totals)})
        for step in range(1, search["max_expansions"] + 1):
            stage = "selection"
            pool = settings.registry.legal_actions(graph, counts, search["max_atomic_depth"],
                                                   search["max_attempts_per_action"])
            if not pool:
                stop = "empty_frontier"
                break
            # Reserve expansion, fallback and the budgeted IFM attempts for its admitted node.
            if trace.totals["calls"] + reserved_calls > cap:
                status, stop = "budget_limited", "call_budget"
                break
            if len(session.processed_nodes) >= search["max_fgd_nodes"]:
                status, stop = "budget_limited", "fgd_budget"
                break
            features = [action_features(graph, a, settings.registry, counts, search["max_atomic_depth"],
                                        search["max_attempts_per_action"]) for a in pool]
            before = session.state.compact()
            scores = scorer.score(pool, record["claim"], features, before) if scorer else [
                {"action": list(a), "novelty": None, "overlap": None} for a in pool]
            action, reason = select_action(scores, history, step, rng, search["near_top_delta"],
                                           search["explore_every"], policy)
            selected = pool.index(action)
            step_record = {"step": step, "action": features[selected], "action_id": list(action),
                           "family_ids_in_score_order": [f["id"] for f in before],
                           "families_before": before, "family_members_before": session.state.snapshot(),
                           "pool": plain(pool), "scores": [{k: v for k, v in s.items() if k != "direction"}
                                                          for s in scores],
                           "selection": reason, "cost_before": cost_view(trace.totals)}
            trace.event("action_selected_v2", **step_record)
            stage = "expansion"
            step_record["observation"] = expansion(session, record["claim"], graph, action, step, settings)
            counts[action] = counts.get(action, 0) + 1
            stage = "incremental_family"
            observed = session.observe(record["claim"], initial.objective, graph,
                                       step_record["observation"]["new_node_ids"], step, f"A{step}")
            if scorer:
                history.append(scores[selected]["direction"])
            labels = labels_for(before, observed)
            old_ids = {f["id"] for f in before}
            step_record.update(status="complete", labels=labels, observed_family_ids=observed,
                               action_executed=True, step_call_id=step_record["observation"]["call_id"],
                               new_family_ids=[fid for fid in observed if fid not in old_ids],
                               repeated_family_ids=[fid for fid in observed if fid in old_ids],
                               families_after=session.state.snapshot(), cost_after=cost_view(trace.totals),
                               local_cost=plain(local.totals))
            rows.append(step_record)
            trace.event("step_completed_v2", **step_record)
            save_semantics(trace, graph, session, rows)
            step_record = None
        search_status = "budget_limited" if status == "budget_limited" else "complete"
        search_stop = stop
        if requested:
            stage = "generation"
            selected_families = list(session.state.families.values())[:requested]
            selected_count = len(selected_families)
            if trace.totals["calls"] + selected_count > cap:
                raise BudgetExhausted(stage, cap)
            by_id = {c.candidate.id: c.candidate for c in session.candidates}
            candidates, evaluations, eligible_families = [], [], []
            for f in selected_families:
                members = session.state.members[f.id]
                eligible_families.append(ChallengeFamily(f.id, f.canonical_target,
                                                         [t.candidate_id for t in members]))
                for target in members:
                    candidate = by_id[target.candidate_id]
                    candidates.append(replace(candidate, target=target.checkable_aspect,
                        known_constraint=f"{candidate.known_constraint}\nCondition: {target.condition}"))
                    evaluations.append(session.state.evaluated[candidate.id])
            challenges = generate_families(record["claim_id"], record["claim"], candidates,
                evaluations, eligible_families, initial.objective, settings.baseline, session.llm,
                settings.prompts, trace, normalized_main_claim=graph.nodes[graph.initial_roots[0]].text)
            if any(ch.generation_status == "failed" for ch in challenges):
                generation_error = error = "At least one challenge generation failed"
                if status == "complete":
                    status = "partial"
    except FAILURES as exc:
        status = "budget_limited" if isinstance(exc, BudgetExhausted) else "partial" if graph.nodes else "failed"
        error = trace.scrub(f"{type(exc).__name__}: {exc}")
        stop = "call_budget" if isinstance(exc, BudgetExhausted) else stage
        if stage == "generation":
            generation_error = error
        else:
            search_status = "budget_limited" if isinstance(exc, BudgetExhausted) else "technical_failure"
            search_stop = stop
        if step_record is not None:
            call_id = (step_record.get("observation", {}).get("call_id")
                       or getattr(exc, "call_id", None))
            executed = trace.totals["calls_by_stage"].get("expansion", 0) > sum(
                bool(row["action_executed"]) for row in rows)
            step_record.update(status="technical_unknown", labels=unknown_labels(step_record["families_before"]),
                               action_executed=executed, step_call_id=call_id,
                               families_after=session.state.snapshot(), error=error,
                               cost_after=cost_view(trace.totals), local_cost=plain(local.totals))
            rows.append(step_record)
        trace.event("run_error", error=error, stage=stage)
    save_semantics(trace, graph, session, rows)
    if stage == "generation" and not challenges:
        challenges = read_jsonl(trace.directory / "challenges.jsonl", optional=True)
    trace.jsonl("challenges.jsonl", challenges)
    challenge_statuses = Counter(ch["generation_status"] for ch in plain(challenges))
    shortfall = requested - selected_count if stage == "generation" else None
    generation_status = "disabled" if not requested else "not_run"
    if stage == "generation":
        if generation_error or challenge_statuses["failed"]:
            generation_status = "technical_failure"
        elif challenge_statuses["abstained"]:
            generation_status = "abstained"
        elif shortfall:
            generation_status = "family_shortage"
        else:
            generation_status = "success"
    trace.finish(status, stop_reason=stop, error=error, local_inference=local.totals,
                 wall_seconds=perf_counter()-timer, family_count=len(session.state.families),
                 expansion_attempts=trace.totals["calls_by_stage"].get("expansion", 0),
                 search_status=search_status, search_stop_reason=search_stop,
                 generation_status=generation_status, generation_error=generation_error,
                 requested_challenges=requested, selected_families_for_generation=selected_count,
                 family_shortfall=shortfall, generation_abstention_count=challenge_statuses["abstained"],
                 generation_failure_count=challenge_statuses["failed"],
                 challenge_count=challenge_statuses["success"])
    if status != "complete" and error and error.startswith("KeyboardInterrupt:"):
        raise KeyboardInterrupt
    return trace.manifest
