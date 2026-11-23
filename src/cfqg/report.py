import csv
import json
from pathlib import Path

from .utils import write_json, write_jsonl


def read_jsonl_if_exists(path):
    path = Path(path)
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()] if path.exists() else []


def write_batch_reports(directory, entries, mock=False):
    directory = Path(directory)
    rows, challenges = [], []
    for entry in entries:
        manifest = entry["manifest"]
        attempt_dir = directory / entry["attempt_path"]
        candidate_index = {c["id"]: c for c in read_jsonl_if_exists(attempt_dir / "candidates.jsonl")}
        evaluation_index = {e["candidate_id"]: e for e in read_jsonl_if_exists(attempt_dir / "feasibility.jsonl")}
        for challenge in read_jsonl_if_exists(attempt_dir / "challenges.jsonl"):
            candidate = candidate_index.get(challenge["candidate_id"], {})
            evaluation = evaluation_index.get(challenge["candidate_id"], {})
            row = {"verification_objective":manifest.get("verification_objective","identity"),
                   "protocol_version":manifest.get("protocol_version","legacy_v1"),
                   "claim_id": manifest["claim_id"], "claim": manifest["original_claim"], "mock": mock,
                   "family_id": challenge["family_id"], "candidate_id": challenge["candidate_id"],
                   "candidate": candidate.get("text", ""),
                   "source_type":candidate.get("source_type","unclassified_legacy"),
                   "test_mechanism":candidate.get("test_mechanism","unclassified_legacy"),
                   "value_status":candidate.get("value_status"),
                   "local_modality":candidate.get("local_modality",[]), "inherited_scope":candidate.get("inherited_scope",[]),
                   "potentially_checkable":evaluation.get("potentially_checkable",evaluation.get("valid")),
                   "conditionally_valid":evaluation.get("conditionally_valid"),
                   "potentially_discriminative":None, "empirically_discriminative":None, "discovery_path": candidate.get("discovery_path", []),
                   "target":evaluation.get("target",evaluation.get("checkable_aspect","")),
                   "checkable_aspect": evaluation.get("checkable_aspect", ""), **challenge, "attempt_path": entry["attempt_path"]}
            challenges.append(row)
            rows.append({**row, "warnings": "; ".join(challenge["warnings"]), "discovery_path": json.dumps(row["discovery_path"], ensure_ascii=False)})
    write_jsonl(directory / "all_challenges.jsonl", challenges)
    columns = ["claim_id", "claim", "mock", "family_id", "candidate_id", "variant_index", "candidate", "discovery_path", "checkable_aspect", "false_premise", "question", "generation_status", "warnings", "error", "call_id", "attempt_path", "verification_objective", "protocol_version", "target", "target_id", "applicability_conditions", "reference_status", "format_success", "target_alignment_pass", "single_false_premise_pass", "premise_in_question_pass", "verified_false_in_scenario", "semantic_quality_status", "source_type", "test_mechanism", "value_status", "local_modality", "inherited_scope",
               "potentially_checkable", "conditionally_valid", "potentially_discriminative", "empirically_discriminative",
               "family_duplicate_status", "duplicate_of_call_ids", "diversity_review_required", "family_history_count"]
    with (directory / "results.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            # Keep untrusted claim/model strings as text when this report is opened in Excel.
            serialized={k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in row.items()}
            writer.writerow({k: "'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@")) else v for k, v in serialized.items()})
    statuses = {}
    for entry in entries:
        status = entry["manifest"]["status"]
        statuses[status] = statuses.get(status, 0) + 1
    summary = {"mock": mock, "claims_processed": len(entries), "statuses": statuses,
               "successful_challenges": sum(c["generation_status"] == "success" for c in challenges),
               "latest_attempt_totals": {}, "cost_note": "Latest attempts only. Earlier failed/retried attempt costs remain in batch_manifest.json/history."}
    for key in ("calls", "failed_calls", "input_tokens", "output_tokens", "total_tokens", "usage_missing_calls", "latency_seconds"):
        summary["latest_attempt_totals"][key] = sum(e["manifest"].get("totals", {}).get(key, 0) for e in entries)
    estimates = [e["manifest"].get("totals", {}).get("estimated_cost") for e in entries]
    summary["latest_attempt_totals"]["estimated_cost"] = sum(x for x in estimates if x is not None) if any(x is not None for x in estimates) else None
    summary["by_objective"] = {}
    summary["candidate_source_metrics"] = []
    coverage={}
    for entry in entries:
        m=entry["manifest"]; objective=m.get("verification_objective","identity")
        outputs=[c for c in challenges if c["attempt_path"] == entry["attempt_path"] and c["generation_status"] == "success" and c.get("format_success",True)]
        discovered=m.get("discovered_family_count",m.get("family_count",0))
        selected=len({c["family_id"] for c in outputs})
        coverage[entry["attempt_path"]]={"discovered_family_count":discovered,"selected_family_count":selected,
            "selected_candidate_count":len({c["candidate_id"] for c in outputs}),
            "selected_target_count":len({c.get("target_id") or c["candidate_id"] for c in outputs})}
        bucket=summary["by_objective"].setdefault(objective,{"claims":0,"format_success":0,
            "potentially_checkable_targets":0,"conditionally_valid_targets":0,
            "discovered_family_count":0,"selected_family_count":0,
            "selected_candidate_count":0,"selected_target_count":0,
            "potentially_discriminative_targets":None,"empirically_discriminative_targets":None,"semantic_verified":0})
        bucket["claims"] += 1
        bucket["format_success"] += len(outputs)
        bucket["potentially_checkable_targets"] += m.get("potentially_checkable_target_count",m.get("valid_target_count",0))
        bucket["conditionally_valid_targets"] += m.get("conditionally_valid_target_count",0)
        bucket["semantic_verified"] += m.get("semantic_verified_challenges",0)
        for key in coverage[entry["attempt_path"]]: bucket[key] += coverage[entry["attempt_path"]][key]
        summary["candidate_source_metrics"].append({"claim_id":m["claim_id"],"attempt_path":entry["attempt_path"],
            "metrics":m.get("candidate_source_metrics"),"note":"Shared source/family contributions are overlapping, not additive or causal."})
    summary["discovered_family_count"]=sum(c["discovered_family_count"] for c in coverage.values())
    summary["selected_family_count"]=sum(c["selected_family_count"] for c in coverage.values())
    summary["family_counts_by_attempt"]=coverage
    summary["quality_note"] = "Format success, selected family coverage and conditional checkability are separate; no potential/empirical discriminability is established. Selected family counts include format-successful outputs only."
    write_json(directory / "summary.json", summary)
    lines = ["# CFQG 运行结果", "", "模式：" + ("MOCK 模拟测试，输出仅用于检查程序。" if mock else "真实 API"), "",
             f"已处理 claim：{len(entries)}；成功生成挑战：{summary['successful_challenges']}。", "",
             "费用和实际调用量见 summary.json；每条 claim 的完整来源见对应 attempt 目录。", ""]
    for entry in entries:
        manifest = entry["manifest"]
        lines += [f"## {manifest['claim_id']}", "", manifest["original_claim"], "", f"状态：{manifest['status']}；objective：{manifest.get('verification_objective','identity')}",
                  f"格式成功：{manifest.get('successful_challenges',0)}；发现 Family：{coverage[entry['attempt_path']]['discovered_family_count']}；成功输出覆盖 Family：{coverage[entry['attempt_path']]['selected_family_count']}；成功输出覆盖 Target：{coverage[entry['attempt_path']]['selected_target_count']}。",
                  "潜在可核实、理论区分力与实证区分力分别记录；后两者尚未评价。Family 覆盖数不等于独立有效检验方向数。", ""]
        if manifest.get("error"):
            lines += [f"错误：{manifest['error']}", ""]
        for row in challenges:
            if row["claim_id"] == manifest["claim_id"]:
                lines += [f"- 来源：{row['family_id']} / {row['candidate_id']} / variant {row['variant_index']}",
                          f"- 候选：{row['candidate']}", f"- 来源：{row['source_type']}；机制：{row['test_mechanism']}；值状态：{row.get('value_status')}", f"- 检验方向：{row['checkable_aspect']}", f"- 适用条件（待确认）：{row.get('applicability_conditions',[])}",
                          f"- 预设：{row['false_premise']}", f"- B 的话：{row['question']}",
                          f"- 生成状态：{row['generation_status']}", ""]
    (directory / "report.md").write_text("\n".join(lines), encoding="utf-8")
    return summary
