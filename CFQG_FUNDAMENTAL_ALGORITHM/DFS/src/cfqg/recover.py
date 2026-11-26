import random
from pathlib import Path
from .config import config_hash,resolve_path,validate_assets
from .schema import plain
from .graph_store import GraphStore
from .prompts import PromptLibrary
from .registry import Registry
from .logging import TraceRecorder,add_totals
from .llm_client import LLMClient,BudgetExhausted
from .pipeline import postprocess,export_safely
from .dataset import normalize_record
from .candidate_pool import exact_evaluation_pool
from .feasibility import validate_saved_result
from .report import read_jsonl_if_exists
from .replay import require_current,nested_tuple
from .utils import read_json,core_code_digest
from .metrics import search_metrics
from .analysis_compatibility import compatible_core


def finish_saved_graph(directory,cfg,output,mock,state,require_failure):
    directory,output=Path(directory).resolve(),Path(output).resolve()
    original=read_json(directory/"run_manifest.json");require_current(original)
    if bool(original["mock"])!=bool(mock) or config_hash(cfg)!=original["config_hash"]:raise ValueError("Recovery requires original effective config/mode")
    registry=Registry(resolve_path(cfg,cfg["registry_path"]));prompts=PromptLibrary(resolve_path(cfg,cfg["prompts_path"]));validate_assets(cfg,registry,prompts)
    if registry.hash!=original["registry_hash"] or prompts.versions!=original["prompt_versions"]:raise ValueError("Recovery assets changed")
    incomplete_generation=(original["status"]=="partial" and (original.get("generation_abstained") or 0)>0
                           and not original.get("decomposition_failed_count",0))
    if require_failure and (original["status"] not in {"failed","partial","budget_exhausted"} or
            (original.get("failed_stage") not in {"feasibility","family","generation"} and not incomplete_generation)):
        raise ValueError("Recovery applies to failed/partial postprocessing")
    if not compatible_core(original.get("core_code_digest")):raise ValueError("Recovery core source digest changed")
    graph=GraphStore.from_snapshot(state["graph"])
    candidates=graph.candidates(cfg["candidates"])
    if cfg["candidates"]["exact_evaluation_dedup"]:candidates=exact_evaluation_pool(candidates)
    validated={}
    if require_failure:
        if plain(candidates)!=read_jsonl_if_exists(directory/"candidates.jsonl"):raise ValueError("Saved candidate pool mismatch")
        ids={c.id for c in candidates}
        for raw in read_jsonl_if_exists(directory/"feasibility.jsonl"):
            item=validate_saved_result(raw)
            if item.candidate_id not in ids:raise ValueError("Unknown recovered candidate")
            validated[item.candidate_id]=raw
    saved_generation=None
    if require_failure and (directory/"families.json").exists():
        saved_generation={"source_run":str(directory),"families":read_json(directory/"families.json"),
            "candidates":read_jsonl_if_exists(directory/"candidates.jsonl"),
            "challenges":read_jsonl_if_exists(directory/"challenges.jsonl")}
    record={"claim_id":original["claim_id"],"claim":original["original_claim"]}
    trace=TraceRecorder(output,record,cfg,original["seed"],registry,prompts,mock);trace.set_prediction(original["predicted_objective"])
    for key in ("shared_initial_hash","shared_initial_source","shared_initial_totals"):
        if key in original:trace.manifest[key]=original[key]
    trace.manifest["reused_search_actual_totals"]=state["cumulative_totals"]
    trace.recovered_evaluations=validated
    if require_failure and not original.get("feasibility_failed_ids") and (directory/"family_state.json").exists():
        trace.recovered_family_state=read_json(directory/"family_state.json")
    trace.manifest.update(source_run=str(directory),new_search_calls=0,historical_search_totals=state["cumulative_totals"],
        historical_logical_search_totals=state.get("logical_cumulative_totals",state["cumulative_totals"]),
        historical_lineage_totals=add_totals(original.get("historical_lineage_totals"),original["totals"]),
        cost_note="totals are new calls; historical_lineage_totals includes source calls. historical_search_totals is overlapping, not additive.")
    trace.manifest.update(search_metrics(graph,state,cfg))
    trace.dump("run_manifest.json",trace.manifest)
    trace.dump("reused_search_state.json",state)
    trace.dump("graph_final.json",state)
    try:
        result=postprocess(record,graph,cfg,LLMClient(cfg,trace,mock),prompts,trace,saved_generation=saved_generation)
        trace.finish(**result,completed_steps=state["step"])
    except Exception as exc:
        trace.dump("graph_final.json",state);trace.finish("budget_exhausted" if isinstance(exc,BudgetExhausted) else "failed",failed_stage=trace.manifest.get("postprocessing_stage","postprocessing"),error=trace.scrub("{}: {}".format(type(exc).__name__,exc)))
    export_safely(trace)
    trace.dump("run_manifest.json",trace.manifest)
    return trace.manifest


def recover_postprocess(directory,cfg,output,mock=False):
    directory,output=Path(directory).resolve(),Path(output).resolve()
    if directory==output or (output.exists() and any(output.iterdir())):raise ValueError("Recovery output must be separate/new")
    require_current(read_json(directory/"run_manifest.json"))
    return finish_saved_graph(directory,cfg,output,mock,read_json(directory/"graph_final.json"),True)
