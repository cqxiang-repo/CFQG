import json
import random
from pathlib import Path
from .objectives import OBJECTIVES


def load_claims(path, claim_field="claim", id_field="claim_id", default_objective=None, objective_field="verification_objective"):
    path = Path(path)
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".json":
        records = json.loads(text)
        if isinstance(records, dict):
            records = records.get("claims")
        if not isinstance(records, list):
            raise ValueError("JSON input must be a list or an object with a claims list")
    elif path.suffix.lower() in {".jsonl", ".ndjson"}:
        records = []
        for line_number, line in enumerate(text.splitlines(), 1):
            if line.strip():
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError as exc:
                    raise ValueError(f"Invalid JSON on input line {line_number}: {exc}") from exc
    elif path.suffix.lower() == ".txt":
        records = [line.strip() for line in text.splitlines() if line.strip()]
    else:
        raise ValueError("Supported input: .jsonl, .ndjson, .json, .txt (one claim per line)")
    seen, result = set(), []
    for i, record in enumerate(records, 1):
        if isinstance(record, str):
            record = {claim_field: record}
        if not isinstance(record, dict) or not isinstance(record.get(claim_field), str) or not record[claim_field].strip():
            raise ValueError(f"Input record {i} needs a nonempty string field: {claim_field}")
        cid = str(record.get(id_field) or f"CLAIM_{i:06d}")
        if cid in seen:
            raise ValueError(f"Duplicate claim ID at record {i}: {cid}")
        seen.add(cid)
        clean = dict(record)
        objective = record.get(objective_field, default_objective)
        if objective not in OBJECTIVES:
            raise ValueError(f"Input record {i} requires explicit identity/veracity verification_objective")
        clean.update(claim_id=cid, claim=record[claim_field].strip(), verification_objective=objective,
                     objective_source="record" if objective_field in record else "explicit_config_default")
        result.append(clean)
    if not result:
        raise ValueError("Input dataset is empty")
    return result


def sample_claims(records, count, seed):
    if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= len(records):
        raise ValueError(f"sample_size must be between 1 and {len(records)}, got {count}")
    return random.Random(seed).sample(records, count)
