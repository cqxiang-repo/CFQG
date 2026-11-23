# Random foundation repair design (2026-11-23)

Baseline: bbd5214e4994eef254b96a31e796830564dd200b. Source: the supplied Chinese review checklist. The document is a requirements/reference input; its embedded request to run scientific experiments does not supply human labels or authorize fabricated results.

## Frozen boundaries
Input is claim plus explicit identity/veracity objective; never infer objective from B. No hidden narrative reaches inference. Preserve 23 registry relations, 22 searchable propositions, filler-only isFilledBy, uniform legal-action sampling, training-free execution, one expansion request per action, no online semantic judge, no sampled slot facts and no new knowledge/ToM edges. All ATOMIC descendants are hypothetical.

## Implementation sequence and acceptance map

| Items | Files / interface | Protocol change | Verification |
|---|---|---|---|
| P0-02/03, P1-06/07 | entities, parsers, initialize, search; typed span mentions, explicit roles and affected participant | Initialization/Expansion v2; retain legacy assets | T05/T09/T10, passive/Chinese/third-party roles and subtype tests |
| P0-04/05/06, P1-08/17 | registry target kinds; admission semantic status; node modality; no-tail result | Expansion v2, NO_EXPANSION | T03/T04/T07/T08/T11; reject known violations, flag uncertainty |
| P0-01/07/09, P1-13 | dataset/config/manifest; FeasibilityResult and VerificationTarget with objective, scope, provenance, conditions and reference status | Feasibility v2 and cache namespace | T01/T02/T13, no hidden metadata leakage, objective/cache isolation |
| P0-08, P1-09/10/11 | families/generate/allocate/report; target-aware prompts, separate format/semantic/falsity fields and diversity counts | Family input and Generation input v2 | T14/T18, malformed/misaligned/multiple-premise checks |
| P1-04/05 | graph candidate metadata, filled anchors and configurable direct claim anchors | Candidate v2; graph edges unchanged | T06, empty-frontier and filled-vs-unresolved tests |
| P1-01/14/15 | SearchPolicy.select_action; attempt counts; configurable budgets/default 12/2/1 | Event/manifest v2, no additional LLM calls | T15/T16, same pool/RNG sequence, no-tail/failure budgets, repeat sampling |
| P1-02/03/16 | graph context/duplicate reports; provenance-preserving exact evaluation dedup; metrics and replay | Candidate/context/metrics metadata | T12; multi-root context, checkpoint and duplicate tests |
| P1-12 | explicit postprocess-only recovery from saved graph/RNG and successful cached responses | Recovery command and audit record | T17, failed feasibility/family recovery without expansion calls |
| P2-01..11 | evaluation fixtures/rubric and protocol manifest/report documentation | Separate human-pilot artifacts | No scientific performance claim from mock; real API/human validation explicitly pending |

## Compatibility
Save original prompts/registry and explicit legacy_v1 config. objective_v2 uses a new cache namespace and protocol identifier. Default action sampling and request budget remain 12/2/one tail/one attempt. Higher budgets and repeated action sampling are explicit recorded ablations. Semantic changes can change graph outputs and therefore later action pools; same pool and RNG must preserve the old uniform selector sequence.

## Validation and delivery
Run original and new offline regression suites, both objectives end to end with synthetic responses, replay and recovery failure injection, and CLI checks. Code/software contracts and mock flow are separate from semantic correctness, conditional applicability, confirmed falsity and discriminability. Human pilot data, agreement and paid live-model experiments remain unverified unless actually collected. Push a dedicated branch and open one reviewable PR with staged commits. Synchronize changed source/assets/docs/tests into the requested local directory, preserving config.json/cache/runs.
