from .admission import hard_admission
from .decompose import decompose_node
from .expand import expand_one
from .llm_client import LLMError
from .parsers import ParseError,parse_expansion
from .policies import make_policy
from .schema import plain


def state_snapshot(graph,attempted,history,rng,trace):
    return plain({"step":len(history),"expansion_calls":trace.totals["calls_by_stage"].get("expansion",0),
        "graph":graph.snapshot(),"attempted_actions":sorted(attempted),
        "action_attempt_counts":[{"action":a,"count":c} for a,c in sorted(attempted.items())],
        "action_history":history,"rng_state":rng.getstate(),"cumulative_totals":trace.totals})


def search_claim(claim,graph,cfg,registry,llm,prompts,trace,rng):
    for nid in list(graph.initial_roots):decompose_node(claim,graph.nodes[nid],graph,llm,prompts,trace,cfg,0)
    counts={};history=[];policy=make_policy(cfg["search"]["policy"])
    initial=state_snapshot(graph,counts,history,rng,trace)
    trace.dump("graph_initial.json",initial);trace.event("initial_state",state=initial);trace.checkpoint(0,initial)
    stop="budget_exhausted"
    for step in range(1,cfg["search"]["max_expansion_calls"]+1):
        pool=registry.legal_actions(graph,counts,cfg["search"]["max_atomic_depth"],cfg["search"]["max_attempts_per_action"])
        if not pool:stop="empty_frontier";break
        action=policy.select_action(graph,pool,history,rng);counts[action]=counts.get(action,0)+1
        trace.event("action_selected",step=step,selected_action=action,pre_step_action_pool=pool,attempt_index=counts[action])
        response=None;parsed=None;error=None;failure_id=None
        admission={"accepted":False,"rejection_reason":None,"semantic_status":"rejected"}
        try:
            response=expand_one(claim,graph,action,registry,llm,prompts)
            parsed=parse_expansion(response.text)
            trace.record_parse("expansion",response.call_id,True)
            admission=hard_admission(action,parsed,graph,registry,cfg["search"]["max_atomic_depth"])
        except (LLMError,ParseError) as exc:
            if isinstance(exc,ParseError):trace.record_parse("expansion",response.call_id,False,error=str(exc))
            error=str(exc);failure_id=getattr(exc,"call_id",None);admission["rejection_reason"]="api_or_format_error"
        if admission["accepted"]:
            parent=graph.nodes[action[0]]
            child=graph.add_node(text=parsed["text"],kind=parsed["kind"],roles=parsed.get("roles",{"x":"none","others":[],"semantic_roles":{}}),
                epistemic_status="hypothetical",atomic_depth=parent.atomic_depth+1,
                created_at_step=step,creation_ref="step:{}:{}:{}:{}".format(step,action[0],action[1],counts[action]),
                decomposition_status="not_applicable" if parsed["kind"]=="entity" else "pending")
            graph.add_edge(parent.id,child.id,action[1],"atomic",step)
            decompose_node(claim,child,graph,llm,prompts,trace,cfg,step)
        outcome="accepted" if admission["accepted"] else "failed" if error else "no_tail" if parsed and parsed.get("no_expansion") else "rejected"
        history.append({"step":step,"action":action,"attempt_index":counts[action],"outcome":outcome,
                        "source_depth":graph.nodes[action[0]].atomic_depth,"reason":admission["rejection_reason"],
                        "call_id":response.call_id if response else failure_id})
        state=state_snapshot(graph,counts,history,rng,trace)
        trace.event("step_completed",step=step,selected_action=action,outcome=outcome,parsed_expansion=parsed,
                    admission_result=admission,error=error,call_id=response.call_id if response else failure_id,state_after=state)
        if step in cfg["search"]["checkpoints"]:trace.checkpoint(step,state)
    final=state_snapshot(graph,counts,history,rng,trace)
    trace.dump("graph_final.json",final);trace.event("search_finished",completed_step=len(history),stop_reason=stop)
    return final,stop
