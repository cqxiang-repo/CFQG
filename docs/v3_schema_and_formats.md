# V3 Schema and exact protocol formats

The authoritative complete field/type list is v3_schema.json, generated from the new runtime dataclasses. No in-process legacy aliases, modality taxonomy, test_mechanism, source_origin, variant_index, K, Family history, duplicated Objective fields or unioned Family conditions remain.

| Stage | Previous contract | V3 model output |
|---|---|---|
| Initialization | Manual Objective + expanded Node fields | OBJECTIVE(type=identity/veracity/ambiguous), then NODE(predicate,text,kind,x,o), optional RELATIONS |
| Decomposition | FRAME/CORE_FE; entities extracted elsewhere | FRAME(name), CORE_FE(role/status/value/meaning), ENTITIES(verbatim span/entity_type) |
| Expansion | Extra entity/modality fields | Situation/state: text/kind/x/o/affected_participant; entity: text/kind/entity_type; or NO_EXPANSION(reason) |
| Feasibility | Large repeated objective/target/source object | target/relevant/verifier_can_check/false_premise_possible/conditions/reason; program computes potentially_checkable |
| Family | Experience, mechanisms and condition union | tested_relation/variable/false_premise_pattern/members; program stores representative_candidate_id |
| Generation | K=3, variants and per-Family history | CHALLENGE(false_premise,question) or NO_CHALLENGE(reason); one request per Family, English |

New Python records:

- Node: identity/text/kind/predicate/roles, optional entity_type, asserted/hypothetical status, search depth/step/creation and decomposition state. Scope remains in proposition text and creation path.
- CoreFE and EntityMention: four FE fields and two entity fields from Decomposition. Slot contains only unresolved/partial roles and their source node.
- Candidate: role/meaning/value_hint, slot/source-node IDs, source_type, discovery_path, epistemic_status and discovery step; original_candidate_ids/source_slot_ids retain exact-dedup origin lookup. There is no stored full Candidate JSON in model inputs.
- FeasibilityResult: candidate_id, six model fields, and computed potentially_checkable. No valid alias, target ID count, empirical flag or repeated objective.
- ChallengeFamily: ID, four model fields, representative_candidate_id. No experience/conditions/objective duplicates.
- Challenge: claim/family/representative IDs, status, two English fields, abstention/error/call metadata, format flag, requires_verifier_confirmation, global exact-duplicate references, warnings and not_assessed semantic status.

## Supplied prompt paths

All below are exact supplied files, not edits of their contents. Prefix on the user machine:
C:/Users/chen/Desktop/第二篇-陷阱题自动生成/CQFG_code_1106V1/

| Stage | System | User |
|---|---|---|
| Initialization | prompts/v3/initialization_system.txt | prompts/v3/initialization_user.txt |
| Decomposition | prompts/v3/decomposition_system.txt | prompts/v3/decomposition_user.txt |
| Expansion | prompts/v3/expansion_system.txt | prompts/v3/expansion_user.txt |
| Feasibility | prompts/v3/feasibility_system.txt | prompts/v3/feasibility_user.txt |
| Family | prompts/v3/family_system.txt | prompts/v3/family_user.txt |
| Generation | prompts/v3/generation_system.txt | prompts/v3/generation_user.txt |

Registry: C:/Users/chen/Desktop/第二篇-陷阱题自动生成/CQFG_code_1106V1/config/atomic_registry_v3_en.json
Asset digests: config/v3_assets.json. Full provenance/parameters/hashes stay in local logs; compact_candidate_context supplies only semantic task context to models.
