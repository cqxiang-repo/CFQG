from .llm_client import LLMError
from .parsers import ParseError,parse_challenge
from .schema import Challenge
from .target_context import compact_candidate_context
from .objectives import require_prediction
from .utils import normalize


def generate_families(claim_id,claim,candidates,evaluations,families,objective,cfg,llm,prompts,trace):
    require_prediction(objective)
    by_candidate={c.id:c for c in candidates}
    eligible={e.candidate_id for e in evaluations if e.potentially_checkable}
    outputs=[]
    for family in families:
        if not family.members or any(cid not in eligible or cid not in by_candidate for cid in family.members):
            raise ValueError("Invalid eligible family membership")
        member_blocks="\n".join("[{}]\n{}\n[/{}]".format(cid,compact_candidate_context(by_candidate[cid]),cid) for cid in family.members)
        system,user=prompts.render("generation",original_claim=claim,verification_objective=objective,
            family_description=family.description,member_candidate_blocks=member_blocks)
        response=None
        try:
            response=llm.call("generation",system,user)
            data=parse_challenge(response.text,family.members)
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
            call_id=response.call_id if response else getattr(exc,"call_id",None)
            output=Challenge(claim_id,family.id,"failed",error="stage=generation call_id={}: {}".format(call_id,exc),call_id=call_id)
        outputs.append(output)
        trace.event("challenge_completed",challenge=output)
        trace.jsonl("challenges.jsonl",outputs)
    if not families:
        trace.jsonl("challenges.jsonl",[])
    return outputs
