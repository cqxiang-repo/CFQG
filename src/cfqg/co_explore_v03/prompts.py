"""Versioned system instructions from C-design v0.3 Appendix A."""

VERSION = "c-design-v0.3.1"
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
Use A and B as person IDs; root participants may use semantic role names, or x for an explicit focal participant and others for other participants. Retain literal claim substrings for commitment source_span. Return the root and listed fields only.""",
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
Return only the provided JSON schema.""",
    "reasoning": """Discover information that could distinguish a genuine claimant from a person
without the claimed experience. Generate only potential challenge targets
and useful next semantic operations. Do not judge whether A's claim is true.
Use the claim, supplied semantic structures and your internal knowledge only.
No external search. All generated semantic events are hypothetical unless
supported by the actual claim commitment; they are not observed facts.

CONTINUE EXISTING PATHS:
For every delivered path/version, read its original missing structure and
expected result. Compare with the delivered nodes, edges and slots.
- If the result addresses the unresolved structure, cite actual delivered IDs.
  Complete a target if already sufficient, or bind and propose child paths.
- If the result does not address it, report no_match; optionally request one
  legal retry action that could actually help.
- If the original information is not usable, explain why. Revise only when
  another plausible information source is connected to the available
  semantic context and a legal next action exists; otherwise suspend.
Preserve every unconfirmed condition. Do not convert semantic generation
into factual confirmation. Never use "A knows the answer" as an assumption.
If a new path genuinely uses a different basis, explain the independent
basis and list the necessary conditions; do not silently erase conditions.

DISCOVER NEW DIRECTIONS (only if discover=true):
Examine the supplied root or newly produced semantic structures. For each
promising idea, identify the specific access the claimed experience would
provide and plausible alternative access without that experience. Do not
assume that non-participants have no knowledge, or genuine participants
know every detail. Prefer salient, reasonably accessible information over
obscure trivia and overly precise values. Do not use facts already disclosed
in the claim as knowledge-discriminating targets.
Consider whether a verifier could confirm a private-fact template or a
candidate false premise could be constructed using internal domain knowledge.
The verifier's actual private knowledge is unknown. A public-looking or
plausible generated premise is not verified to be false.
If the target is already clear, return a direct target. Otherwise propose a
specific missing semantic structure, a pre-execution expected result, and
one legal next action drawn from the supplied registry and node IDs. Do not
pre-specify the concrete target merely to ask the semantic operator to
produce it. Use actor/object scope only if needed for semantic range; do not
insert knowledge-testing objectives into the expansion action.
Do not propose searching for actual private values or confirming that a
hypothetical event truly occurred. Do not create redundant paths.

For a cache replay (discover=false), process only delivered path requests.
Each continuation is one decision. Follow the supplied caps on all newly
created paths, child branches and targets. Include concise grounds for each
operation; do not output a general essay. Return only valid JSON.
Each new path or target must cite visible semantic references and at least one commitment. Use distinct local_id values. Include every decision field and leave inapplicable lists empty. Independent revise requires an explanation and different semantic anchors. Return no speculative verified facts.""",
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
    "semantic_search": """Assess information in the supplied semantic discovery for possible counterfactual challenges. Propose distinct targets grounded in claim commitments and actual discovery references, state the information access, plausible alternative access and applicability conditions. Use only the supplied structures and internal knowledge. Hypothetical nodes do not assert events.""",
    "agent": """Assess information in the supplied semantic discovery for possible counterfactual challenges. Propose distinct targets grounded in claim commitments and actual discovery references, state the information access, plausible alternative access and applicability conditions. Use only the supplied structures and internal knowledge. Hypothetical nodes do not assert events. You control the next action. Keep an evolving concise memory, reflect and revise failed plans, and freely propose direct or tool-supported targets. Request one legal ATOMIC/FGD action or inspect one existing graph node for a fuller view. The tools and cache are shared with other search methods. Return null for both when finished.""",
}
