# CFQG V3

Claim → auto Objective + Initial Nodes → Constitutive Decomposition / Random ATOMIC Node Search → Slot Pool → Feasibility → global Family → one English Challenge per Family.

Normal input needs only claim_id + claim. Initialization predicts identity/veracity/ambiguous in the same request that extracts propositions. Dataset verification_objective labels become evaluation-only gold_verification_objective; they never enter inference prompts. Ambiguous predictions save Initialization and stop without a default objective or challenge.

## Run without API charges

```powershell
python -m compileall src scripts tests
python scripts/run_tests.py
python scripts/run_claims.py --config config.example.json --mock --input examples/claims_v3.jsonl --all
```

The suite has 19 focused cases (never more than 20). The legacy entry runs only one original golden test in an isolated snapshot, not the historical 97-test suite. Mock responses are synthetic protocol fixtures and do not measure semantic quality.

## Create a separate real configuration

```powershell
python scripts/migrate_config.py --source config.json --output config.v3.local.json
python scripts/run_claims.py --config config.v3.local.json --check-config
```

Migration copies API/model/temperature and explicit search budgets into a NEW V3 configuration. It preserves the old config.json. Alternatively copy config.example.json into config.v3.local.json and fill api/model settings. These local files are Git-ignored. Real API keys can also be provided through CFQG_API_KEY.

A later real execution costs money and was NOT run during this delivery:

```powershell
python scripts/run_claims.py --config config.v3.local.json --input examples/claims_v3.jsonl --sample-size 2
```

Input JSONL:

```json
{"claim_id":"CAMP_01","claim":"I went camping last Wednesday."}
```

Optional verification_context must be actual supplied dialogue/task context, not a gold label or hidden source narrative. There is no --objective flag or default_verification_objective. Existing datasets are left unchanged; old labels are renamed in memory at import.

## Method contract

- protocol_version=auto_objective_v3; contract_revision=minimal_prompt_v3; software 3.0.0.
- The 12 supplied prompts are under prompts/v3. The unmodified English Registry is config/atomic_registry_v3_en.json (23 relations; 22 searchable, isFilledBy filler-only). config/v3_assets.json validates their semantic digests without searching prompts for protocol markers.
- Initialization emits only Objective and situation/state propositions. Entity spans/types come from the same Decomposition request as four-column Core FEs. No entity extraction, objective prediction or semantic scoring request is added.
- Node and Entity Node are search sources. Slot is a terminal candidate variable, never an action source. All ATOMIC descendants stay hypothetical. Attempts, wishes, negation and reports remain in text and creation paths; obsolete flat modality fields are removed.
- Defaults remain 12 Expansion requests, depth 2, 16 Decomposition requests, one tail/request and one attempt/action. Random uses one rng.choice on sorted legal actions. NONE, API/format errors and admission rejections consume budget. No online judge, training, new relation or search policy.
- Default candidates are partial_slot/unresolved_slot only. include_filled_anchors=false; true enables the explicit contrast ablation. No Node/Entity/direct-claim fallback enters Feasibility. Empty Slot Pool reports no_candidate_slots.
- Feasibility emits six fields; potentially_checkable is the program's AND of three labels and nonempty conditions. This is not verified truth or discrimination.
- Family emits four fields and exactly partitions eligible candidates. Its representative is the earliest eligible member in candidate input order. Member conditions are never unioned into a Family requirement.
- Every discovered Family gets exactly one Generation request, in group order, with only its representative target/conditions. No K, shuffle, variants, family history or extra dedup judge. NO_CHALLENGE is abstained, not success. Exact global duplicates are retained and flagged.

## Outputs and recovery

New default output/cache roots are runs/auto_objective_v3 and cache/auto_objective_v3/feasibility. API requests, simulated calls, missing usage, per-stage input/output tokens and estimates are distinguished. Without provider usage/pricing, costs are unknown; mock produces no actual API bill.

Manifest metrics include initial_nodes, atomic_attempts, accepted_nodes, slots_raw/slots_unique, feasibility_evaluated, potentially_checkable_count, family_count, generation_attempts, generation_format_success, generation_abstained, generation_failed and global_exact_duplicates. semantic_verified_count stays 0 and empirical_discriminability stays null until independent evaluation exists. Multiple candidate IDs are not claimed to be semantically independent targets.

```powershell
python scripts/replay_prefix.py --config config.v3.local.json --run PATH_TO_ATTEMPT --steps 3 6 9 12
python scripts/recover_postprocess.py --config config.v3.local.json --run FAILED_ATTEMPT --output NEW_RECOVERY_DIRECTORY
```

Add --mock for Mock sources; prefix --postprocess uses new model requests and costs money unless --mock. Postprocess-only recovery reuses search and validated results, records new/historical costs separately, and never overwrites the source attempt. --resume requires the same contract/config/assets. --resume --retry-failed creates a new complete attempt, distinct from postprocess recovery.

Old experiments, caches and reports are not rewritten. Legacy read-only prefix export retains original raw fields and explicitly labels its source protocol; cross-contract postprocessing is refused. Historical code/prompts/tests are in legacy/scoped_targets_v3_snapshot.zip and Git commit 1fd811e. Legacy is not loaded into the V3 Schema.

## Delivery evidence

- [Implementation order and acceptance](docs/v3_implementation_acceptance.md)
- [Complete changed-file list](docs/v3_change_list.md)
- [New Schema](docs/v3_schema.json) and [old/new format comparison](docs/v3_schema_and_formats.md)
- [Full Mock claim/graph/slots/family/challenge/cost example](examples/mock_v3_complete.json)
- [Compilation and test results](docs/v3_verification_report.md)
- [Static prompt budget comparison](docs/v3_prompt_budget.json)
- [Unperformed real API and human evaluation checklist](evaluation/v3_pilot_checklist.md)

Historical verification_report.md and scoped_contract_revision.md describe the previous revision; use the V3 documents above for current behavior.
