import json
import random
from pathlib import Path
from .schema import OBJECTIVES


def normalize_record(record, index=1, claim_field="claim", id_field="claim_id"):
    if isinstance(record, str):
        record = {claim_field: record}
    if not isinstance(record, dict) or not isinstance(record.get(claim_field), str) or not record[claim_field].strip():
        raise ValueError("Record {} needs a nonempty claim".format(index))
    gold = record.get("gold_verification_objective", record.get("verification_objective"))
    if gold is not None and gold not in OBJECTIVES:
        raise ValueError("Invalid gold verification objective at record {}".format(index))
    if "gold_verification_objective" in record and "verification_objective" in record and record["gold_verification_objective"] != record["verification_objective"]:
        raise ValueError("Conflicting gold labels")
    context = record.get("verification_context", "")
    if not isinstance(context, str):
        raise ValueError("verification_context must be actual supplied dialogue text")
    excluded = {claim_field, id_field, "claim", "claim_id", "verification_objective", "gold_verification_objective", "verification_context", "annotations"}
    annotations = dict(record.get("annotations") or {})
    annotations.update({k: v for k, v in record.items() if k not in excluded})
    clean = {"claim_id": str(record.get(id_field) or "CLAIM_{:06d}".format(index)),
             "claim": record[claim_field].strip(), "verification_context": context.strip()}
    if gold is not None:
        clean["gold_verification_objective"] = gold
    if annotations:
        clean["annotations"] = annotations
    return clean


def load_claims(path, claim_field="claim", id_field="claim_id"):
    path = Path(path)
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".json":
        records = json.loads(text)
        if isinstance(records, dict):
            records = records.get("claims")
        if not isinstance(records, list):
            raise ValueError("JSON requires a list or a claims list")
    elif path.suffix.lower() in {".jsonl", ".ndjson"}:
        records = [json.loads(line) for line in text.splitlines() if line.strip()]
    elif path.suffix.lower() == ".txt":
        records = [line.strip() for line in text.splitlines() if line.strip()]
    else:
        raise ValueError("Supported input: JSON, JSONL, NDJSON, TXT")
    result = [normalize_record(r, i, claim_field, id_field) for i, r in enumerate(records, 1)]
    if not result or len({r["claim_id"] for r in result}) != len(result):
        raise ValueError("Empty dataset or duplicate claim IDs")
    return result


def sample_claims(records, count, seed):
    if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= len(records):
        raise ValueError("sample_size must be between 1 and dataset size")
    return random.Random(seed).sample(records, count)
