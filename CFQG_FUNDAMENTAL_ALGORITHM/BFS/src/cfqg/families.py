"""Ordered incremental clustering with stable global family IDs."""
from .parsers import parse_family_batch
from .objectives import require_prediction
from .schema import ChallengeFamily, plain
from .target_context import compact_candidate_context


def incremental_cluster(claim,candidates,evaluations,objective,cfg,llm,prompts,trace):
    require_prediction(objective)
    eligible={e.candidate_id for e in evaluations if e.potentially_checkable}
    ordered=[c for c in candidates if c.id in eligible]
    families=[];processed=[]
    recovered=getattr(trace,"recovered_family_state",None)
    if recovered:
        families=[ChallengeFamily(**f) for f in recovered["families"]]
        processed=recovered["processed_candidate_ids"]
        if processed!=[c.id for c in ordered[:len(processed)]]:
            raise ValueError("stage=family: recovered assignments are not an eligible prefix")
        members=[cid for f in families for cid in f.members]
        if sorted(members)!=sorted(processed) or [f.id for f in families]!=["F{}".format(i+1) for i in range(len(families))]:
            raise ValueError("stage=family: invalid saved family state")
    remaining=ordered[len(processed):]
    def save():
        trace.dump("families.json",families)
        trace.dump("family_state.json",{"families":plain(families),"processed_candidate_ids":list(processed)})
    save()
    while remaining:
        batch=remaining[:cfg["family"]["batch_size"]]
        while True:
            existing="\n".join(f.id+" | "+f.description for f in families) or "NONE"
            candidate_blocks="\n".join("[{}]\n{}\n[/{}]".format(c.id,compact_candidate_context(c),c.id) for c in batch)
            system,user=prompts.render("family",verification_objective=objective,original_claim=claim,
                existing_family_blocks=existing,candidate_blocks=candidate_blocks)
            if len(system)+len(user)<=cfg["family"]["max_input_characters"]:
                break
            if len(batch)==1:
                raise ValueError("stage=family: single candidate plus complete family context exceeds input limit")
            trace.event("family_context_halved",candidate_ids=[c.id for c in batch])
            batch=batch[:max(1,len(batch)//2)]
        response=llm.call("family",system,user)
        try:
            assignments,created=parse_family_batch(response.text,[c.id for c in batch],{f.id for f in families})
            trace.record_parse("family",response.call_id,True)
        except ValueError as exc:
            trace.record_parse("family",response.call_id,False,error=str(exc))
            raise ValueError("stage=family call_id={}: {}".format(response.call_id,exc)) from exc
        before=len(families);mapping={};by_id={f.id:f for f in families};reused=set()
        for cid,fid in assignments:
            if fid in created:
                if fid not in mapping:
                    family=ChallengeFamily("F{}".format(len(families)+1),created[fid],[])
                    families.append(family);by_id[family.id]=family;mapping[fid]=family.id
                fid=mapping[fid]
            else:
                reused.add(fid)
            by_id[fid].members.append(cid)
        processed.extend(c.id for c in batch)
        remaining=remaining[len(batch):]
        save()
        trace.event("family_batch_completed",existing_family_count=before,candidate_ids=[c.id for c in batch],
                    new_family_count=len(mapping),reused_family_count=len(reused),call_id=response.call_id)
    if sorted(cid for f in families for cid in f.members)!=sorted(c.id for c in ordered):
        raise ValueError("stage=family: incomplete candidate partition")
    return families
