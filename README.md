# CFQG V6 implementation (internal protocol V4)

Claim -> one initialized proposition + predicted identity/veracity -> frame-guided decomposition and Random ATOMIC expansion -> Open Slots -> Feasibility -> incremental Families -> one B-fillable English template per Family.

The V6 delivery specification deliberately names its internal protocol `auto_objective_v4` / `frame_guided_v4`, prompts directory `prompts/v4`, and software version `4.0.0`.

## Offline execution

```powershell
python -m compileall -q src scripts tests
python scripts/run_tests.py
python scripts/run_claims.py --config config.example.json --mock --all
```

The suite contains 19 tests. The unchanged maximum is 20; one test runs one isolated historical golden case (20 cases if its inner case is counted separately). No old full suite is run. Mock results verify engineering contracts, not model semantics or discrimination.

## Configuration and input

```powershell
python scripts/migrate_config.py --source config.v3.local.json --output config.v4.local.json
python scripts/run_claims.py --config config.v4.local.json --input examples/claims_v4.jsonl --check-config
```

Migration writes a separate file, preserves API/model/sampling and explicit budgets, and leaves the source untouched. Both script and module entry points default to `config.v4.local.json`. A real execution is a separate action and incurs provider charges. No real API experiment was performed for this delivery.

Normal records have exactly two runtime fields:

```json
{"claim_id":"C001","claim":"I helped you revise your paper."}
```

TXT lines receive generated IDs. Unknown dataset keys are errors, including old objective labels, hidden context and annotations. Existing datasets are not rewritten: export an explicitly curated claim-only copy before using an old labeled dataset. No human Objective input or third Objective is accepted.

## Method and output contract

- Initialization predicts `identity` for identity/acquaintance/shared-relationship claims and `veracity` for asserted actions/experiences. It emits exactly one root; scope remains in the proposition text. Semantic participant roles are open-domain. ATOMIC `others` denotes explicitly involved people, not every possessor.
- One Decomposition request returns FRAMES / FRAME_ELEMENTS / OPEN_SLOTS / ENTITIES. These are local open-domain frames, not official FrameNet classifications. Only OPEN_SLOTS create candidates: `unexpressed_element` or `anchored_refinement`. Entities have literal spans and no fixed subtype taxonomy.
- Search sources are Nodes, including Entity Nodes; Slots never enter the action pool. The same 23 Registry relations remain (22 searchable; `isFilledBy` filler-only). Uniform Random selects from sorted legal actions. Defaults remain 12 expansions, depth 2, one tail/request, 16 decomposition calls and at most one decomposition per proposition. Failure/NONE consumes the expansion budget. No semantic keyword judge or extra LLM stage was added.
- Every ATOMIC descendant remains hypothetical. Full creation paths and Frame/FE anchors are retained; exact dedup never collapses distinct paths. Filled-anchor ablation is rejected by the new runtime; its historical implementation remains available in the old commit.
- Feasibility returns five fields. `potentially_checkable` is the AND of `relevant`, `checkable`, and `counterfactual_usable`. Default batches of 10 get one visible same-batch retry, then at most one split into two single-attempt halves. A failed singleton gets at most two attempts. Only successful results are cached; unresolved IDs are reported separately and never treated as rejected or eligible.
- Incremental Family batches default to 10. Each sees all prior Family IDs/descriptions. Local N IDs become stable global F IDs in first-use order. Oversized batches deterministically halve without dropping existing descriptions; an oversized singleton fails explicitly. A format/API failure stops clustering and preserves its successful prefix.
- Each Family receives exactly one Generation call containing ALL eligible members. The model selects a member in that call. Outputs are `selected_candidate_id`, `template`, `verifier_fill_rule`, and `illustrative_example`, or an explicit abstention. Templates contain exactly one `[B_FILL_FALSE_DETAIL]`; B must enter a value independently known to be false. Examples are illustrations and have no certified truth value. Exact duplicate templates are retained and flagged.
- CSV / JSONL / Markdown export these new fields. No old premise/question or Gold-accuracy columns remain. Mixed generation success/abstention/failure is `partial`; all-abstained, all-failed, zero-slot and all-rejected cases are distinct. Any unresolved Feasibility IDs force `partial` (or `failed` if none were evaluated).

## Data isolation and recovery

New output root: `runs/auto_objective_v4`; new cache root: `cache/auto_objective_v4/feasibility`. Prompt and Registry hashes are checked against `config/v4_assets.json`. Version/hash/mode/config guards reject cross-contract resume or postprocessing. Older outputs, caches, reports and local configurations remain unchanged; old V3 code is accessible at commit `de8fc3c`.

```powershell
python scripts/replay_prefix.py --config config.v4.local.json --run ATTEMPT --steps 3 6 9 12 --mock
python scripts/recover_postprocess.py --config config.v4.local.json --run FAILED_OR_PARTIAL_ATTEMPT --output NEW_DIRECTORY --mock
```

Use `--mock` only for Mock source runs. Prefix `--postprocess` makes new model calls. Postprocessing recovery reuses the saved graph and validated evaluations, preserving the original attempt. If eligibility is unchanged it resumes the saved Family prefix; if failed Feasibility candidates become eligible it reclusters the complete eligible sequence in the NEW recovery attempt. Unchanged successful generations are reused only after Family ID/description, member set, candidate contents and the stricter challenge format pass validation. Failed and abstained generations are retried; changed Family inputs force a fresh call. Reuse provenance is saved in `generation_reuse.jsonl`, and old successes remain unchanged. New and historical costs are recorded separately. `generation_attempts` and `generation_format_success` count new calls/results; `generation_reused_count` counts reused successes, and `challenges_format_successful` includes both. Decomposition failures force failed/partial status; budget skips are reported separately. `--resume --retry-failed` creates a fresh complete claim attempt instead.

Calls, actual API requests, stage tokens, missing usage and unknown cost estimates are distinct. Mock tokens of zero are counters, not measured provider usage. `semantic_verified_count=0` and `empirical_discriminability=null` deliberately make no quality claim.

## Delivery evidence

- [Supplied V6 specification](docs/v6_implementation_spec.md)
- [Full changed-file list](docs/v6_change_list.md)
- [Six-stage protocol mapping](docs/v6_protocol_mapping.md)
- [Dataclass field schema](docs/v6_schema.json) and [12 JSON examples](docs/v6_schema_examples.json)
- [Ordered implementation acceptance](docs/v6_acceptance.md)
- [Actual test and Mock results](docs/v6_verification_report.md)
- [Complete three-claim Mock artifact](examples/mock_v4_complete.json)

Historical V3 docs/assets/examples are retained for reference and describe the old contract. No real API run or human evaluation is reported as completed, and this change does not introduce a new research evaluation module.

Latest engineering corrections and their verification: [V6 review follow-up](docs/v6_review_fixes_1322e510.md).
