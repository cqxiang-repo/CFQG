from .admission import hard_admission
from .decompose import decompose_node
from .expand import expand_one
from .llm_client import LLMError, BudgetExhausted
from .parsers import ParseError, parse_expansion
from .policies import make_policy
from .schema import plain
from .utils import digest


def state_snapshot(graph, attempted, history, rng, trace, policy=None):
    return plain({"step": len(history), "expansion_calls": trace.totals["calls_by_stage"].get("expansion", 0),
        "graph": graph.snapshot(), "attempted_actions": sorted(attempted),
        "action_attempt_counts": [{"action": a, "count": c} for a, c in sorted(attempted.items())],
        "action_history": history, "rng_state": rng.getstate(), "cumulative_totals": trace.totals,
        "logical_cumulative_totals": trace.logical_totals(),
        "policy_state": policy.snapshot() if policy else None})


def search_claim(claim, graph, cfg, registry, llm, prompts, trace, rng):
    if len(graph.initial_roots) != 1:
        raise ValueError("Search requires one initialized and decomposed root")
    root = graph.nodes[graph.initial_roots[0]]
    allowed = {"completed", "skipped_budget"} if cfg["generation"]["enabled"] else {"completed"}
    if root.decomposition_status not in allowed:
        raise ValueError("Search root decomposition has not completed")
    counts, history, policy = {}, [], make_policy(cfg["search"]["policy"])
    initial = state_snapshot(graph, counts, history, rng, trace, policy)
    trace.dump("graph_initial.json", initial)
    trace.event("initial_state", state=initial)
    trace.checkpoint(0, initial)
    initial_pool = registry.legal_actions(graph, counts, cfg["search"]["max_atomic_depth"], cfg["search"]["max_attempts_per_action"])
    trace.manifest.update(initial_graph_hash=digest(initial["graph"]),
        initial_action_count=len(initial_pool), root_action_count=sum(a[0] == root.id for a in initial_pool))
    stop = "budget_exhausted"
    for step in range(1, cfg["search"]["max_expansion_calls"] + 1):
        pool = registry.legal_actions(graph, counts, cfg["search"]["max_atomic_depth"], cfg["search"]["max_attempts_per_action"])
        if not pool:
            stop = "empty_frontier"
            break
        if not trace.call_budget_available():
            trace.event("call_budget_exhausted", stage="expansion", used=trace.logical_totals().get("calls", 0), limit=cfg["limits"]["max_logical_calls_per_claim"])
            stop = "call_budget_exhausted"
            break
        action = policy.select_action(graph, pool, history, rng)
        source = graph.nodes[action[0]]
        counts[action] = counts.get(action, 0) + 1
        before_nodes = set(graph.nodes)
        before_slots = {s.id for s in graph.slots}
        before_calls = trace.totals["calls"]
        graph_depth = len(graph.path(source.id)) - 1
        trace.event("action_selected", step=step, selected_action=action, pre_step_action_pool=pool,
            attempt_index=counts[action], tie_pool=policy.last_tie_pool, frontier_order=policy.last_frontier,
            source_atomic_depth=source.atomic_depth, source_graph_depth=graph_depth,
            source_path=graph.path(source.id), pre_state_step=step - 1,
            remaining_expansion_attempts_before=cfg["search"]["max_expansion_calls"] - step + 1)
        response = parsed = error = failure_id = None
        incomplete = False
        admission = {"accepted": False, "rejection_reason": None, "semantic_status": "rejected"}
        try:
            response = expand_one(claim, graph, action, registry, llm, prompts)
            parsed = parse_expansion(response.text)
            trace.record_parse("expansion", response.call_id, True)
            admission = hard_admission(action, parsed, graph, registry, cfg["search"]["max_atomic_depth"])
        except (LLMError, ParseError) as exc:
            if isinstance(exc, ParseError):
                trace.record_parse("expansion", response.call_id, False, error=str(exc))
            error, failure_id = str(exc), getattr(exc, "call_id", None)
            admission["rejection_reason"] = "api_or_format_error: " + error
        if admission["accepted"]:
            child = graph.add_node(text=parsed["text"], kind=parsed["kind"],
                roles=parsed.get("roles", {"x": "none", "others": [], "semantic_roles": {}}),
                epistemic_status="hypothetical", atomic_depth=source.atomic_depth + 1,
                created_at_step=step, creation_ref="step:{}:{}:{}:{}".format(step, action[0], action[1], counts[action]),
                decomposition_status="not_applicable" if parsed["kind"] == "entity" else "pending")
            graph.add_edge(source.id, child.id, action[1], "atomic", step)
            try:
                decompose_node(claim, child, graph, llm, prompts, trace, cfg, step)
            except BudgetExhausted:
                child.decomposition_status = "skipped_budget"
                incomplete = True
                stop = "call_budget_exhausted"
                trace.event("decomposition_skipped_budget", node_id=child.id, step=step, reason="logical_call_cap")
        outcome = "accepted" if admission["accepted"] else "failed" if error else "no_tail" if parsed and parsed.get("no_expansion") else "rejected"
        expansion_call_id = response.call_id if response else failure_id
        decomposition_calls = ["L{:05d}".format(i) for i in range(before_calls + 1, trace.totals["calls"] + 1)
                               if "L{:05d}".format(i) != expansion_call_id]
        history.append({"step": step, "action": action, "attempt_index": counts[action], "outcome": outcome,
            "source_depth": source.atomic_depth, "source_atomic_depth": source.atomic_depth,
            "source_graph_depth": graph_depth, "reason": admission["rejection_reason"],
            "call_id": expansion_call_id, "expansion_call_id": expansion_call_id,
            "decomposition_call_ids": decomposition_calls, "outcome_incomplete": incomplete,
            "created_node_ids": [nid for nid in graph.nodes if nid not in before_nodes],
            "created_slot_ids": [s.id for s in graph.slots if s.id not in before_slots]})
        state = state_snapshot(graph, counts, history, rng, trace, policy)
        trace.event("step_completed", step=step, selected_action=action, outcome=outcome,
            parsed_expansion=parsed, admission_result=admission, error=error, call_id=expansion_call_id,
            node_delta=[n for n in state["graph"]["nodes"] if n["id"] not in before_nodes],
            slot_delta=[s for s in state["graph"]["slots"] if s["id"] not in before_slots],
            edge_delta=[e for e in state["graph"]["edges"] if e["created_at_step"] == step],
            state_after=state, outcome_incomplete=incomplete)
        if step in cfg["search"]["checkpoints"]:
            trace.checkpoint(step, state)
        if incomplete:
            break
    final = state_snapshot(graph, counts, history, rng, trace, policy)
    trace.dump("graph_final.json", final)
    trace.event("search_finished", completed_step=len(history), stop_reason=stop)
    return final, stop
