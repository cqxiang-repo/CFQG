import random
from pathlib import Path
from .config import resolve_path,validate_assets
from .dataset import normalize_record
from .families import incremental_cluster
from .feasibility import evaluate_in_batches
from .generate import generate_families,reusable_generation_successes
from .graph_store import GraphStore
from .initialize import initialize_claim
from .llm_client import LLMClient, BudgetExhausted
from .logging import TraceRecorder
from .prompts import PromptLibrary
from .registry import Registry
from .search import search_claim
from .candidate_pool import exact_evaluation_pool
from .metrics import search_metrics,decomposition_metrics
from .source_metrics import source_counts
from .parsers import InitializationError
from .objectives import require_prediction
from .shared_initial import build_initial_state, verify_shared_state, InitialDecompositionError
from .action_outcomes import export_action_outcomes
from .schema import plain
from .utils import read_json
from .costs import cost_view


def postprocess(record,graph,cfg,llm,prompts,trace,saved_generation=None):
    if len(graph.initial_roots)!=1:
        raise ValueError("Generation requires exactly one initialized main root")
    normalized_main_claim=graph.nodes[graph.initial_roots[0]].text
    decomposition=decomposition_metrics(graph)
    trace.manifest.update(decomposition)
    objective=require_prediction(trace.manifest["predicted_objective"])
    raw=graph.candidates(cfg["candidates"])
    candidates=exact_evaluation_pool(raw) if cfg["candidates"]["exact_evaluation_dedup"] else raw
    trace.jsonl("candidates_raw.jsonl",raw);trace.jsonl("candidates.jsonl",candidates)
    trace.manifest["postprocessing_stage"]="feasibility"
    evaluations=evaluate_in_batches(record["claim"],candidates,objective,cfg,llm,prompts,trace)
    trace.manifest.update(feasibility_evaluated=len(evaluations),potentially_checkable_count=sum(e.potentially_checkable for e in evaluations))
    trace.manifest["postprocessing_stage"]="family"
    families=incremental_cluster(record["claim"],candidates,evaluations,objective,cfg,llm,prompts,trace)
    trace.manifest.update(family_count=len(families), family_complete=True)
    trace.manifest["postprocessing_stage"]="action_outcomes"
    export_safely(trace)
    if not cfg["generation"]["enabled"]:
        return search_only_result(record, decomposition, raw, candidates, evaluations, families, trace)
    trace.manifest["generation_enabled"] = True
    trace.manifest["postprocessing_stage"]="generation"
    reused=reusable_generation_successes(record["claim_id"],candidates,families,saved_generation,trace)
    before=trace.totals["calls_by_stage"].get("generation",0)
    outputs=generate_families(record["claim_id"],record["claim"],candidates,evaluations,families,objective,cfg,llm,prompts,trace,normalized_main_claim=normalized_main_claim,reused_challenges=reused)
    attempts=trace.totals["calls_by_stage"].get("generation",0)-before
    successful=sum(o.format_success for o in outputs);abstained=sum(o.generation_status=="abstained" for o in outputs)
    failed=sum(o.generation_status=="failed" for o in outputs)
    failed_ids=trace.manifest["feasibility_failed_ids"]
    if failed_ids and len(failed_ids)==len(candidates):status="failed"
    elif failed_ids:status="partial"
    elif not candidates:status="no_candidate_slots"
    elif not families:status="no_feasible_family"
    elif successful==len(outputs):status="success"
    elif abstained==len(outputs):status="all_abstained"
    elif failed==len(outputs):status="failed"
    else:status="partial"
    if decomposition["decomposition_failed_count"]:
        status="partial" if successful else "failed"
    contributions=source_counts(raw,candidates,evaluations,families,outputs,reused_family_ids=set(reused))
    trace.dump("candidate_source_metrics.json",contributions)
    result={**decomposition,"generation_enabled":True,"status":status,"feasibility_failed_ids":failed_ids,"feasibility_failed_count":len(failed_ids),"feasibility_evaluated":len(evaluations),
        "potentially_checkable_count":sum(e.potentially_checkable for e in evaluations),
        "family_count":len(families),"families_discovered":len(families),"families_attempted":attempts,"families_with_results":len(outputs),
        "generation_attempts":attempts,"generation_reused_count":len(reused),"generation_format_success":successful-len(reused),
        "generation_abstained":abstained,"generation_failed":failed,
        "challenges_format_successful":successful,"challenges_abstained":abstained,"challenges_failed":failed,
        "global_exact_duplicates":sum(bool(o.exact_duplicate_of) for o in outputs),
        "semantic_verified_count":0,"empirical_discriminability":None,"candidate_source_metrics":contributions}
    if failed_ids:
        result["failed_stage"]="feasibility"
        result["error"]="stage=feasibility: unevaluated candidates: "+",".join(failed_ids)
    elif failed:
        result["failed_stage"]="generation"
        result["error"]="stage=generation: "+str(failed)+" families failed"
    if decomposition["decomposition_failed_count"]:
        if "failed_stage" not in result:
            result["failed_stage"]="decomposition"
            result["error"]="stage=decomposition: failed nodes: "+",".join(decomposition["decomposition_failed_node_ids"])
        result["failed_stages"]=[stage for stage,present in (("decomposition",True),("feasibility",bool(failed_ids)),("generation",bool(failed))) if present]
    if status=="no_candidate_slots":result["reason"]="No explicit OPEN_SLOTS; no direct-claim fallback."
    return result


