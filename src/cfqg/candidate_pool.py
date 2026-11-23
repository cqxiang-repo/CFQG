from .utils import digest, normalize


def exact_evaluation_pool(candidates):
    pool, by_key = [], {}
    for candidate in candidates:
        key=digest({"text":normalize(candidate.text).rstrip(".。"),"kind":candidate.candidate_kind,
                    "status":candidate.epistemic_status,"local_modality":candidate.local_modality,
                    "inherited_scope":[{k:v for k,v in scope.items() if k != "target_node_id"} for scope in candidate.inherited_scope if scope.get("source_local_modality") or scope.get("legacy_combined_modality")],
                    "source_type":candidate.source_type,
                    "test_mechanism":candidate.test_mechanism,"value_status":candidate.value_status,
                    "anchor":candidate.anchor_value,"context":candidate.claim_context_relations})
        if key not in by_key:
            by_key[key]=candidate; pool.append(candidate)
        else:
            original=by_key[key]
            original.source_candidate_ids.extend(candidate.source_candidate_ids or [candidate.id])
            original.provenance.extend(candidate.provenance)
    return pool
