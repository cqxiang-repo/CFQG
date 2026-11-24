# Current six-stage contract mapping

All 12 files under `prompts/` are copied byte-for-byte from the supplied ZIP. Version identifiers are metadata, never injected into prompts. `config/assets.json` checks their canonical digests and records the source ZIP SHA256. No legacy parser fallback exists.

| Stage | User render inputs | Strict response / Python result |
|---|---|---|
| initialization | original_claim | OBJECTIVE(type identity/veracity), exactly NODE 1(predicate,text,kind,x,o,participant_roles); InitializationResult has no relations |
| decomposition | original_claim,text,kind,predicate,source_status,optional_discovery_path | FRAMES(local ID,name,evoking span,meaning); FRAME_ELEMENTS(frame ID,role,value/none,meaning); OPEN_SLOTS(anchor,origin,target,known constraint); ENTITIES(verbatim phrase only) |
| expansion | original_claim,source_node_text,source_node_kind,participant_bindings,source_status,discovery_path,relation_name,relation_description,relation_constraints,allowed_target_kinds | EXPANSION(text,kind,x,o,participant_roles), or entity EXPANSION(text,kind), or NO_EXPANSION(reason) |
| feasibility | original_claim,verification_objective,candidate_blocks | ordered C-ID blocks(target,relevant,checkable,counterfactual_usable,reason); three booleans aggregated in Python |
| family | original_claim,verification_objective,existing_family_blocks,candidate_blocks | ASSIGNMENTS(C-ID,F-ID or N-ID) and NEW_FAMILIES(N-ID,description); exact ordered coverage; stable global IDs |
| generation | original_claim,verification_objective,family_description,member_candidate_blocks | CHALLENGE(selected_candidate_id,template,verifier_fill_rule,illustrative_example) or NO_CHALLENGE(reason) |

Every stage has `<stage>_system.txt` and `<stage>_user.txt`. Prompt hashes, versions, call IDs and raw responses are logged. Feasibility initial/retry/split phases and incremental Family new/reused counts are events.

## New stored records

`Node.roles` stores `x`, `others`, and open `semantic_roles`. There is no entity subtype. `FrameDefinition` and `FrameElement` have node-local F IDs. `OpenSlotSpec` references an existing element; the graph gives it a stable S ID, source Node and step. `Candidate` carries target, constraint, frame ID, anchor role, origin/source_type, epistemic source and FULL path, with aggregated original IDs after exact dedup. `Candidate.anchor` is a derived property, not an independent duplicate field.

`FeasibilityResult.potentially_checkable` is computed. `ChallengeFamily` stores only id,description,members. `Challenge` has nullable selected_candidate_id for abstention/failure, B-fillable template, fill rule, illustrative example and explicit generation/format/review metadata. [Schema examples](schema_examples.json) contain one successful JSON record for every dataclass.

## Format checks versus semantic assumptions

Parser checks cover blocks/order/columns/IDs, literal frame/entity anchoring, slot references/origin consistency, booleans, selected membership and placeholder structure. FE paraphrase/reference bindings are not exact-span judged. Semantic roles, frame appropriateness, slot usefulness, relation direction and natural counterfactual wording remain model proposals. No regex, keyword lexicon, Frame Bank, fixed primitive set or additional LLM Judge claims to establish those meanings.

Decomposition execution errors yield failed/partial status and retain node/call/error provenance; budget skips are counted separately. Illustrative examples must preserve the template prefix/suffix with a nonblank inserted value. Recovery reuses only successful outputs with unchanged Family ID/description/members and candidate contents, under the same config/model/prompt contract; new calls and reused results are counted separately.
