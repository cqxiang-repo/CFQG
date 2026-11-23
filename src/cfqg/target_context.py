import json
from .schema import plain


def candidate_context(candidate):
    data = plain(candidate)
    # IDs and provenance identifiers may change across prefix replay; semantic source paths must not.
    for key in ("id", "source_candidate_ids", "provenance", "duplicate_exact"):
        data.pop(key, None)
    data["source_paths"] = [entry["path"] for entry in candidate.provenance] or [candidate.discovery_path]
    data["source_scopes"] = [entry.get("inherited_scope", []) for entry in candidate.provenance]
    return data


def json_context(value):
    return json.dumps(plain(value), ensure_ascii=False, sort_keys=True)
