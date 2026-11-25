"""Deterministic soft coverage preferences and committed-output statistics.

Coverage never changes eligibility, deduplication, acceptance order or quotas.
"""
from __future__ import annotations

import json
import math
from collections import Counter

from adapters import digest
from llm import atomic_json

CLAIM_FORMS = ("event", "relation", "commitment", "state", "other")
KNOWLEDGE_BASES = ("direct_participation", "prior_communication", "direct_observation",
                   "role_access", "shared_record", "other")
SCENARIO_TAGS = ("family", "education", "workplace", "collaboration", "professional_service",
                 "commerce", "social_leisure", "personal_assistance", "general_conversation", "other")
COVERAGE_FIELDS = {"claim_form", "knowledge_basis", "scenario_tag"}
BUCKETS = ("event", "relation", "commitment", "state_or_other")
HINT_NOTE = "Soft preference only; choose any eligible source-supported form. Never invent or reject solely for coverage."


def validate_coverage(settings, datasets):
    fields = {"enabled", "reference_counts", "concentration_min_count", "concentration_share", "hint_max_groups"}
    if not isinstance(settings, dict) or set(settings) != fields:
        raise ValueError("coverage must contain exactly the documented configuration fields")
    if type(settings["enabled"]) is not bool:
        raise ValueError("coverage.enabled must be boolean")
    refs = settings["reference_counts"]
    if not isinstance(refs, dict) or set(refs) != set(datasets):
        raise ValueError("coverage.reference_counts must contain exactly the four default datasets")
    for dataset, counts in refs.items():
        if (not isinstance(counts, dict) or set(counts) != set(BUCKETS)
                or any(type(n) is not int or n < 0 for n in counts.values()) or sum(counts.values()) <= 0):
            raise ValueError(f"Invalid coverage.reference_counts.{dataset}")
    for key in ("concentration_min_count", "hint_max_groups"):
        if type(settings[key]) is not int or settings[key] <= 0:
            raise ValueError(f"coverage.{key} must be a positive integer")
    share = settings["concentration_share"]
    if type(share) not in (int, float) or not math.isfinite(share) or not 0 < share <= 1:
        raise ValueError("coverage.concentration_share must be finite and within (0, 1]")


def bucket(form):
    return "state_or_other" if form in ("state", "other") else form


def counters(accepted):
    forms, bases, scenarios, groups, cross = (Counter() for _ in range(5))
    for row in accepted:
        c = row["construction"]
        f, b, s = c["claim_form"], c["knowledge_basis"], c["scenario_tag"]
        if f not in CLAIM_FORMS or b not in KNOWLEDGE_BASES or s not in SCENARIO_TAGS:
            raise ValueError("Invalid coverage tags in accepted Claim")
        forms[f] += 1
        bases[b] += 1
        scenarios[s] += 1
        groups[f, s] += 1
        cross[f, b, s] += 1
    return forms, bases, scenarios, groups, cross


def rank_buckets(counts, reference):
    n, total = sum(counts.values()), sum(reference.values())
    deficits = {k: (n + 1) * reference[k] / total - counts[k] for k in BUCKETS}
    return sorted(BUCKETS, key=lambda k: (-deficits[k], BUCKETS.index(k)))


def concentrated_groups(forms, groups, settings):
    out = []
    for (f, s), count in groups.items():
        share = count / forms[f]
        if count >= settings["concentration_min_count"] and share >= settings["concentration_share"]:
            out.append({"claim_form": f, "scenario_tag": s, "count": count, "share_within_form": share})
    return sorted(out, key=lambda x: (-x["share_within_form"], -x["count"], x["claim_form"], x["scenario_tag"]))


def make_hint(ranking, forms, groups, settings):
    return {"preferred_forms": ["state" if x == "state_or_other" else x for x in ranking],
            "avoid_overrepresented_groups": concentrated_groups(forms, groups, settings)[:settings["hint_max_groups"]],
            "note": HINT_NOTE}


