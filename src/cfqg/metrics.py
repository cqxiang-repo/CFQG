from .candidate_pool import exact_evaluation_pool
from collections import Counter


def search_metrics(graph, history, cfg, totals):
    counts={key:0 for key in ("attempted","accepted","no_tail","rejected","failed")}
    groups={}
    for item in history:
        counts["attempted"]+=1; counts[item["outcome"]]+=1
        for key in ("relation:"+item["action"][1],"depth:"+str(item["source_depth"])):
            group=groups.setdefault(key,{name:0 for name in counts})
            group["attempted"]+=1; group[item["outcome"]]+=1
    candidates=graph.candidates(cfg["candidates"])
    unique=exact_evaluation_pool(candidates)
    return {**counts,"by_relation_and_depth":groups,
            "decomposition_failure":sum(n.decomposition_status == "failed" for n in graph.nodes.values()),
            "semantic_uncertain":sum(n.semantic_status == "uncertain" for n in graph.nodes.values()),
            "duplicate_exact":sum(bool(n.duplicate_exact) for n in graph.nodes.values()),
            "potential_duplicate":sum(bool(n.potential_duplicate) for n in graph.nodes.values()),
            "candidate_count":len(candidates),"unique_candidate":len(unique),
            "candidate_counts_by_source_type":dict(Counter(c.source_type for c in candidates)),
            "unique_candidate_counts_by_source_type":dict(Counter(c.source_type for c in unique)),
            "potentially_checkable_target_count":None, "discovered_family_count":None, "selected_family_count":None,
            "potentially_discriminative_target_count":None,"empirically_discriminative_target_count":None,
            "metric_definitions":{"valid_target":"potentially_checkable_target_count compatibility alias only",
                                  "unique_family":"selected_family_count compatibility alias; formatted output coverage is not certified independence"},
            "valid_target":None,"unique_family":None,
            "quality_note":"Target/family counts require objective-aware postprocessing of this actual prefix; prefixes are paired, not independent repeats.",
            "cost":dict(totals)}
