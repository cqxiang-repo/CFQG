from .llm_client import LLMError
from .parsers import ParseError,parse_challenge
from .schema import Challenge,plain
from copy import deepcopy
from .target_context import compact_candidate_context
from .objectives import require_prediction
from .utils import normalize


def reusable_generation_successes(claim_id,candidates,families,saved,trace):
    """Fail closed on changed family inputs; recovery already verifies config/assets/contract."""
    if saved is None:
        return {}
    previous_families={f["id"]:f for f in saved["families"]}
    previous_candidates={c["id"]:c for c in saved["candidates"]}
    current_candidates={c.id:plain(c) for c in candidates}
    successes={}
    for family in families:
        matching=[c for c in saved["challenges"] if c.get("family_id")==family.id and c.get("generation_status")=="success"]
        if not matching:
            continue
        reason=None
        previous=previous_families.get(family.id)
        if len(matching)!=1:
            reason="ambiguous_saved_success"
        elif previous is None or set(previous["members"])!=set(family.members) or previous["description"]!=family.description:
            reason="family_inputs_changed"
        elif any(previous_candidates.get(cid)!=current_candidates[cid] for cid in family.members):
            reason="candidate_content_changed"
        else:
            try:
                challenge=Challenge(**matching[0])
                if challenge.claim_id!=claim_id or challenge.format_success is not True:
                    raise ParseError("Invalid saved claim or format status")
                names=("selected_candidate_id","template","verifier_fill_rule","illustrative_example")
                raw="[CHALLENGE]\n"+"\n".join(name+": "+getattr(challenge,name) for name in names)+"\n[/CHALLENGE]"
                parse_challenge(raw,family.members)
            except (ParseError,TypeError,ValueError) as exc:
                reason="invalid_saved_success: "+str(exc)
        if reason:
            trace.event("generation_reuse_rejected",family_id=family.id,source_run=saved["source_run"],reason=reason)
        else:
            successes[family.id]={"challenge":challenge,"source_run":saved["source_run"]}
    return successes


def generate_families(claim_id,claim,candidates,evaluations,families,objective,cfg,llm,prompts,trace,*,normalized_main_claim,reused_challenges=None):
    require_prediction(objective)
    if not isinstance(normalized_main_claim,str) or not normalized_main_claim.strip():
        raise ValueError("Normalized main claim must be supplied from the unique graph root")
    by_candidate={c.id:c for c in candidates}
    eligible={e.candidate_id for e in evaluations if e.potentially_checkable}
    outputs=[];reuses=[]
    reused_challenges=reused_challenges or {}
    for family in families:
        if not family.members or any(cid not in eligible or cid not in by_candidate for cid in family.members):
            raise ValueError("Invalid eligible family membership")
        saved=reused_challenges.get(family.id)
        if saved is not None:
            output=deepcopy(saved["challenge"])
            if output.family_id!=family.id or output.generation_status!="success" or output.selected_candidate_id not in family.members:
                raise ValueError("Invalid prevalidated saved challenge")
            reuse={"family_id":family.id,"source_run":saved["source_run"],"source_call_id":output.call_id,"charged_new_call":False}
            reuses.append(reuse)
            trace.event("generation_success_reused",**reuse)
        else:
            member_blocks="\n".join("[{}]\n{}\n[/{}]".format(cid,compact_candidate_context(by_candidate[cid]),cid) for cid in family.members)
            system,user=prompts.render("generation",original_claim=claim,normalized_main_claim=normalized_main_claim,verification_objective=objective,
                family_description=family.description,member_candidate_blocks=member_blocks)
            response=None
            try:
                response=llm.call("generation",system,user)
                data=parse_challenge(response.text,family.members)
                trace.record_parse("generation",response.call_id,True)
                output=Challenge(claim_id,family.id,**data,call_id=response.call_id,
                                 format_success=data["generation_status"]=="success")
                if output.format_success:
                    for old in outputs:
                        if old.format_success and normalize(old.template)==normalize(output.template):
                            output.exact_duplicate_of.append(old.call_id)
                        if old.format_success and normalize(old.illustrative_example)==normalize(output.illustrative_example):
                            output.warnings.append("illustrative_example_matches:"+old.call_id)
                    if output.exact_duplicate_of:
                        output.warnings.append("global_exact_duplicate:retained_for_review")
            except (LLMError,ParseError) as exc:
                if isinstance(exc,ParseError):trace.record_parse("generation",response.call_id,False,error=str(exc))
                call_id=response.call_id if response else getattr(exc,"call_id",None)
                output=Challenge(claim_id,family.id,"failed",error="stage=generation call_id={}: {}".format(call_id,exc),call_id=call_id)
        outputs.append(output)
        trace.event("challenge_completed",challenge=output)
        trace.jsonl("challenges.jsonl",outputs)
        trace.jsonl("generation_reuse.jsonl",reuses)
    if not families:
        trace.jsonl("challenges.jsonl",[])
    return outputs
