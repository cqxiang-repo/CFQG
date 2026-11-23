# Checklist implementation status

Protocol: objective_v2. Legacy reproduction assets/config are retained separately. The supplied document guided implementation; its requested scientific pilot is distinguished from software work and has not been fabricated.

| Checklist | Implementation / evidence |
|---|---|
| P0-01 | explicit dataset objective/default provenance; manifest, feasibility cache, Targets, Family, generation and reports; T01/T02/T13 tests |
| P0-02 | typed entity spans/subtypes in existing initialization/expansion calls, span/participant/time guards, vocabulary fallback on legacy/Core FE; T05/T10 |
| P0-03 | explicit current-text x/o, third-party IDs, passive/direction checks; role-ambiguous text remains unverified; no inherited A/B role recovery in v2 outputs |
| P0-04 | semantic allowed_target_kinds for all 23 relations; structural admission rejection before graph insertion; T03/T04 |
| P0-05 | deterministic kind/modal/affected-role/action-vs-reaction/later-subevent checks, accepted uncertain/rejected/not-applicable status; not an entailment oracle |
| P0-06 | formal NO_EXPANSION reason, no node, tried action/call/metrics retained; T11/T16 |
| P0-07 | objective-aware potential feasibility, concrete conditions/construction basis/generic_only/reference_status, no assumed condition fulfillment |
| P0-08 | generation permits one targeted hypothetical event/communication bridge under explicit conditions; no asserted private truth; T14 and prompt review; live natural-language quality pending |
| P0-09 | separate VerificationTarget with objective, source IDs/paths/provenance, scope/conditions/reference status and epistemic/modality metadata |
| P1-01 | default one try/one tail unchanged; explicit attempt_index and max_attempts_per_action ablation; distinct-tail and failed/NONE budget tests |
| P1-02 | creation path remains a forest; initial asserted structural relations separately exposed to expansion and candidate/feasibility context; reciprocal/during test |
| P1-03 | exact/near duplicate node flags; independent generated nodes retained; exact evaluation pool preserves all source paths; near duplicates never merged; T12 |
| P1-04 | filled FE contrastable_anchor with claim_asserted_value/hypothetical_value/unverified_value according to source; unknown Slots remain partial/unresolved only; T06 |
| P1-05 | configurable direct_claim_anchor fallback, or explicit empty pool; root-only policy test |
| P1-06 | anchored role IDs, affected_participant source constraint, unresolved other invalid for v2 social eligibility; T09 |
| P1-07 | one subtype ontology, tool -> artifact -> object, all declared runtime subtypes represented and tested |
| P1-08 | asserted/hypothetical node/candidate status, local modality with provenance-only inherited_scope (uncertain continuation), no completed-event inference; T03/T07/T08 and descendant test |
| P1-09 | Family input includes objective, target, conditions and construction basis; exact member partition remains enforced; real clustering correctness pending |
| P1-10 | fill_k versus distinct_families mode, discovered/selected Family counts, selected Target/Candidate counts and reuse counts; T18 |
| P1-11 | format_success separated from alignment/single-premise/containment/falsity and semantic status; conservative checks reject/flag obvious issues, never automatically certify semantic success |
| P1-12 | explicit recover_postprocess CLI, saved graph/RNG + validated successful results, immutable source history, full recovery cost lineage; T17 |
| P1-13 | versioned cache key includes objective, complete candidate context/provenance paths, prompt/model/sampling/endpoint; strict cache validation; T13 |
| P1-14 | SearchPolicy/RandomPolicy shared selector; configurable v2 budget/depth/decomposition; frozen legacy bounds; golden sequence T15 |
| P1-15 | common single-action request loop; policy cannot select outside legal pool; NONE/failures charged; T16; other policies intentionally not implemented |
| P1-16 | attempted/accepted/no_tail/rejected/failed, depth/relation, duplicate/decomposition/candidate/cost metrics; replay produces objective-aware prefix Target/Family results on demand |
| P1-17 | fixed counterexamples, original V1 golden fixture and eight input-only cases; real-output manual review set pending, not substituted with mocks |
| P2-01..11 | examples and separate human rubric/blank labels; manifest protocol/seed/model/reasoning/prompt/registry/budget, objective-stratified reports, explicit >12/depth3 ablations; human collection/agreement/live multi-seed experiments remain pending |

All graph edges remain initial_structural, atomic and entity_reference, with Core FE slots stored separately. No new ToM/Knows/CommunicatedTo graph is added. Search stays training-free uniform over legal actions; no online per-action judge or trained scheduler is introduced. No story omissions are labeled false. A potentially applicable Family/Target is a model judgment, not an independently proven verification direction.

New default config deliberately changes semantic protocol and candidate policy; legacy_v1 must be selected explicitly for reproduction. Automatic resumption of old config-hash runs across this migration is rejected. Use the original commit for old-run exact recovery, or begin a separately versioned new run. All old local credentials, cache and experiment runs are retained during synchronization.

本轮用户追加六项修复以 [scoped_contract_revision.md](scoped_contract_revision.md) 为当前接口规范；旧字段含义以其中兼容别名说明为准。
