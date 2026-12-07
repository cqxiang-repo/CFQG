"""Claim-only runs, shared comparison policies, and the co-exploration loop."""
import os
from dataclasses import replace
from time import perf_counter

from cfqg.config import load_config as load_legacy_config, resolve_path
from cfqg.utils import digest, utc_now
from .fgd import configured_fgd
from .generation import generate
from .model import Ledger, ProviderTransport, pack
from .prompts import PROMPTS, VERSION
from .reasoning import ReasoningStore
from .schema import AgentResult, ClaimDraft, Config, DirectResult, ReasoningResult, RunResult
from .search import ActionPool, choose_new_action
from .semantic import ROOT, SemanticOperators, SemanticStore, load_registry, result_refs
from .trace import Trace, revision


class Engine:
    def __init__(self, claim, claim_id, cfg, trace, registry, transport, fgd):
        self.original, self.claim_id = claim, claim_id
        self.cfg, self.trace, self.started = cfg, trace, perf_counter()
        self.ledger = Ledger(cfg, trace, transport)
        self.graph = SemanticStore(registry, cfg, trace)
        self.operators = SemanticOperators(self.graph, fgd)
        self.identity = digest({
            "config": cfg.model_dump(), "registry": registry.hash, "prompts": PROMPTS,
            "provider": getattr(transport, "sampling_hash", getattr(transport, "model", None)),
            "local_fgd": getattr(fgd, "version", None)
        })
        self.pool = ActionPool(self.graph, cfg, trace, self.identity)
        self.claim = self.state = None
        self.challenges = []
        self.generation_status = None

    def commit_state(self, *sections):
        states = {}
        if "semantic_graph" in sections:
            states["semantic_graph"] = self.graph.export()
        if "reasoning_paths" in sections:
            states["reasoning_paths"] = self.state.export() if self.state else empty_reasoning()
        if "targets" in sections:
            states["targets"] = list(self.state.targets.values()) if self.state else []
        self.trace.event("state_committed", **states)

    def initialize(self):
        call = pack(self.cfg, "analysis", ClaimDraft, {"claim": self.original})
        reserve = self.ledger.reserve(reasoning=True)
        if not self.ledger.can(call, **reserve):
            return "budget_too_small"
        draft, _, status = self.ledger.ask(call, ClaimDraft, **reserve)
        if not draft:
            return f"analysis_{status}"
        if draft.scope_status == "unsupported":
            self.claim = {"claim_id": self.claim_id, "original_claim": self.original,
                          "scope_status": "unsupported", "verifier_relation": draft.verifier_relation}
            return "unsupported_claim"
        try:
            self.claim = self.graph.initialize(self.original, self.claim_id, draft)
        except ValueError as exc:
            self.trace.reject("analysis", exc)
            return "analysis_invalid"
        self.state = ReasoningStore(self.graph, self.pool, self.cfg, self.trace, self.claim)
        self.trace.event("claim_initialized", claim=self.claim, root=self.graph.node(ROOT))
        self.commit_state("semantic_graph", "reasoning_paths", "targets")
        return None

    def action_opportunity(self, spec, path, current_result, missing=None):
        search = self.cfg.search
        if (self.pool.can_execute(spec) and self.ledger.usage["semantic_ops"] < search.max_semantic_ops
                and self.ledger.usage["reasoning_steps"] < search.max_reasoning_steps):
            return True
        if self.ledger.usage["replay_steps"] >= search.max_replay_steps:
            return False
        problem = path or {"lineage_id": "", "missing": ""}
        if missing is not None:
            problem = dict(problem, missing=missing)
        call = self.operators.prepare(spec, self.claim)
        return self.pool.reused(spec, problem, call, exclude=current_result) is not None

    def reason_input(self, delivery, stage, schema, memory=None, inspect=None, compact=False):
        graph, cfg = self.graph, self.cfg
        paths = []
        anchored = {ROOT, delivery.anchor}
        visible = set(delivery.refs) | anchored
        for key in delivery.requests:
            path = self.state.paths[key[0]]
            conditions = [self.state.conditions[c] for c in path["condition_ids"]]
            paths.append({**{k: path[k] for k in ("id", "version", "semantic_refs", "commitment_refs",
                         "knowledge_basis", "alternative_access", "missing", "expected_result",
                         "construction_hint", "redirect_count")}, "conditions": conditions,
                          "pending_action": path["pending_action"].model_dump(mode="json")})
            anchored.add(path["pending_action"].node_id)
            visible.update(path["semantic_refs"])
            visible.update(ref for cond in conditions for ref in cond["source_refs"] if graph.lookup(ref))
        if inspect:
            anchored.add(inspect)
        visible.update(anchored)
        for ref in list(visible):
            if ref in graph.edges:
                visible.update(graph.edges[ref][key] for key in ("head", "tail"))
            if ref in graph.slots:
                visible.add(graph.slots[ref]["node_id"])

        def context(refs):
            return [{k: v for k, v in graph.lookup(ref).items()
                     if k not in {"created_step", "source_action_ids", "source_action_id"}}
                    for ref in sorted(refs)]

        def legal(refs):
            if stage not in {"reasoning", "agent"}:
                return {}
            return {ref: [spec.relation or "fgd" for spec in graph.legal_specs(ref)
                          if self.action_opportunity(spec, None, delivery.result_id)]
                    for ref in sorted(refs & graph.nodes.keys())}

        data = {"claim": self.claim, "delivery": delivery.export(), "paths": paths,
                "structures": context(visible), "legal_actions": legal(visible),
                "limits": {"new_paths": cfg.search.max_new_paths_per_step,
                           "children_per_parent": cfg.search.max_children_per_parent,
                           "new_targets": cfg.search.max_new_targets_per_step},
                "existing_targets": [], "other_requests": []}
        if delivery.result_id:
            result = self.pool.results[delivery.result_id]
            data["result_status"] = result["status"]
        if stage == "agent":
            data["memory"] = memory
            data["inspectable_nodes"] = sorted(graph.nodes)
        cap = cfg.budget.reasoning_max_input
        call = pack(cfg, stage, schema, data)

        if compact and call.input_tokens > cap:
            # Keep the original claim, all evidence IDs, and complete path predicates.
            data["claim"] = dict(data["claim"], unresolved_interpretations=[], disclosed_information=[])
            baseline = data["structures"]
            for excerpt_limit in (100, 56, 24, 0):
                structures = []
                for item in baseline:
                    row = {k: v for k, v in item.items() if v and k not in {"situation_id", "depth"}}
                    for field in ("text", "meaning"):
                        if field in row and len(row[field]) > excerpt_limit:
                            row[field] = row[field][:excerpt_limit] + "…" if excerpt_limit else ""
                    structures.append(row)
                data["structures"] = structures
                call = pack(cfg, stage, schema, data)
                if call.input_tokens <= cap:
                    break
            self.trace.event("input_truncated", stage=stage, field="surrounding_context",
                             structural_excerpt_limit=excerpt_limit, packed_tokens=call.input_tokens)

        def add(field, values):
            nonlocal call
            accepted = 0
            for value in values:
                data[field].append(value)
                candidate = pack(cfg, stage, schema, data)
                if candidate.input_tokens > cap:
                    data[field].pop()
                    break
                call = candidate
                accepted += 1
            if accepted < len(values):
                self.trace.event("input_truncated", stage=stage, field=field, dropped=len(values) - accepted)
            return accepted

        if call.input_tokens <= cap:
            extra = set()
            for ref in sorted(anchored):
                local = graph.local_context(ref, include_slots=delivery.discover or ref == inspect)
                extra.update(item["id"] for name in ("nodes", "edges", "slots") for item in local[name])
            for ref in sorted(extra - visible):
                if add("structures", context({ref})):
                    visible.add(ref)
            data["legal_actions"] = legal(visible)
            with_legal = pack(cfg, stage, schema, data)
            if with_legal.input_tokens <= cap:
                call = with_legal
            else:
                data["legal_actions"] = legal({item["id"] for item in data["structures"]} & anchored)
                call = pack(cfg, stage, schema, data)
            summaries = [{"id": item["id"], "proposition": item["proposition_schema"]}
                         for item in self.state.targets.values()]
            add("existing_targets", summaries[::-1])
            add("other_requests", [spec.model_dump(mode="json")
                for key, spec in sorted(self.pool.requests.items()) if key not in delivery.requests][:12])
        return call, visible

    def process_reasoning(self, delivery, stage="reasoning", schema=ReasoningResult, memory=None, inspect=None):
        # Preserve every included path's original expected result and conditions.
        call, visible = self.reason_input(delivery, stage, schema, memory, inspect)
        while call.input_tokens > self.cfg.budget.reasoning_max_input and len(delivery.requests) > 1:
            overflow = self.pool.new_delivery(delivery.result_id, delivery.refs, delivery.requests[-1:],
                                              "exact", False, delivery.anchor)
            self.pool.queue.appendleft(overflow)
            delivery = replace(delivery, requests=delivery.requests[:-1])
            call, visible = self.reason_input(delivery, stage, schema, memory, inspect)
        if call.input_tokens > self.cfg.budget.reasoning_max_input:
            call, visible = self.reason_input(delivery, stage, schema, memory, inspect, compact=True)
        self.trace.step += 1
        self.ledger.usage["reasoning_steps"] += 1
        self.trace.event("reasoning_started", **delivery.export(), stage=stage)
        draft = None
        if call.input_tokens <= self.cfg.budget.reasoning_max_input:
            draft, _, status = self.ledger.ask(call, schema, **self.ledger.reserve())
        else:
            status = "input_budget"
        if not draft:
            self.trace.reject(stage, status, delivery=delivery.id)
        if stage == "reasoning":
            self.state.apply(draft, delivery, visible, self.action_opportunity)
        elif draft:
            for target in draft.targets[:self.cfg.search.max_new_targets_per_step]:
                origin = "new_discovery" if delivery.action_id and set(delivery.refs) & set(target.semantic_refs) else "direct"
                self.state.add_target(target, visible, origin)
        self.pool.consumed_delivery(delivery, self.state.paths)
        self.commit_state("reasoning_paths", "targets")
        return draft, visible

    def result_delivery(self, result, requests, *, discover=True, reuse_type="new"):
        result_id = result["result_id"]
        ex = self.pool.executions[result_id]
        cap = self.cfg.search.max_paths_per_delivery
        for offset in range(cap, len(requests), cap):
            self.pool.queue.append(self.pool.new_delivery(result_id, result_refs(result),
                requests[offset:offset+cap], "exact", False, ex.spec.node_id))
        return self.pool.new_delivery(result_id, result_refs(result), requests[:cap],
                                      reuse_type, discover and result["status"] == "ok", ex.spec.node_id)

    def replay(self):
        pool, state = self.pool, self.state
        while pool.queue:
            batch = pool.queue.popleft()
            active = tuple(key for key in batch.requests if pool.active(key))
            if active:
                return replace(batch, requests=active)
        matches = {}
        for key, spec in sorted(pool.requests.items()):
            path = state.paths[key[0]]
            call = self.operators.prepare(spec, self.claim)
            reused = pool.reused(spec, path, call)
            if reused:
                matches.setdefault((*reused, spec.node_id), []).append(key)
            elif not pool.can_execute(spec):
                state.close(path, "suspended", "action_attempts_exhausted")
        if matches:
            (result_id, refs, kind, anchor), keys = next(iter(matches.items()))
            return pool.new_delivery(result_id, refs, keys[:self.cfg.search.max_paths_per_delivery],
                                     kind, False, anchor)
        return None

    def remaining(self):
        usage, search = self.ledger.usage, self.cfg.search
        return usage["reasoning_steps"] < search.max_reasoning_steps and self.ledger.can()

    def execute(self, spec, mode, call, counts):
        ex = self.pool.begin(spec, mode, call, counts)
        self.ledger.usage["semantic_ops"] += 1
        requests = self.pool.matching(spec)
        raw, ids, status = self.operators.execute(spec, call, self.ledger, self.ledger.reserve(reasoning=True))
        result = self.graph.add_result(ex, raw, status, ids)
        self.pool.commit(ex, result)
        self.trace.event("semantic_committed", result=result,
                         structure=[self.graph.lookup(ref) for ref in result_refs(result)])
        self.commit_state("semantic_graph")
        return self.result_delivery(result, requests)

    def co_explore(self):
        self.process_reasoning(self.pool.new_delivery(refs=[ROOT]))
        c = self.cfg.search
        while self.remaining():
            if self.ledger.usage["replay_steps"] < c.max_replay_steps:
                replay = self.replay()
                if replay and self.ledger.can(**self.ledger.reserve(reasoning=True)):
                    self.ledger.usage["replay_steps"] += 1
                    self.process_reasoning(replay)
                    continue
                if replay:
                    self.trace.event("replay_unserviceable", **replay.export(), reason="budget_exhausted")
                    for key in replay.requests:
                        self.state.close(self.state.paths[key[0]], "suspended", "replay_budget_exhausted")
            elif self.pool.queue:
                while self.pool.queue:
                    delivery = self.pool.queue.popleft()
                    self.trace.event("replay_unserviceable", **delivery.export(), reason="replay_limit")
                    for key in delivery.requests:
                        if self.pool.active(key):
                            self.state.close(self.state.paths[key[0]], "suspended", "replay_limit")
            if self.ledger.usage["semantic_ops"] >= c.max_semantic_ops:
                return "semantic_budget_exhausted"
            guided, opened = self.pool.frontiers()
            if not guided and not opened:
                return "no_legal_action"
            choice, call, counts = self.select(guided, opened, c.epsilon)
            if choice is None:
                return "budget_exhausted"
            spec, mode = choice
            self.process_reasoning(self.execute(spec, mode, call, counts))
        return "budget_exhausted"

    def select(self, guided, opened, epsilon):
        reserve = self.ledger.reserve(reasoning=True)
        calls = {spec.key: self.operators.prepare(spec, self.claim) for spec in [*guided, *opened]}
        affordable = {key for key, call in calls.items() if self.ledger.can(call, **reserve)}
        filtered_guided = [spec for spec in guided if spec.key in affordable]
        filtered_open = [spec for spec in opened if spec.key in affordable]
        choice = choose_new_action(filtered_guided, filtered_open, epsilon, self.pool.rng)
        return choice, calls[choice[0].key] if choice else None, [len(filtered_guided), len(filtered_open)]

    def direct(self, stage):
        while self.remaining():
            delivery = self.pool.new_delivery(refs=[ROOT])
            draft, _ = self.process_reasoning(delivery, stage, DirectResult)
            if stage == "direct" or not draft or not draft.targets:
                return "direct_complete"
        return "budget_exhausted"

    def semantic_baseline(self):
        while self.remaining() and self.ledger.usage["semantic_ops"] < self.cfg.search.max_semantic_ops:
            _, opened = self.pool.frontiers()
            if not opened:
                return "no_legal_action"
            choice, call, counts = self.select([], opened, 1)
            if not choice:
                return "budget_exhausted"
            self.process_reasoning(self.execute(choice[0], "open", call, counts),
                                   "semantic_search", DirectResult)
        return "budget_exhausted"

    def agent(self):
        delivery = self.pool.new_delivery(refs=[ROOT])
        memory, inspect = None, None
        seen, inspected = set(), set()
        while self.remaining():
            draft, visible = self.process_reasoning(delivery, "agent", AgentResult, memory, inspect)
            if not draft:
                return "agent_no_decision"
            memory, inspect = draft.memory, draft.inspect_node
            try:
                if draft.action and inspect:
                    raise ValueError("agent requested both an action and an inspection")
                if inspect:
                    if inspect not in self.graph.nodes or inspect in inspected:
                        raise ValueError("unknown or already inspected node")
                    inspected.add(inspect)
                    delivery = self.pool.new_delivery(refs=[inspect], anchor=inspect)
                    self.trace.event("graph_inspected", node_id=inspect)
                    continue
                if not draft.action:
                    return "agent_finished"
                spec = self.graph.validate_action(draft.action, visible)
            except ValueError as exc:
                self.trace.reject("agent", exc)
                delivery = self.pool.new_delivery(refs=[ROOT])
                inspect = None
                continue
            if not self.remaining():
                break
            call = self.operators.prepare(spec, self.claim)
            path = {"lineage_id": "agent", "missing": repr(spec.key)}
            reused = self.pool.reused(spec, path, call)
            if reused and (spec.key, reused[0]) not in seen and (
                    self.ledger.usage["replay_steps"] < self.cfg.search.max_replay_steps
                    and self.ledger.can(**self.ledger.reserve(reasoning=True))):
                result_id, refs, kind = reused
                seen.add((spec.key, result_id))
                self.pool.consumed.add(self.pool.problem(path, result_id))
                self.ledger.usage["replay_steps"] += 1
                delivery = self.pool.new_delivery(result_id, refs, (), kind, False, spec.node_id)
                continue
            if (self.ledger.usage["semantic_ops"] >= self.cfg.search.max_semantic_ops
                    or not self.ledger.can(call, **self.ledger.reserve(reasoning=True))):
                return "budget_exhausted"
            if not self.pool.can_execute(spec):
                self.trace.reject("agent", "action exhausted", spec=spec.model_dump(mode="json"))
                delivery = self.pool.new_delivery(refs=[spec.node_id], anchor=spec.node_id, discover=False)
                continue
            delivery = self.execute(spec, "guided", call, [1, 0])
            seen.add((spec.key, delivery.result_id))
            self.pool.consumed.add(self.pool.problem(path, delivery.result_id))
        return "budget_exhausted"

    def run(self):
        issue = self.initialize()
        if issue:
            status = issue if issue in {"unsupported_claim", "budget_too_small"} else "error"
            return self.finish(status, issue)

        methods = {"co_explore_v03": self.co_explore, "semantic_search": self.semantic_baseline,
                   "strong_search_agent": self.agent, "direct_llm": lambda: self.direct("direct"),
                   "reasoning_direct": lambda: self.direct("reasoning_direct")}
        stop = methods[self.cfg.method]()
        for path_id in sorted(self.state.open_paths):
            self.state.close(self.state.paths[path_id], "suspended", stop)
        if not self.state.targets:
            return self.finish("no_targets", stop)
        self.challenges, self.generation_status = generate(self.cfg, self.trace, self.ledger, self.state)
        return self.finish("ok" if self.challenges else "no_challenges", stop)

    def finish(self, status, stop):
        trace = self.trace
        targets = list(self.state.targets.values()) if self.state else []
        usage = self.ledger.usage
        self.commit_state("semantic_graph", "reasoning_paths", "targets")
        trace.event("run_stopped", status=status, stop_reason=stop, usage=usage,
                    generation_status=self.generation_status)
        metrics = {"status": status, "stop_reason": stop, "usage": usage,
                   "generation_status": self.generation_status,
                   "elapsed_seconds": perf_counter() - self.started,
                   "node_count": len(self.graph.nodes), "edge_count": len(self.graph.edges),
                   "slot_count": len(self.graph.slots), "path_count": len(self.state.paths) if self.state else 0,
                   "target_count": len(targets), "challenge_count": len(self.challenges),
                   "action_modes": dict(self.pool.mode_counts), "rejected_count": trace.rejected_count}
        data = {"config.json": self.cfg.model_dump(), "claim.json": self.claim or {
                    "claim_id": self.claim_id, "original_claim": self.original},
                "semantic_graph.json": self.graph.export(),
                "reasoning_paths.json": self.state.export() if self.state else empty_reasoning(),
                "actions.json": self.pool.export(), "targets.json": targets,
                "challenges.json": self.challenges, "metrics.json": metrics}
        if not self.cfg.output.save_snapshots:
            data = {name: value for name, value in data.items() if name in {"metrics.json", "challenges.json"}}
        for name, value in data.items():
            trace.snapshot(name, value)
        files = sorted(p.name for p in trace.directory.iterdir()) if trace.directory else []
        trace.snapshot("manifest.json", {"schema_version": "0.3", "run_id": trace.run_id,
                       "method": self.cfg.method, "claim_id": self.claim_id, "seed": self.cfg.seed,
                       "model": getattr(self.ledger.transport, "model", self.cfg.model),
                       "provider": getattr(self.ledger.transport, "contract", {}),
                       "code_revision": revision() if trace.directory else None, "prompt_version": VERSION,
                       "prompt_hash": digest(PROMPTS), "config_hash": self.identity,
                       "registry_hash": self.graph.registry.hash, "started_at": trace.started_at,
                       "finished_at": utc_now(), "files": [*files, "manifest.json"], "status": status})
        return RunResult(run_id=trace.run_id, status=status, stop_reason=stop, challenges=self.challenges,
                         targets=targets, usage=usage, output_dir=str(trace.directory) if trace.directory else None)


