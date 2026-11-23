import random

from .allocate import allocate_k
from .config import resolve_path, validate_assets
from .families import global_cluster
from .feasibility import evaluate_in_batches
from .generate import generate_tasks
from .graph_store import GraphStore
from .initialize import initialize_claim
from .llm_client import LLMClient
from .logging import TraceRecorder
from .prompts import PromptLibrary
from .registry import Registry
from .search import search_claim
from .objectives import resolve_objective
from .schema import VerificationTarget
from .candidate_pool import exact_evaluation_pool


def postprocess(claim_record, graph, cfg, llm, prompts, trace, rng):
    objective, _ = resolve_objective(claim_record,cfg)
    candidates = graph.candidates(cfg["candidates"])
    trace.jsonl("candidates_all.jsonl", candidates)
    raw_candidate_count = len(candidates)
    if cfg["candidates"].get("exact_evaluation_dedup"):
        candidates = exact_evaluation_pool(candidates)
    trace.jsonl("candidates.jsonl", candidates)
    evaluations = evaluate_in_batches(claim_record["claim"], candidates, cfg, llm, prompts, trace, objective)
    targets = [VerificationTarget(id="T_"+c.id, target=e.target or e.checkable_aspect, objective=objective,
        source_candidate_ids=c.source_candidate_ids or [c.id], source_path=c.discovery_path, claim_scope=e.claim_scope or claim_record["claim"],
        applicability_conditions=e.applicability_conditions, reference_status=e.reference_status, valid=e.valid,
        construction_basis=e.construction_basis, epistemic_status=c.epistemic_status, modality=c.modality, provenance=c.provenance)
        for c,e in zip(candidates,evaluations)]
    trace.jsonl("verification_targets.jsonl",targets)
    families = global_cluster(claim_record["claim"], candidates, evaluations, cfg, llm, prompts, trace, objective)
    tasks = allocate_k(families, candidates, cfg["generation"]["target_k"], rng, cfg["generation"].get("allocation_mode","fill_k"))
    trace.dump("allocations.json", tasks)
    trace.event("allocation_completed", tasks=tasks, rng_state=rng.getstate())
    challenges = generate_tasks(claim_record["claim_id"], claim_record["claim"], tasks, candidates, evaluations, families, cfg, llm, prompts, trace)
    if not tasks:
        trace.jsonl("challenges.jsonl", [])
    succeeded = sum(c.generation_status == "success" for c in challenges)
    status = "no_feasible_family" if not families else "success" if succeeded == len(tasks) else "partial" if succeeded else "failed"
    return {"status": status, "candidate_count": len(candidates), "raw_candidate_count":raw_candidate_count,
            "duplicate_candidate_count":raw_candidate_count-len(candidates), "valid_candidate_count": sum(e.valid for e in evaluations),
            "family_count": len(families), "planned_challenges": len(tasks), "successful_challenges": succeeded,
            "failed_challenges": len(tasks) - succeeded, "verification_objective":objective,
            "valid_target_count":sum(e.valid for e in evaluations), "unique_family_count":len(families),
            "unique_target_count":len({t["candidate_id"] for t in tasks}),
            "reused_candidate_count":len(tasks)-len({t["candidate_id"] for t in tasks}),
            "semantic_verified_challenges":sum(c.semantic_quality_status == "verified" for c in challenges),
            "success_definition":"format_success_only; conditional targets and semantic quality require independent verification"}


def run_claim(claim_record, cfg, directory, seed, mock=False, client_factory=None):
    registry = Registry(resolve_path(cfg, cfg["registry_path"]))
    prompts = PromptLibrary(resolve_path(cfg, cfg["prompts_path"]))
    validate_assets(cfg,registry,prompts)
    trace = TraceRecorder(directory, claim_record, cfg, seed, registry, prompts, mock)
    llm = client_factory(cfg, trace, mock) if client_factory else LLMClient(cfg, trace, mock)
    graph, rng = GraphStore(), random.Random(seed)
    stage = "initialization"
    try:
        initialize_claim(claim_record["claim"], graph, llm, prompts, trace)
        stage = "search"
        state, stop_reason = search_claim(claim_record["claim"], graph, cfg, registry, llm, prompts, trace, rng)
        stage = "postprocessing"
        result = postprocess(claim_record, graph, cfg, llm, prompts, trace, rng)
        metrics={**state["metrics"],"valid_target":result["valid_target_count"],"unique_family":result["unique_family_count"],
                 "total_run_cost":trace.totals,
                 "cost_note":"cost is initialization+search at final prefix; total_run_cost also includes postprocessing. Do not sum these overlapping totals."}
        trace.dump("metrics.json",metrics)
        result.update(completed_steps=state["step"], search_stop_reason=stop_reason, search_metrics=state["metrics"])
        result["decomposition_failures"] = sum(n.decomposition_status == "failed" for n in graph.nodes.values())
        trace.finish(**result)
    except KeyboardInterrupt:
        trace.dump("graph_at_failure.json", graph.snapshot())
        trace.finish("interrupted", failed_stage=stage, error="Interrupted by user; resume preserves this attempt")
        raise
    except Exception as exc:
        error = trace.scrub(f"{type(exc).__name__}: {exc}")
        trace.event("pipeline_failed", stage=stage, error=error)
        trace.dump("graph_at_failure.json", graph.snapshot())
        trace.finish("failed", failed_stage=stage, error=error)
    return trace.manifest
