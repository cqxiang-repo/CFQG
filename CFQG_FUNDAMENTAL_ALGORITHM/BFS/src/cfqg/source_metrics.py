from collections import Counter


def source_counts(raw,candidates,evaluations,families,outputs,reused_family_ids=()):
    evaluations={e.candidate_id:e for e in evaluations}
    result={}
    for kind in ("unexpressed_element","anchored_refinement"):
        ids={c.id for c in candidates if c.source_type==kind}
        if not ids and not any(c.source_type==kind for c in raw):continue
        checkable=sum(evaluations[cid].potentially_checkable for cid in ids if cid in evaluations)
        result[kind]={"raw":sum(c.source_type==kind for c in raw),"unique":len(ids),
            "evaluated":sum(cid in evaluations for cid in ids),"failed":sum(cid not in evaluations for cid in ids),"potentially_checkable":checkable,"checkable_rate":checkable/len(ids) if ids else None,
            "families_contributed":sum(bool(ids & set(f.members)) for f in families),
            "generation_attempts":sum(c.selected_candidate_id in ids and c.family_id not in reused_family_ids for c in outputs),
            "reused_success":sum(c.selected_candidate_id in ids and c.family_id in reused_family_ids for c in outputs),
            "format_success":sum(c.selected_candidate_id in ids and c.format_success for c in outputs)}
    return {"by_source_type":result,"cost_note":"Search and decomposition costs are shared; overlapping family contributions are not additive or causal source gains."}