def validate_hint(hint, settings):
    if not isinstance(hint, dict) or set(hint) != {"preferred_forms", "avoid_overrepresented_groups", "note"}:
        raise ValueError("Invalid coverage hint schema")
    preferred, groups = hint["preferred_forms"], hint["avoid_overrepresented_groups"]
    if (not isinstance(preferred, list) or len(preferred) != 4
            or any(not isinstance(f, str) for f in preferred)
            or set(preferred) != {"event", "relation", "commitment", "state"}):
        raise ValueError("Invalid coverage hint preferred_forms")
    if not isinstance(groups, list) or len(groups) > settings["hint_max_groups"] or hint["note"] != HINT_NOTE:
        raise ValueError("Invalid coverage hint groups/note")
    seen = set()
    for group in groups:
        if not isinstance(group, dict) or set(group) != {"claim_form", "scenario_tag", "count", "share_within_form"}:
            raise ValueError("Invalid coverage hint group schema")
        f, s, count, share = (group[k] for k in ("claim_form", "scenario_tag", "count", "share_within_form"))
        if (f not in CLAIM_FORMS or s not in SCENARIO_TAGS or type(count) is not int
                or count < settings["concentration_min_count"] or type(share) not in (int, float)
                or not math.isfinite(share) or not settings["concentration_share"] <= share <= 1
                or (f, s) in seen):
            raise ValueError("Invalid coverage hint group values")
        seen.add((f, s))


def prepare_hints(directory, pending, accepted, config, dataset, client):
    """Persist each source hint before any request; retry/split/resume reuse it."""
    settings = config["coverage"]
    if not settings["enabled"]:
        return {}
    forms, _, _, groups, _ = counters(accepted)
    virtual = Counter()
    for f, n in forms.items():
        virtual[bucket(f)] += n
    reference, hints = settings["reference_counts"][dataset], {}
    for unit in pending:
        uid = unit["source_unit_id"]
        if uid in client.source_failures:
            continue
        path = directory / "coverage_hints" / (digest(uid) + ".json")
        if path.exists():
            saved = json.loads(path.read_text(encoding="utf-8"))
            if (not isinstance(saved, dict) or set(saved) != {"source_unit_id", "run_signature", "hint"}
                    or saved["source_unit_id"] != uid or saved["run_signature"] != config["_run_signature"]):
                raise ValueError(f"Incompatible coverage hint: {uid}")
            hint = saved["hint"]
            validate_hint(hint, settings)
        elif uid in client.results["constructor"]:
            raise ValueError(f"Missing coverage hint for cached constructor result: {uid}")
        else:
            hint = make_hint(rank_buckets(virtual, reference), forms, groups, settings)
            validate_hint(hint, settings)
            atomic_json(path, {"source_unit_id": uid, "run_signature": config["_run_signature"], "hint": hint})
        hints[uid] = hint
        if uid in client.results["constructor"]:
            c = client.results["constructor"][uid]
            if c["eligible"]:
                virtual[bucket(c["claim_form"])] += 1
        else:
            virtual[bucket(hint["preferred_forms"][0])] += 1
    return hints


def coverage_report(accepted, settings, dataset=None, datasets=None):
    selected = [dataset] if dataset is not None else list(datasets or settings["reference_counts"])
    if not selected or len(set(selected)) != len(selected) or any(d not in settings["reference_counts"] for d in selected):
        raise ValueError("Invalid coverage report datasets")
    forms, bases, scenarios, groups, cross = counters(accepted)
    n, buckets = len(accepted), Counter()
    for f, count in forms.items():
        buckets[bucket(f)] += count
    ref = {k: sum(settings["reference_counts"][d][k] for d in selected) for k in BUCKETS}
    total = sum(ref.values())
    return {"feedback_enabled": settings["enabled"], "accepted": n, "reference_datasets": selected,
            "claim_form_counts": {k: forms[k] for k in CLAIM_FORMS},
            "knowledge_basis_counts": {k: bases[k] for k in KNOWLEDGE_BASES},
            "scenario_tag_counts": {k: scenarios[k] for k in SCENARIO_TAGS},
            "form_scenario_counts": [{"claim_form": f, "scenario_tag": s, "count": c} for (f, s), c in sorted(groups.items())],
            "form_basis_scenario_counts": [{"claim_form": f, "knowledge_basis": b, "scenario_tag": s, "count": c}
                                           for (f, b, s), c in sorted(cross.items())],
            "reference_proportions": {k: ref[k] / total for k in BUCKETS},
            "observed_proportions": {k: buckets[k] / n if n else None for k in BUCKETS},
            "under_reference": [{"bucket": k, "count": buckets[k], "expected_at_current_n": round(n * ref[k] / total, 2)}
                                for k in BUCKETS if n and buckets[k] < n * ref[k] / total],
            "concentrated_groups": concentrated_groups(forms, groups, settings),
            "examples_by_form": {f: [{"claim_id": r["claim_id"], "claim": r["claim"]} for r in accepted
                                      if r["construction"]["claim_form"] == f][:2] for f in CLAIM_FORMS},
            "note": "Soft reference only; not a taxonomy, representativeness guarantee, or hard quota. Model acceptance is not human validation."}
