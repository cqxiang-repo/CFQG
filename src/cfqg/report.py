import csv
import json
from pathlib import Path
from .schema import PROTOCOL_VERSION,CONTRACT_REVISION
from .utils import read_json,write_json,write_jsonl
from .logging import add_totals


def read_jsonl_if_exists(path):
    path=Path(path)
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()] if path.exists() else []


def write_batch_reports(directory,entries,mock=False):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    metrics=("initial_nodes","atomic_attempts","accepted_nodes","slots_raw","slots_unique","feasibility_evaluated",
        "potentially_checkable_count","family_count","generation_attempts","generation_format_success","generation_abstained","generation_failed","global_exact_duplicates")
    summary={"protocol_version":PROTOCOL_VERSION,"contract_revision":CONTRACT_REVISION,"mock":mock,
             "claims_processed":len(entries),"statuses":{},"by_predicted_objective":{},"latest_attempt_totals":{},
             "semantic_verified_count":0,"empirical_discriminability":None,"incomplete_metric_claims":[],
             "metric_aggregation":"Sums of known measurements only; null metrics in failed stages are unavailable, not zero discoveries."}
    rows=[];lines=["# CFQG V3 results","","Synthetic software fixtures only." if mock else "Real API outputs; semantic/empirical quality not established.",""]
    gold_total=gold_correct=0
    for entry in entries:
        manifest=entry["manifest"]
        if manifest.get("protocol_version")!=PROTOCOL_VERSION or manifest.get("contract_revision")!=CONTRACT_REVISION:
            raise ValueError("Do not rewrite legacy reports with the V3 contract")
        status=manifest["status"];summary["statuses"][status]=summary["statuses"].get(status,0)+1
        objective=manifest.get("predicted_objective") or "pending"
        bucket=summary["by_predicted_objective"].setdefault(objective,{key:0 for key in metrics})
        for key in metrics:bucket[key]+=manifest.get(key) or 0
        if status in {"failed","partial","interrupted","initialization_error"}:
            missing=[key for key in metrics if manifest.get(key) is None]
            summary["incomplete_metric_claims"].append({"claim_id":manifest["claim_id"],"unavailable_metrics":missing})
        gold=manifest.get("gold_objective")
        if gold is not None and objective!="pending":gold_total+=1;gold_correct+=gold==objective
        summary["latest_attempt_totals"]=add_totals(summary["latest_attempt_totals"],manifest.get("totals",{}))
        attempt=directory/entry["attempt_path"]
        for output in read_jsonl_if_exists(attempt/"challenges.jsonl"):
            rows.append({"claim_id":manifest["claim_id"],"claim":manifest["original_claim"],"predicted_objective":objective,
                         "gold_objective":gold,"attempt_path":entry["attempt_path"],**output})
        lines.extend(["## "+manifest["claim_id"],"",manifest["original_claim"],"",
            "Prediction: {}; status: {}".format(objective,status),
            "Families: {}; generation attempts/success/abstained/failed: {}/{}/{}/{}".format(
                manifest.get("family_count",0),manifest.get("generation_attempts",0),manifest.get("generation_format_success",0),
                manifest.get("generation_abstained",0),manifest.get("generation_failed",0)),""])
        if manifest.get("error"):lines.extend([manifest["error"],""])
        for output in read_jsonl_if_exists(attempt/"challenges.jsonl"):
            lines.extend(["- {} / {}: {}".format(output["family_id"],output["representative_candidate_id"],output["generation_status"]),
                          "- Premise: "+output["false_premise"],"- Question: "+output["question"],
                          "- Verifier confirmation required; semantic quality not assessed.",""])
    for key in metrics:summary[key]=sum(m.get(key,0) for m in summary["by_predicted_objective"].values())
    summary.update(objective_gold_evaluated=gold_total,objective_gold_correct=gold_correct,
                   objective_gold_accuracy=gold_correct/gold_total if gold_total else None)
    summary["interpretation"]="Gold is evaluation-only. Conditional checkability, family count and English format success do not establish semantic correctness or discrimination."
    write_jsonl(directory/"all_challenges.jsonl",rows);write_json(directory/"summary.json",summary)
    columns=["claim_id","claim","predicted_objective","gold_objective","family_id","representative_candidate_id","generation_status","false_premise","question","reason","error","call_id","format_success","requires_verifier_confirmation","exact_duplicate_of","warnings","semantic_status","attempt_path"]
    with (directory/"results.csv").open("w",newline="",encoding="utf-8-sig") as stream:
        writer=csv.DictWriter(stream,fieldnames=columns,extrasaction="ignore");writer.writeheader()
        for row in rows:
            row={k:json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in row.items()}
            writer.writerow({k:"'"+v if isinstance(v,str) and v.startswith(("=","+","-","@")) else v for k,v in row.items()})
    (directory/"report.md").write_text("\n".join(lines),encoding="utf-8")
    return summary