def export_safely(trace):
    try:
        summary = export_action_outcomes(trace.directory, trace=trace)
        trace.manifest.update(action_outcomes_complete=summary["reward_complete"],
                              action_outcomes_problems=summary["analysis_problems"])
        return summary
    except (ValueError, OSError, KeyError, TypeError) as exc:
        # Analysis diagnostics must not replace the original request failure.
        trace.manifest.update(action_outcomes_complete=False, action_outcomes_error=trace.scrub(str(exc)))
        trace.dump("action_outcomes_error.json", {"error":trace.scrub(str(exc)), "complete":False})
        trace.event("action_outcomes_failed", error=trace.scrub(str(exc)))
        return None


def search_only_result(record, decomposition, raw, candidates, evaluations, families, trace):
    trace.jsonl("challenges.jsonl", [])
    trace.jsonl("generation_reuse.jsonl", [])
    trace.manifest["postprocessing_stage"] = "completed"
    failed_ids = trace.manifest["feasibility_failed_ids"]
    if failed_ids or decomposition["decomposition_failed_count"]:
        status = "failed" if (candidates and len(failed_ids) == len(candidates)) else "partial"
    elif not candidates:
        status = "no_candidate_slots"
    elif not families:
        status = "no_feasible_family"
    else:
        status = "search_complete"
    contributions = source_counts(raw, candidates, evaluations, families, [])
    contributions.update(generation_enabled=False, generation_status="not_run")
    for bucket in contributions["by_source_type"].values():
        bucket["format_success"] = None
    trace.dump("candidate_source_metrics.json", contributions)
    result = {**decomposition, "status":status, "generation_enabled":False, "generation_status":"not_run",
        "feasibility_failed_ids":failed_ids, "feasibility_failed_count":len(failed_ids),
        "feasibility_evaluated":len(evaluations), "potentially_checkable_count":sum(e.potentially_checkable for e in evaluations),
        "family_count":len(families), "families_discovered":len(families),
        "families_attempted":0, "families_with_results":0, "generation_attempts":0, "generation_reused_count":0,
        "challenges_format_successful":None, "generation_format_success":None, "generation_abstained":None,
        "generation_failed":None, "challenges_abstained":None, "challenges_failed":None,
        "global_exact_duplicates":None, "semantic_verified_count":0, "empirical_discriminability":None,
        "candidate_source_metrics":contributions}
    if failed_ids:
        result.update(failed_stage="feasibility", error="Unevaluated candidates: " + ",".join(failed_ids))
    elif decomposition["decomposition_failed_count"]:
        result.update(failed_stage="decomposition", error="Failed decomposition nodes: " + ",".join(decomposition["decomposition_failed_node_ids"]))
    return result


