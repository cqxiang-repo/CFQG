from .admission import hard_admission
from .decompose import decompose_node
from .entities import infer_subkind, recover_roles, register_initial, register_mentions, detect_modality
from .expand import expand_one
from .llm_client import LLMError
from .parsers import ParseError, parse_expansion
from .schema import plain
from .policies import make_policy
from .metrics import search_metrics
from .scope import inherited_scopes


def state_snapshot(graph, attempted, step, rng, trace, history=None):
    counts = attempted if isinstance(attempted,dict) else dict.fromkeys(attempted,1)
    return plain({"step": step, "expansion_calls": trace.totals["calls_by_stage"].get("expansion", 0),
                  "decomposition_calls": trace.totals["calls_by_stage"].get("decomposition", 0),
                  "graph": graph.snapshot(), "attempted_actions": sorted(counts),
                  "action_attempt_counts":[{"action":action,"count":count} for action,count in sorted(counts.items())],
                  "action_history":history or [], "rng_state": rng.getstate(), "cumulative_totals": trace.totals,
                  "metrics":search_metrics(graph,history or [],trace.cfg,trace.totals)})


def search_claim(claim, graph, cfg, registry, llm, prompts, trace, rng, policy=None):
    policy = policy or make_policy(cfg["search"].get("policy","random"))
    for node_id in list(graph.initial_roots):
        node = graph.nodes[node_id]
        if node.kind in {"situation", "state"}:
            register_initial(graph, node, trace)
            decompose_node(claim, node, graph, llm, prompts, trace, cfg, 0)
    attempted, history, completed_step, stop_reason = {}, [], 0, "budget_exhausted"
    initial = state_snapshot(graph, attempted, 0, rng, trace, history)
    trace.dump("graph_initial.json", initial)
    trace.event("initial_state", state=initial)
    trace.checkpoint(0, initial)
    for step in range(1, cfg["search"]["max_expansion_calls"] + 1):
        pool = registry.legal_actions(graph, attempted, cfg["search"]["max_atomic_depth"],cfg["search"]["max_attempts_per_action"])
        if not pool:
            stop_reason = "empty_frontier"
            trace.event("search_stopped", step=completed_step, reason=stop_reason)
            break
        action = policy.select_action(graph,pool,history,rng)
        if action not in pool:
            raise ValueError("Policy selected an illegal action")
        attempted[action] = attempted.get(action,0) + 1
        attempt_index=attempted[action]
        trace.event("action_selected", step=step, pre_step_action_pool=pool, selected_action=action,
                    attempt_index=attempt_index, policy=policy.name)
        before = graph.snapshot()
        response, parsed, error, failure_call_id = None, None, None, None
        admission = {"accepted": False, "rejection_reason": None, "sanitized_entity_mentions": [], "warnings": []}
        try:
            response = expand_one(claim, graph, action, registry, llm, prompts)
            parsed = parse_expansion(response.text, strict=cfg.get("protocol_version") == "objective_v2")
            admission = hard_admission(action, parsed, graph, registry, cfg["search"]["max_atomic_depth"])
        except (LLMError, ParseError) as exc:
            error = str(exc); failure_call_id=getattr(exc,"call_id",None)
            admission["rejection_reason"] = "api_or_format_error: " + error
        if admission["accepted"]:
            parent = graph.nodes[action[0]]
            child = graph.add_node(text=parsed["text"], kind=parsed["kind"], roles=parsed.get("roles", recover_roles(parsed["text"])),
                                   entity_subkind=parsed.get("entity_subkind", infer_subkind(parsed["text"])) if parsed["kind"] == "entity" else "unknown",
                                   epistemic_status="hypothetical", semantic_status=admission["semantic_status"],
                                   local_modality=sorted(set(parsed.get("modality", [])) | set(detect_modality(parsed["text"]))),
                                   atomic_depth=parent.atomic_depth + 1, created_at_step=step,
                                   creation_ref=f"step:{step}:{action[0]}:{action[1]}:attempt:{attempt_index}",
                                   decomposition_status="not_applicable" if parsed["kind"] == "entity" else "pending")
            child.inherited_scope = inherited_scopes(parent, action[1], child)
            graph.add_edge(parent.id, child.id, action[1], "atomic", step)
            trace.event("node_admitted",step=step,node_id=child.id,semantic_status=child.semantic_status,
                        epistemic_status=child.epistemic_status,local_modality=child.local_modality,
                        inherited_scope=child.inherited_scope,roles=child.roles,
                        duplicate_exact=child.duplicate_exact,potential_duplicate=child.potential_duplicate)
            if child.kind in {"situation", "state"}:
                register_mentions(graph, child, admission["sanitized_entity_mentions"], step, trace)
                decompose_node(claim, child, graph, llm, prompts, trace, cfg, step)
        completed_step = step
        outcome="accepted" if admission["accepted"] else "failed" if error else "no_tail" if parsed and parsed.get("no_expansion") else "rejected"
        history.append({"step":step,"action":action,"attempt_index":attempt_index,"source_depth":graph.nodes[action[0]].atomic_depth,
                        "outcome":outcome,"reason":admission.get("rejection_reason"),"call_id":response.call_id if response else failure_call_id})
        state = state_snapshot(graph, attempted, step, rng, trace, history)
        after = graph.snapshot()
        trace.event("step_completed", step=step, selected_action=action, attempt_index=attempt_index, outcome=outcome,
                    call_id=response.call_id if response else failure_call_id,
                    parsed_expansion=parsed, error=error, admission_result=admission,
                    nodes_added=after["nodes"][len(before["nodes"]):], edges_added=after["edges"][len(before["edges"]):],
                    slots_added=after["slots"][len(before["slots"]):], state_after=state)
        if step in cfg["search"]["checkpoints"]:
            trace.checkpoint(step, state)
    final = state_snapshot(graph, attempted, completed_step, rng, trace, history)
    trace.dump("graph_final.json", final)
    trace.dump("search_metrics.json",final["metrics"])
    trace.event("search_finished", completed_step=completed_step, stop_reason=stop_reason,metrics=final["metrics"])
    return final, stop_reason
