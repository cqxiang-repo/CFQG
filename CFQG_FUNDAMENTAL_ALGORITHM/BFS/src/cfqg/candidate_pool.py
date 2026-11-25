from copy import deepcopy
from .utils import digest,normalize


def exact_evaluation_pool(candidates):
    result=[];seen={}
    for original in candidates:
        candidate=deepcopy(original)
        key=digest({"source_node_id":candidate.source_node_id,"frame_id":candidate.frame_id,
                    "anchor_role":candidate.anchor_role,"origin":candidate.source_type,
                    "target":normalize(candidate.target),"known_constraint":normalize(candidate.known_constraint),
                    "status":candidate.epistemic_status,"full_discovery_path":candidate.discovery_path})
        if key in seen:
            first=seen[key]
            first.original_candidate_ids.extend(candidate.original_candidate_ids)
            first.source_slot_ids.extend(candidate.source_slot_ids)
        else:
            seen[key]=candidate;result.append(candidate)
    return result
