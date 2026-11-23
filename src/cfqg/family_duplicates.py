"""Same-family duplicate diagnostics without an online semantic judge."""
from difflib import SequenceMatcher
import unicodedata
from .utils import normalize


def duplicate_key(text):
    return normalize(unicodedata.normalize("NFKC", text)).rstrip(".。?!？！")


def check_family_duplicates(parsed, previous):
    if not previous:
        return {"family_duplicate_status": "not_assessed_no_prior_family_output",
                "duplicate_of_call_ids": [], "diversity_review_required": False,
                "family_history_count": 0}, []
    matched, warnings = [], []
    for old in previous:
        fields = [name for name in ("false_premise", "question") if duplicate_key(parsed[name]) == duplicate_key(old[name])]
        if fields:
            matched.append(old["call_id"])
            warnings.extend("exact_duplicate_" + ("premise" if name == "false_premise" else name) for name in fields)
        elif any(SequenceMatcher(None, duplicate_key(parsed[name]), duplicate_key(old[name])).ratio() >= 0.85
                 for name in ("false_premise", "question")):
            warnings.append("potential_semantic_duplicate:human_review_required")
    if not matched:
        warnings.append("semantic_diversity_unverified:human_review_required")
    return {"family_duplicate_status": "exact_duplicate" if matched else "pending_human_review",
            "duplicate_of_call_ids": list(dict.fromkeys(matched)), "diversity_review_required": True,
            "family_history_count": len(previous)}, list(dict.fromkeys(warnings))
