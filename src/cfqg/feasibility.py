from dataclasses import asdict

from .config import api_settings, resolve_path
from .graph_store import path_text
from .llm_client import LLMError
from .parsers import ParseError, normalize_candidate_tags, parse_feasibility
from .schema import FeasibilityResult, CONTRACT_REVISION
from .utils import digest, read_json, write_json
from .target_context import candidate_context, json_context


class FeasibilityError(RuntimeError):
    pass


def validate_saved_result(data, objective, v2):
    labels=("relevance","accessibility","false_premise","valid","generic_only","conditional")
    if not all(type(data.get(k,False)) is bool for k in labels):
        raise ValueError("invalid cached boolean")
    if not all(isinstance(data.get(k),str) and data[k].strip() for k in ("checkable_aspect","reason")):
        raise ValueError("invalid cached aspect/reason")
    if data["valid"] != (data["relevance"] and data["accessibility"] and data["false_premise"] and not data.get("generic_only",False)):
        raise ValueError("invalid cached valid aggregation")
    if data.get("objective","identity") != objective:
        raise ValueError("cached objective mismatch")
    if v2:
        if not all(key in data for key in (*labels,"objective")):
            raise ValueError("incomplete cached v2 labels")
        for key in ("target","claim_scope","construction_basis"):
            if not isinstance(data.get(key),str) or not data[key].strip():
                raise ValueError("missing cached target contract:"+key)
        conditions=data.get("applicability_conditions")
        if not isinstance(conditions,list) or not all(isinstance(x,str) and x.strip() for x in conditions) or (data["valid"] and not conditions):
            raise ValueError("invalid cached conditions")
        if data.get("conditional") != bool(conditions):
            raise ValueError("invalid cached conditional flag")
        if data.get("reference_status") not in {"asserted_in_claim","hypothetical","conditional","generic_commonsense","unconfirmed"}:
            raise ValueError("invalid cached reference status")
        for key in ("potentially_checkable", "conditionally_valid"):
            if type(data.get(key)) is not bool:
                raise ValueError("missing scoped-contract checkability label")
        if data.get("valid_definition") != "compatibility_alias_for_potentially_checkable":
            raise ValueError("invalid cached checkability definition")
        if data["potentially_checkable"] != data["valid"]:
            raise ValueError("valid must remain a checkability-only alias")
        if data.get("potentially_discriminative") is not None or data.get("empirically_discriminative") is not None:
            raise ValueError("Inference/cache cannot certify discriminability; independent evidence is required")
    return FeasibilityResult(**data)