def empty_reasoning():
    return {"paths": [], "conditions": [], "children": {}, "node_to_paths": {}, "open_paths": []}


def run(claim: str, config: Config, *, claim_id="C001", output_dir="runs",
        transport=None, registry=None, local_fgd=None, legacy_config=None) -> RunResult:
    if not isinstance(claim, str) or not claim.strip():
        raise ValueError("claim must be a non-empty string")
    trace = Trace(config, claim_id, output_dir)
    if transport is None:
        legacy = legacy_config or load_legacy_config(os.environ.get("CFQG_PROVIDER_CONFIG", "config.json"))
        transport = ProviderTransport(legacy, config, trace)
        if registry is None:
            registry = load_registry(resolve_path(legacy, legacy["registry_path"]))
    if local_fgd is None and config.fgd.fst_path:
        local_fgd = configured_fgd(config.fgd)
    engine = Engine(claim, claim_id, config, trace, registry or load_registry(), transport, local_fgd)
    try:
        return engine.run()
    except (KeyboardInterrupt, OSError) as exc:
        trace.reject("run", type(exc).__name__)
        if engine.state:
            for path_id in sorted(engine.state.open_paths):
                engine.state.close(engine.state.paths[path_id], "suspended", "error")
        return engine.finish("error", "interrupted" if isinstance(exc, KeyboardInterrupt) else "io_error")
