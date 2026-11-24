from copy import deepcopy
from .utils import digest,normalize


def exact_evaluation_pool(candidates):
    result=[];seen={}
    for original in candidates:
        candidate=deepcopy(original)
        key=digest({"role":candidate.role,"meaning":normalize(candidate.meaning),"hint":candidate.value_hint,
                    "source_text":normalize(candidate.discovery_path[-1]["text"]),
                    "source_type":candidate.source_type,"status":candidate.epistemic_status})
        if key in seen:
            first=seen[key]
            first.original_candidate_ids.extend(candidate.original_candidate_ids)
            first.source_slot_ids.extend(candidate.source_slot_ids)
        else:
            seen[key]=candidate;result.append(candidate)
    return result