def run_claim(claim_record, cfg, directory, seed, mock=False, client_factory=None, *, shared_initial=None):
    destination = Path(directory)
    if destination.exists() and any(destination.iterdir()):
        raise ValueError("A claim attempt must use a new/empty directory; old runs are read-only")
    record = normalize_record(claim_record)
    registry = Registry(resolve_path(cfg, cfg["registry_path"]))
    prompts = PromptLibrary(resolve_path(cfg, cfg["prompts_path"]))
    validate_assets(cfg, registry, prompts)
    # Reject corrupt/mismatched shared state before creating an attempt or client.
    saved = verify_shared_state(shared_initial, record, cfg, registry, prompts, mock) if shared_initial is not None else None
    trace = TraceRecorder(directory, record, cfg, seed, registry, prompts, mock)
    llm = client_factory(cfg, trace, mock) if client_factory else LLMClient(cfg, trace, mock)
    graph, rng, stage = GraphStore(), random.Random(seed), "initialization"
    try:
        if saved is None:
            build_initial_state(record, graph, cfg, llm, prompts, trace)
        else:
            graph = GraphStore.from_snapshot(saved["graph"])
            trace.set_prediction(saved["objective"])
            trace.manifest.update(shared_initial_hash=saved["state_hash"], shared_initial_source=saved["source_run"],
                                  shared_initial_totals=saved["initial_usage"])
            trace.event("shared_initial_reused", state_hash=saved["state_hash"], charged_new_call=False)
            trace.dump("initialization_shared.json", saved)
        stage = "search"
        state, stop = search_claim(record["claim"], graph, cfg, registry, llm, prompts, trace, rng)
        trace.manifest.update(search_metrics(graph, state, cfg), family_count=None, generation_attempts=0,
                              generation_enabled=cfg["generation"]["enabled"], search_stop_reason=stop)
        trace.dump("run_manifest.json", trace.manifest)
        if stop == "call_budget_exhausted":
            raise BudgetExhausted("decomposition" if state["action_history"] and state["action_history"][-1].get("outcome_incomplete") else "expansion", cfg["limits"]["max_logical_calls_per_claim"])
        stage = "postprocessing"
        result = postprocess(record, graph, cfg, llm, prompts, trace)
        metrics = search_metrics(graph, state, cfg)
        metrics.update(result)
        trace.dump("metrics.json", metrics)
        trace.finish(**metrics, completed_steps=state["step"], search_stop_reason=stop)
    except KeyboardInterrupt:
        trace.dump("graph_at_failure.json", graph.snapshot())
        trace.finish("interrupted", failed_stage=stage, error="Interrupted; original attempt retained")
        raise
    except Exception as exc:
        error = trace.scrub("{}: {}".format(type(exc).__name__, exc))
        trace.dump("graph_at_failure.json", graph.snapshot())
        trace.event("pipeline_failed", stage=stage, error=error)
        failed_stage = (exc.stage if isinstance(exc, BudgetExhausted) else "decomposition" if isinstance(exc, InitialDecompositionError)
                        else trace.manifest.get("postprocessing_stage", stage) if stage == "postprocessing" else stage)
        extra = {"budget_exhausted_stage":failed_stage} if isinstance(exc, BudgetExhausted) else {}
        trace.finish("budget_exhausted" if isinstance(exc, BudgetExhausted) else "initialization_error" if isinstance(exc, InitializationError) else "failed",
                     failed_stage=failed_stage, error=error, **decomposition_metrics(graph), **extra)
    finally:
        if (trace.directory / "graph_final.json").exists() or trace.manifest.get("status") == "interrupted":
            if not (trace.directory / "action_outcomes.jsonl").exists():
                export_safely(trace)
            path = trace.directory / "action_outcomes_summary.json"
            if path.exists():
                summary = read_json(path)
                summary.update(end_to_end_actual_cost=cost_view(trace.totals), end_to_end_logical_cost=cost_view(trace.logical_totals()))
                trace.dump("action_outcomes_summary.json", summary)
            trace.dump("run_manifest.json", trace.manifest)
    return trace.manifest
