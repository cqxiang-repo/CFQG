import json
from .llm_client import LLMError
from .parsers import ParseError,parse_challenge
from .schema import Challenge
from .target_context import compact_candidate_context
from .objectives import require_prediction
from .utils import normalize


def generate_families(claim_id,claim,candidates,evaluations,families,objective,cfg,llm,prompts,trace):
    require_prediction(objective)
    by_candidate={c.id:c for c in candidates};by_eval={e.candidate_id:e for e in evaluations};outputs=[]
    for family in families:
        cid=family.representative_candidate_id
        if cid not in family.members or not by_eval[cid].potentially_checkable:raise ValueError("Invalid representative")
        candidate=by_candidate[cid];evaluation=by_eval[cid]
        system,user=prompts.render("generation",original_claim=claim,verification_objective=objective,
            target=evaluation.target,candidate_text=compact_candidate_context(candidate),
            applicability_conditions=json.dumps(evaluation.conditions),family_tested_relation=family.tested_relation,
            family_false_premise_pattern=family.false_premise_pattern)
        response=None
        try:
            response=llm.call("generation",system,user);data=parse_challenge(response.text)
            output=Challenge(claim_id,family.id,cid,**data,call_id=response.call_id,
                             format_success=data["generation_status"]=="success")
            if output.format_success:
                for old in outputs:
                    if old.format_success and (normalize(old.false_premise)==normalize(output.false_premise) or normalize(old.question)==normalize(output.question)):
                        output.exact_duplicate_of.append(old.call_id)
                if output.exact_duplicate_of:output.warnings.append("global_exact_duplicate:retained_for_review")
                if normalize(output.false_premise).rstrip(".") not in normalize(output.question):
                    output.warnings.append("premise_realization_requires_review")
        except (LLMError,ParseError) as exc:
            output=Challenge(claim_id,family.id,cid,"failed",error="stage=generation call_id={}: {}".format(
                response.call_id if response else getattr(exc,"call_id",None),exc),call_id=response.call_id if response else getattr(exc,"call_id",None))
        outputs.append(output);trace.event("challenge_completed",challenge=output);trace.jsonl("challenges.jsonl",outputs)
    if not families:trace.jsonl("challenges.jsonl",[])
    return outputs