def evaluate_in_batches(claim, candidates, cfg, llm, prompts, trace, objective="identity"):
    v2 = cfg.get("protocol_version") == "objective_v2"
    results, pending, errors = {}, [], []
    cache_dir = resolve_path(cfg, cfg["feasibility"]["cache_path"])
    use_cache = cfg["feasibility"]["use_cache"]
    keys = {}
    for candidate in candidates:
        key = digest({"namespace":"feasibility_scoped_v3" if v2 else "legacy_v1", "contract_revision":CONTRACT_REVISION, "objective":objective,
                      "candidate_context":candidate_context(candidate), "claim": claim, "text": candidate.text, "path": candidate.discovery_path,
                      "prompt_version": prompts.versions["feasibility"], "model": cfg["model"]["feasibility"],
                      "temperature": cfg["llm_sampling"]["feasibility_temperature"],
                      "max_output_tokens": cfg["llm_sampling"]["max_output_tokens"]["feasibility"],
                      "send_temperature": cfg["api"]["send_temperature"], "token_limit_field": cfg["api"]["token_limit_field"],
                      "extra_body": cfg["api"]["extra_body"], "endpoint": api_settings(cfg, False)["base_url"], "mock": llm.mock})
        keys[candidate.id] = key
        path = cache_dir / (key + ".json")
        recovered = getattr(trace,"recovered_evaluations",{}).get(candidate.id)
        if recovered is not None:
            results[candidate.id] = validate_saved_result(dict(recovered),objective,v2)
            if v2 and (candidate.epistemic_status != "asserted" or candidate.source_origin.get("claim_asserted_source") is not True) and results[candidate.id].reference_status == "asserted_in_claim":
                raise ValueError("Recovered hypothetical source has asserted reference")
            trace.event("feasibility_recovery_reused",candidate_id=candidate.id,source_run=trace.manifest["source_run"],charged_new_call=False)
            continue
        if use_cache and path.exists():
            try:
                cached = read_json(path)
                data = cached["result"]
                data["candidate_id"] = candidate.id
                saved_result = validate_saved_result(data,objective,v2)
                if v2 and (candidate.epistemic_status != "asserted" or candidate.source_origin.get("claim_asserted_source") is not True) and saved_result.reference_status == "asserted_in_claim":
                    raise ValueError("Cached hypothetical source has asserted reference")
                results[candidate.id] = saved_result
                trace.event("feasibility_cache_hit", candidate_id=candidate.id, cache_key=key,
                            original_call=cached.get("source_call"), original_run=cached.get("source_run"), charged_new_call=False)
                continue
            except (ValueError, KeyError, TypeError, OSError) as exc:
                trace.event("feasibility_cache_ignored", candidate_id=candidate.id, error=str(exc))
        pending.append(candidate)
    batch_size = cfg["feasibility"]["batch_size"]
    for start in range(0, len(pending), batch_size):
        batch = pending[start:start + batch_size]
        ids = [c.id for c in batch]
        blocks = "\n".join(f"[{c.id}]\ncandidate: {c.text}\npath: {path_text(c.discovery_path)}\n[/{c.id}]" for c in batch)
        if v2:
            blocks = "\n".join(f"[{c.id}]\ncandidate: {c.text}\ncontext: {json_context(candidate_context(c))}\n[/{c.id}]" for c in batch)
        system, user = prompts.render("feasibility", original_claim=claim, candidate_blocks=blocks, verification_objective=objective)
        response = None
        try:
            response = llm.call("feasibility", system, user)
            _, corrections = normalize_candidate_tags(response.text)
            if corrections:
                trace.event("response_format_normalized", stage="feasibility", call_id=response.call_id,
                            corrections=corrections, raw_response_preserved=True)
            batch_results = parse_feasibility(response.text, ids, objective=objective, strict=v2)
            if v2:
                by_id={c.id:c for c in batch}
                for item in batch_results:
                    if (by_id[item.candidate_id].epistemic_status != "asserted" or by_id[item.candidate_id].source_origin.get("claim_asserted_source") is not True) and item.reference_status == "asserted_in_claim":
                        raise ParseError("Non-claim source cannot be promoted to asserted_in_claim")
            for evaluation in batch_results:
                results[evaluation.candidate_id] = evaluation
                if use_cache:
                    write_json(cache_dir / (keys[evaluation.candidate_id] + ".json"), trace.scrub({"result": asdict(evaluation), "source_call": response.call_id, "source_run": str(trace.directory)}))
            trace.event("feasibility_batch_completed", candidate_ids=ids, call_id=response.call_id, results=batch_results)
        except (LLMError, ParseError) as exc:
            failure = {"candidate_ids": ids, "error": str(exc), "call_id": response.call_id if response else getattr(exc, "call_id", None)}
            errors.append(failure)
            trace.event("feasibility_batch_failed", **failure)
    ordered = [results[c.id] for c in candidates if c.id in results]
    trace.jsonl("feasibility.jsonl", ordered)
    trace.jsonl("feasibility_errors.jsonl", errors)
    if errors:
        first = errors[0]
        raise FeasibilityError(f"{len(errors)} feasibility batches failed; first error in {first['call_id']} "
                               f"({','.join(first['candidate_ids'])}): {first['error']}. See feasibility_errors.jsonl and calls/. "
                               "Clustering was not run on a partial subset.")
    return ordered
