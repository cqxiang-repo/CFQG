"""Versioned system instructions from C-design v0.3 Appendix A."""

VERSION = "c-design-v0.3.4"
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
Use A and B as reserved person IDs. participants maps an ASCII semantic ROLE key
to an array of ENTITY IDs, never descriptions. Example for an explicitly shared event:
"participants":{"helper":["A"],"beneficiary":["B"]},"atomic_roles":{"x":"A","others":["B"]}.
Do not use "A" or "B" as role keys. Include only people or other actors involved in
the root situation. An addressee absent from the asserted situation is not a participant.
All referenced IDs other than A and B must appear in entities, including objects.
Use atomic_roles.x=null when no focal actor is warranted and set others=[] in that case.
Every ATOMIC role ID must appear among the participant array values.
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
For each tail give its own role-to-entity-ID map, such as {"recipient":["B"]}, and
its own atomic_roles. Array values are existing entity IDs, never role labels.
Return relation_subjects separately. If Registry requires other, select impacted
Head Other IDs. If it requires only x, select Head X. For a relation with no
role requirement, such as xReason, return an empty list. For effects, reactions, attributes,
intentions and desires, the relation subject must appear among Tail participants
in the applicable role, even when somebody else is Tail X. For xNeed an external
precondition may have a different actor and omit Head X from Tail participants.
Return only the provided JSON schema.""",
    "reasoning": """Use the claim, packet and internal knowledge only. Generated events are hypothetical.
Do not judge the claim, retrieve information, or assert private facts.

For each delivered path/version use its missing and expected_result. Bind or complete with sufficient
matched_refs; otherwise use no_match (optional legal retry), revise (different source and an action),
or suspend. Preserve conditions. Independent revise needs different anchors, a reason and explicit
conditions. On nonfinal fragments use defer for partial matches and state what is still missing.

When discover=true, compare claimed-experience access with plausible alternative access. Favor usable
undisclosed information, a private template B can confirm, or a scoped domain premise. Give clear
targets directly. Use new_paths only if allowed, with missing, expected_result and one legal action.
Do not encode the final target as an expansion. When discover=false only continue requests.

Use legal_actions and relation_definitions (anchor=Head, generated node=Tail; FGD returns slots).
Scope semantic constraints only; open actions are unscoped. Cite visible structures and commitments,
follow limits, and use distinct local_id values. Use observations with refs on nonfinal packets.
Combine fragment_context and carried_refs with current evidence. For search_support cite delivered or
carried refs also in semantic_refs and explain their concrete contribution. A bare citation uses null.""",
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
    "semantic_search": """Assess information in the supplied semantic discovery for possible counterfactual challenges. Propose distinct targets grounded in claim commitments and actual discovery references, state the information access, plausible alternative access and applicability conditions. Use only the supplied structures and internal knowledge. Hypothetical nodes do not assert events. For search_support cite delivered or carried target references and explain how they specifically support formation, or use null for a bare citation.""",
    "agent": """Assess information in the supplied semantic discovery for possible counterfactual challenges. Propose distinct targets grounded in claim commitments and actual discovery references, state the information access, plausible alternative access and applicability conditions. Use only the supplied structures and internal knowledge. Hypothetical nodes do not assert events. You control the next action. Keep an evolving concise memory, reflect and revise failed plans, and freely propose direct or tool-supported targets. Request one legal ATOMIC/FGD action or inspect one existing graph node for a fuller view. The tools and cache are shared with other search methods. Return null for both when finished. Use legal_actions with relation_definitions (anchor is Head and its output is Tail).
Use search_support only for delivered or carried refs that concretely support a target, and briefly state their role; otherwise use null.
On nonfinal fragments, return useful observations with refs, and wait before choosing the next action.
Use fragment_context to combine prior evidence with current evidence.""",
}

# Shared semantic-discovery guidance for packetized results.
PROMPTS["semantic_search"] += (" On nonfinal fragments, record useful observations with evidence refs. "
                               "Combine fragment_context with the current packet when available.")
