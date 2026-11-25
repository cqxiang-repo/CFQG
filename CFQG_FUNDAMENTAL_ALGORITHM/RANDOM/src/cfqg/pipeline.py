import random
from pathlib import Path
from .config import resolve_path,validate_assets
from .dataset import normalize_record
from .families import incremental_cluster
from .feasibility import evaluate_in_batches
from .generate import generate_families,reusable_generation_successes
from .graph_store import GraphStore
from .initialize import initialize_claim
from .llm_client import LLMClient
from .logging import TraceRecorder
from .prompts import PromptLibrary
from .registry import Registry
from .search import search_claim
from .candidate_pool import exact_evaluation_pool
from .metrics import search_metrics,decomposition_metrics
from .source_metrics import source_counts
from .parsers import InitializationError
from .objectives import require_prediction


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
    trace.manifest["family_count"]=len(families)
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
    result={**decomposition,"status":status,"feasibility_failed_ids":failed_ids,"feasibility_failed_count":len(failed_ids),"feasibility_evaluated":len(evaluations),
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


def run_claim(claim_record,cfg,directory,seed,mock=False,client_factory=None):
    destination=Path(directory)
    if destination.exists() and any(destination.iterdir()):raise ValueError("A claim attempt must use a new/empty directory; old runs are read-only")
    record=normalize_record(claim_record)
    registry=Registry(resolve_path(cfg,cfg["registry_path"]));prompts=PromptLibrary(resolve_path(cfg,cfg["prompts_path"]))
    validate_assets(cfg,registry,prompts)
    trace=TraceRecorder(directory,record,cfg,seed,registry,prompts,mock)
    llm=client_factory(cfg,trace,mock) if client_factory else LLMClient(cfg,trace,mock)
    graph=GraphStore();rng=random.Random(seed);stage="initialization"
    try:
        initialize_claim(record,graph,llm,prompts,trace)
        stage="search";state,stop=search_claim(record["claim"],graph,cfg,registry,llm,prompts,trace,rng)
        trace.manifest.update(search_metrics(graph,state,cfg),family_count=None,generation_attempts=0,
                              generation_format_success=0,generation_abstained=0,generation_failed=0)
        trace.dump("run_manifest.json",trace.manifest)
        stage="postprocessing";result=postprocess(record,graph,cfg,llm,prompts,trace)
        metrics=search_metrics(graph,state,cfg);metrics.update(result);trace.dump("metrics.json",metrics)
        trace.finish(**metrics,completed_steps=state["step"],search_stop_reason=stop)
    except KeyboardInterrupt:
        trace.dump("graph_at_failure.json",graph.snapshot());trace.finish("interrupted",failed_stage=stage,error="Interrupted; original attempt retained");raise
    except Exception as exc:
        error=trace.scrub("{}: {}".format(type(exc).__name__,exc));trace.dump("graph_at_failure.json",graph.snapshot())
        trace.event("pipeline_failed",stage=stage,error=error)
        trace.finish("initialization_error" if isinstance(exc,InitializationError) else "failed",failed_stage=trace.manifest.get("postprocessing_stage",stage) if stage=="postprocessing" else stage,error=error)
    return trace.manifest
