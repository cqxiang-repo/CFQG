from .utils import digest, normalize


def exact_evaluation_pool(candidates):
    pool, by_key = [], {}
    for candidate in candidates:
        key=digest({"text":normalize(candidate.text).rstrip(".。"),"kind":candidate.candidate_kind,
                    "status":candidate.epistemic_status,"modality":candidate.modality,
                    "anchor":candidate.anchor_value,"context":candidate.claim_context_relations})
        if key not in by_key:
            by_key[key]=candidate; pool.append(candidate)
        else:
            original=by_key[key]
            original.source_candidate_ids.extend(candidate.source_candidate_ids or [candidate.id])
            original.provenance.extend(candidate.provenance)
    return pool
