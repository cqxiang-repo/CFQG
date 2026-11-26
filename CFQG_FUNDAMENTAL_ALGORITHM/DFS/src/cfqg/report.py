import csv
import json
from pathlib import Path
from .schema import PROTOCOL_VERSION,CONTRACT_REVISION
from .utils import read_json,write_json,write_jsonl
from .logging import add_totals
from .metrics import retryable_claim, technical_integrity
from .analysis_compatibility import ANALYSIS_REVISION


def read_jsonl_if_exists(path):
    path=Path(path)
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()] if path.exists() else []


def write_batch_reports(directory,entries,mock=False,history=None):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    history=history or []
    metrics=("format_repair_attempted_count","format_repair_accepted_count","format_repair_rejected_count","initial_nodes","atomic_attempts","accepted_nodes","slots_raw","slots_unique","feasibility_evaluated","feasibility_failed_count",
        "potentially_checkable_count","family_count","generation_attempts","generation_format_success","generation_reused_count","challenges_format_successful","generation_abstained","generation_failed","global_exact_duplicates")
    summary={"protocol_version":PROTOCOL_VERSION,"contract_revision":CONTRACT_REVISION,"mock":mock,
             "claims_processed":len(entries),"statuses":{},"by_predicted_objective":{},"latest_attempt_totals":{},
             "semantic_verified_count":0,"empirical_discriminability":None,"incomplete_metric_claims":[],
             "metric_coverage":{key:0 for key in metrics}, "generation_not_run_claims":0,
             "metric_aggregation":"Sums of known measurements only; null metrics in failed stages are unavailable, not zero discoveries."}
    action_rows=[];curve_rows=[];logical_totals={}
    summary["analysis_revision"]=ANALYSIS_REVISION
    summary["retryable_claim_ids"]=[]
    summary["historical_attempt_statuses"]={}
    summary["first_attempt_statuses"]={}
    summary["historical_attempts"]=[]
    for old in history:
        m=old["manifest"]
        state=m["status"]
        summary["historical_attempt_statuses"][state]=summary["historical_attempt_statuses"].get(state,0)+1
        summary["historical_attempts"].append({"claim_id":m["claim_id"],"status":state,"attempt_path":old["attempt_path"],"totals":m.get("totals",{}),"technical_complete":technical_integrity(m)["technical_complete"] if m.get("generation_enabled") is False else None})
    first_seen=set()
    for old in history+entries:
        m=old["manifest"]
        if m["claim_id"] not in first_seen:
            first_seen.add(m["claim_id"])
            summary["first_attempt_statuses"][m["status"]]=summary["first_attempt_statuses"].get(m["status"],0)+1
    rows=[];lines=["# CFQG results","","Synthetic software fixtures only." if mock else "Real API outputs; semantic/empirical quality not established.",""]
    for entry in entries:
        manifest=entry["manifest"]
        if retryable_claim(manifest):summary["retryable_claim_ids"].append(manifest["claim_id"])
        if manifest.get("protocol_version")!=PROTOCOL_VERSION or manifest.get("contract_revision")!=CONTRACT_REVISION:
            raise ValueError("Do not rewrite legacy reports with the current contract")
        status=manifest["status"];summary["statuses"][status]=summary["statuses"].get(status,0)+1
        objective=manifest.get("predicted_objective") or "pending"
        bucket=summary["by_predicted_objective"].setdefault(objective,{key:None for key in metrics})
        for key in metrics:
            value=manifest.get(key)
            if value is not None:
                bucket[key]=(bucket[key] or 0)+value
                summary["metric_coverage"][key]+=1
        summary["generation_not_run_claims"]+=int(manifest.get("generation_enabled") is False)
        if status in {"failed","partial","interrupted","initialization_error","budget_exhausted"}:
            missing=[key for key in metrics if manifest.get(key) is None]
            summary["incomplete_metric_claims"].append({"claim_id":manifest["claim_id"],"unavailable_metrics":missing})
        summary["latest_attempt_totals"]=add_totals(summary["latest_attempt_totals"],manifest.get("totals",{}))
        attempt=directory/entry["attempt_path"]
        action_rows.extend({**row,"attempt_path":entry["attempt_path"]} for row in read_jsonl_if_exists(attempt/"action_outcomes.jsonl"))
        curve_rows.extend({**row,"attempt_path":entry["attempt_path"]} for row in read_jsonl_if_exists(attempt/"search_curve.jsonl"))
        logical_totals=add_totals(logical_totals,manifest.get("logical_totals",manifest.get("totals",{})))
        if manifest.get("generation_enabled") is False:
            lines.extend(["Search-only: Generation was not run; quality metrics are unavailable.",
                          "Observed families: {}; outcome attribution complete: {}".format(manifest.get("family_count"),manifest.get("action_outcomes_complete")),
                          "Technical completeness: {}; retry eligible: {}; reasons: {}".format(technical_integrity(manifest)["technical_complete"],retryable_claim(manifest),technical_integrity(manifest)["technical_failure_reasons"]),""])
        for output in read_jsonl_if_exists(attempt/"challenges.jsonl"):
            rows.append({"claim_id":manifest["claim_id"],"claim":manifest["original_claim"],"predicted_objective":objective,
                         "attempt_path":entry["attempt_path"],**output})
        lines.extend(["## "+manifest["claim_id"],"",manifest["original_claim"],"",
            "Prediction: {}; status: {}".format(objective,status),
            "Families: {}; generation attempts/success/abstained/failed: {}/{}/{}/{}".format(
                manifest.get("family_count",0),manifest.get("generation_attempts",0),manifest.get("generation_format_success",0),
                manifest.get("generation_abstained",0),manifest.get("generation_failed",0)),""])
        lines.extend(["Reused successful generations: {} (no new call).".format(manifest.get("generation_reused_count",0)),""])
        call_totals=manifest.get("totals",{})
        lines.extend(["Request failures: {}; Parser rejections: {}; terminal-tag repairs attempted/accepted/rejected: {}/{}/{}".format(
            call_totals.get("failed_calls",0),call_totals.get("parser_failed_calls",0),manifest.get("format_repair_attempted_count",0),
            manifest.get("format_repair_accepted_count",0),manifest.get("format_repair_rejected_count",0)),""])
        if manifest.get("error"):lines.extend([manifest["error"],""])
        for output in read_jsonl_if_exists(attempt/"challenges.jsonl"):
            lines.extend(["- {} / {}: {}".format(output["family_id"],output["selected_candidate_id"],output["generation_status"]),
                          "- Template: "+output["template"],"- B fill rule: "+output["verifier_fill_rule"],
                          "- Illustrative example (unverified): "+output["illustrative_example"],
                          "- Verifier confirmation required; semantic quality not assessed.",""])
    for key in metrics:summary[key]=sum(m.get(key) or 0 for m in summary["by_predicted_objective"].values()) if summary["metric_coverage"][key] else None
    summary["request_failed_calls"]=summary["latest_attempt_totals"].get("failed_calls",0)
    summary["parser_failed_calls"]=summary["latest_attempt_totals"].get("parser_failed_calls",0)
    summary["reasoning_tokens_not_reported_calls"]=summary["latest_attempt_totals"].get("reasoning_tokens_not_reported_calls",0)
    summary["interpretation"]="Checkability and format success do not establish semantic quality or discrimination. B must fill the template; examples are unverified illustrations."
    summary["latest_attempt_logical_totals"]=logical_totals
    summary["cost_semantics"]="latest_attempt_totals are new actual calls; logical totals include reused shared initialization per trajectory, and must not be summed as actual spend."
    write_jsonl(directory/"all_action_outcomes.jsonl",action_rows)
    write_jsonl(directory/"all_search_curves.jsonl",curve_rows)
    write_jsonl(directory/"all_challenges.jsonl",rows);write_json(directory/"summary.json",summary)
    columns=["claim_id","claim","predicted_objective","family_id","selected_candidate_id","generation_status","template","verifier_fill_rule","illustrative_example","reason","error","call_id","format_success","requires_verifier_confirmation","exact_duplicate_of","warnings","semantic_status","attempt_path"]
    with (directory/"results.csv").open("w",newline="",encoding="utf-8-sig") as stream:
        writer=csv.DictWriter(stream,fieldnames=columns,extrasaction="ignore");writer.writeheader()
        for row in rows:
            row={k:json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in row.items()}
            writer.writerow({k:"'"+v if isinstance(v,str) and v.startswith(("=","+","-","@")) else v for k,v in row.items()})
    (directory/"report.md").write_text("\n".join(lines),encoding="utf-8")
    return summary
