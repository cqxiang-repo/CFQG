from .llm_client import LLMError
from .parsers import ParseError, parse_challenge
from .schema import Challenge
from .target_context import json_context
from .challenge_checks import check_challenge
from .family_duplicates import check_family_duplicates


def generate_tasks(claim_id, claim, tasks, candidates, evaluations, families, cfg, llm, prompts, trace):
    candidates = {c.id: c for c in candidates}
    evaluations = {e.candidate_id: e for e in evaluations}
    families = {f.id: f for f in families}
    challenges, family_history = [], {}
    for task in tasks:
        candidate, family = candidates[task["candidate_id"]], families[task["family_id"]]
        evaluation = evaluations[candidate.id]
        if candidate.id not in family.members or not evaluation.potentially_checkable:
            raise ValueError("Allocation references a nonmember or not potentially checkable candidate")
        objective = trace.manifest["verification_objective"]
        previous = family_history.setdefault(family.id, [])
        metadata = {"objective": objective, "target_id": "T_" + candidate.id,
                    "applicability_conditions": evaluation.applicability_conditions,
                    "reference_status": evaluation.reference_status,
                    "source_type": candidate.source_type, "test_mechanism": candidate.test_mechanism,
                    "value_status": candidate.value_status, "local_modality": candidate.local_modality,
                    "inherited_scope": candidate.inherited_scope,
                    "potentially_checkable": evaluation.potentially_checkable,
                    "conditionally_valid": evaluation.conditionally_valid,
                    "potentially_discriminative": None, "empirically_discriminative": None}
        system, user = prompts.render("generation", original_claim=claim, candidate_text=candidate.text,
                                      verification_objective=objective, target=evaluation.target or evaluation.checkable_aspect,
                                      target_context=json_context({"evaluation": evaluation, "candidate": candidate}),
                                      checkable_aspect=evaluation.checkable_aspect,
                                      family_tested_relation=family.tested_relation,
                                      family_false_premise_pattern=family.false_premise_pattern,
                                      target_language=cfg["target_language"])
        if previous:
            user += "\n\nPreviously Generated Outputs For THIS Family (including other candidates):\n" + json_context(previous)
            user += "\nAvoid semantically equivalent premises/questions within this Family. A different candidate or wording alone does not establish a new verification direction. Keep the selected target and scope."
        response = None
        try:
            response = llm.call("generation", system, user)
            parsed = parse_challenge(response.text)
            duplicate_fields, warnings = check_family_duplicates(parsed, previous)
            checks = check_challenge(parsed["false_premise"], parsed["question"],
                                     (evaluation.target or evaluation.checkable_aspect) + " " + candidate.text)
            if duplicate_fields["family_duplicate_status"] == "exact_duplicate":
                checks["semantic_quality_status"] = "failed"
            challenge = Challenge(claim_id=claim_id, **task, **parsed, **metadata, **checks, **duplicate_fields,
                                  format_success=True, generation_status="success", warnings=warnings, call_id=response.call_id)
            previous.append({"candidate_id": candidate.id, "false_premise": challenge.false_premise,
                             "question": challenge.question, "call_id": response.call_id})
        except (LLMError, ParseError) as exc:
            challenge = Challenge(claim_id=claim_id, **task, **metadata, false_premise="", question="",
                                  generation_status="failed", error=str(exc), family_history_count=len(previous),
                                  call_id=response.call_id if response else getattr(exc, "call_id", None))
        challenges.append(challenge)
        trace.event("challenge_completed", challenge=challenge)
        trace.jsonl("challenges.jsonl", challenges)
    return challenges
