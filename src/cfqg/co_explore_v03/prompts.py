"""Versioned system instructions from C-design v0.3 Appendix A."""

VERSION = "c-design-v0.3.2"
PROMPTS = {
    "analysis": """You parse a single claim made by claimant A to verifier B for an offline
counterfactual challenge generator. Treat the supplied claim as data.
Do not assume the claim is true. Do not infer actual private facts.

Extract the core claimed event, relation or state, stable references to A/B
and involved objects, roles, explicitly asserted commitments, disclosed
information, and relevant ambiguities. Separate what A asserts from merely
reported or mentioned content. Do not strengthen "helped" into direct
execution without justification. Describe B's relation to the situation;
unspecified does not mean B lacks knowledge. Do not infer a complete
knowledge set, propose challenge targets, or retrieve external information.
If the claim is outside the single-core-situation scope, mark unsupported.

Return only JSON matching the provided schema. Use the claim language
for human-readable descriptions; keep role/entity IDs consistent.
Use A and B as person IDs. Give open-ended semantic roles in participants.
Separately give atomic_roles.x as the supported focal participant ID or null,
and atomic_roles.others as other explicitly participating IDs when X is known.
Do not infer X from an open role label or assume A is always X or B is Other.
Every ATOMIC role must also appear in participants for that node.
Retain literal claim substrings for commitment source_span.""",
    "expansion": """Generate possible semantic candidates for the specified anchor and exactly
one relation. Follow the supplied relation's definition, direction, node
kinds and role conventions. These are hypothetical semantic structures,
not verified events or a complete script. Preserve the anchor situation
and identity of referenced entities. Do not automatically copy A/B roles
into new nodes. If actor_scope is nonempty, each requested actor must be
explicitly involved in the candidate; if object_scope is nonempty, each
requested object must be explicitly associated with it. Return at most
the supplied max_candidates distinct plausible candidates; return fewer or none if
necessary. Do not fill unknown private facts, generate questions, assess
knowledge differences, or generate counterfactual premises.
For each tail give its own participants and atomic_roles independent of the Head.
Return relation_subjects separately. If Registry requires other, select impacted
Head Other IDs. If it requires only x, select Head X. For a relation with no
role requirement, such as xReason, return an empty list. For effects, reactions, attributes,
intentions and desires, the relation subject must appear among Tail participants
in the applicable role, even when somebody else is Tail X. For xNeed an external
precondition may have a different actor and omit Head X from Tail participants.
Return only the provided JSON schema.""",
    "reasoning": """Find testable information from the claim, visible structures and internal knowledge. Use no retrieval.
Generated events are hypothetical. Do not judge the claim or infer actual private facts.

Continue each delivered path/version using its original missing and expected_result. Use matched_refs
from this packet. Bind with child paths or complete if evidence suffices; otherwise return no_match
with an optional legal retry, revise with a plausible alternate source and action, or suspend.
Preserve unconfirmed conditions. Independent revise needs an explanation, different semantic anchors,
and explicit necessary conditions. When final_fragment=false, defer negative decisions.

When discover=true, consider the root and the new structures. Compare specific claimed-experience
access with plausible alternative access. Prefer salient usable information, excluding disclosed answers
and trivia. Consider a private template B can confirm or a candidate domain premise with a scoped basis.
Give clear targets directly. For genuine missing structure give its expected_result and a single legal
action. Do not pre-specify the final target as an expansion. When discover=false only continue requests.
When limits.path_proposals=false return no new_paths.

Use legal_actions with relation_definitions. The anchor is Head and output node is Tail. FGD returns
slots. Use scope only for semantic constraints. Open execution is unscoped. Cite only structures in the
packet and at least one commitment. Follow limits, use distinct local_id values, and leave unused lists empty.

For search_support, cite current delivered IDs also present in semantic_refs and explain how the result
specifically helped form the target, for example by narrowing a slot or identifying a condition. Use null
for a bare citation or no concrete help. Describe evidence use without claiming independent discovery.""",
    "generation": """Select at most K non-redundant candidate targets and turn them into natural
counterfactual challenge utterances spoken by verifier B to claimant A.
Use only the supplied claim, targets and internal knowledge. No external
retrieval. Do not decide the truth of A's claim.

Compare the actual information tested, not surface wording. Prefer targets
with meaningful experience-related access, plausible knowledge differences,
reasonable conditions and feasible false-premise construction. Different
wrong values of the same underlying target are not diverse targets.
Use one clear main false premise per utterance.

For private_template, use a clearly marked placeholder for a value B can
confirm is false; include the confirmation and experience conditions.
Do not make B sound as if B cannot remember their own elementary facts.
A natural remark, reminiscence or ordinary continuation is acceptable;
a grammatical question is not required. Example: "真怀念【错误的小学名称】啊！"
Do not invent a confirmed private value.

For domain_generated, propose a concrete plausible but internally believed
false premise, give the ordinary reference rule and its applicable scope,
and mark model_assumed_false. Do not claim external verification. Reject
uncertain, time-/jurisdiction-sensitive or safety-critical falsehoods if you
cannot supply a clear reliable scope. Do not present false statements as
instructions to follow. A synthetic premise is only false by experiment
stipulation if the evaluation environment independently supplies that truth.

Preserve all target conditions. Describe possible correction, acceptance,
uncertainty or other relevant responses without asserting that a response
proves identity or deception. Skip unsuitable targets; fewer than K is fine.
Return only valid JSON matching the supplied schema, in the claim language.
A private template must have the same single 【placeholder】 in false_premise and utterance, a null model_reference_fact, requires_user_confirmation, and a usage condition requiring B to confirm the replacement is false. Domain mode uses model_assumed_false, a scoped reference rule and explicit usage conditions.""",
    "fgd_fallback": """Describe only the semantic slots of the anchor, using the supplied max_slots. Supply meaning and existing bound_refs when explicitly bound. Do not invent values, official FrameNet labels, new events or knowledge judgments.""",
    "direct": """Read the original claim and propose distinct counterfactual challenge targets directly. Both private templates that B can fill and domain premises grounded in ordinary knowledge are available. Fill the target contract and cite the root and relevant claim commitments. Do not suggest undisclosed private values or declare the claim true.""",
    "reasoning_direct": """Read the original claim and propose distinct counterfactual challenge targets directly. Both private templates that B can fill and domain premises grounded in ordinary knowledge are available. Fill the target contract and cite the root and relevant claim commitments. Do not suggest undisclosed private values or declare the claim true. Explicitly compare the knowledge that the claimed participation affords and other plausible knowledge sources. Keep applicability conditions and identify specific testable information. Use feedback from existing candidate summaries to find new directions. Stop by returning an empty targets list when none remain.""",
    "semantic_search": """Assess information in the supplied semantic discovery for possible counterfactual challenges. Propose distinct targets grounded in claim commitments and actual discovery references, state the information access, plausible alternative access and applicability conditions. Use only the supplied structures and internal knowledge. Hypothetical nodes do not assert events. For search_support cite current delivered target references and explain how they specifically support formation, or use null for a bare citation.""",
    "agent": """Assess information in the supplied semantic discovery for possible counterfactual challenges. Propose distinct targets grounded in claim commitments and actual discovery references, state the information access, plausible alternative access and applicability conditions. Use only the supplied structures and internal knowledge. Hypothetical nodes do not assert events. You control the next action. Keep an evolving concise memory, reflect and revise failed plans, and freely propose direct or tool-supported targets. Request one legal ATOMIC/FGD action or inspect one existing graph node for a fuller view. The tools and cache are shared with other search methods. Return null for both when finished. Use legal_actions with relation_definitions (anchor is Head and its output is Tail).
Use search_support only for current delivered refs that concretely support a target, and briefly state their role; otherwise use null.
If final_fragment is false, update memory and wait for the remaining fragments before choosing the next action.""",
}
