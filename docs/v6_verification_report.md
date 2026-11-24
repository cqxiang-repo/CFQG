# V6 actual verification results

Date: 2026-11-24 (Asia/Shanghai). Source baseline: de8fc3c. Software 4.0.0; internal protocol auto_objective_v4 / frame_guided_v4.

## Commands and observed results

| Check | Observed result |
|---|---|
| `python -m compileall -q src scripts tests` | exit 0 on Python 3.13.12 |
| `python scripts/run_tests.py` | 19/19 passed; exit 0; final suite duration 8.601 s |
| Original isolated golden case | passed through test_19; only one historical case executed |
| Python 3.10 syntax compatibility | ast.parse feature_version=(3,10), all active source/scripts/tests, passed within test_05; not a claim of execution on that interpreter |
| `python scripts/run_claims.py --config config.v4.mock.local.json --mock --all --check-config` | exit 0; configuration, exact asset hashes and claim-only dataset validated; no API request |
| `python scripts/run_claims.py --config config.v4.mock.local.json --mock --all --output runs/auto_objective_v4/v6_delivery_mock_verified_20261124` | exit 0; three complete successful claim flows |

The unchanged runner maximum is 20. There are 19 top-level tests, with one isolated golden child (20 individual cases if counted separately). Tests were rewritten in place in scope, not expanded into the old 97-case suite. Intermediate failures were fixed and rerun: the initial Mock classmate frame used a singular evoking span for a plural token; the final fixture uses the literal source span. Manual artifact inspection also caught and fixed a generic car template for the feedback fixture before the final run.

## Final complete Mock evidence

Run: `runs/auto_objective_v4/v6_delivery_mock_verified_20261124/`.
Portable full graph/slots/evaluations/families/templates/metrics: `examples/mock_v4_complete.json`.
The local full run contains `report.md`, `results.csv`, `all_challenges.jsonl`, manifests, individual call prompts/responses, events and checkpoints.

| Claim | Predicted objective | Expansion attempts | Accepted nodes | Raw/unique slots | Families | Generation attempts/format successes | Simulated calls |
|---|---|---:|---:|---:|---:|---:|---:|
| I gave you feedback. | veracity | 12 | 2 | 1/1 | 1 | 1/1 | 19 |
| I helped you revise your paper. | veracity | 12 | 3 | 2/2 | 1 | 1/1 | 19 |
| We were classmates in elementary school. | identity | 12 | 4 | 1/1 | 1 | 1/1 | 20 |

Total: 58 simulated calls, 36 expansion attempts, 4 candidate slots, 3 Families, 3 templates. Calls by stage: initialization 3, decomposition 10, expansion 36, feasibility 3, family 3, generation 3. Actual API requests: 0. Provider token usage is unobserved for all 58 calls; zero token counters are not measured model consumption, and estimated cost is null. There was no actual provider bill.

The revision flow initializes one proposition with A=helper/B=beneficiary, creates two directly anchored refinement slots across assistance and document_revision frames, registers B's paper as an Entity Node, completes Random exploration, evaluates both slots, assigns them to one Family, and supplies BOTH members to Generation. The Mock selects C2 and returns:

```text
selected_candidate_id: C2
template: You helped revise the [B_FILL_FALSE_DETAIL] part of my paper, right?
verifier_fill_rule: B inserts an aspect B independently confirms was not addressed by the claimed revision help.
illustrative_example: You helped revise the acknowledgments part of my paper, right?
```

## Failure, recovery and state coverage

Tests exercise a failed 10-candidate batch, one same-batch retry, one split into 5+5 with a failed left child, and a separate successful singleton: exactly 5 calls, six successful results and five reported unresolved IDs. An independently failed singleton makes exactly two attempts. All calls are traced through LLMClient, including simulated transport errors. No recursive retry or splitting occurs.

Incremental Family tests process 23 candidates in 10/10/3 batches and reuse F1 across all three. Other checks cover local N-ID first-use mapping, malformed partitions, deterministic context halving, oversized-singleton failure, a saved first Family batch before a failed second one, postprocess recovery without new search/evaluation calls, and chained partial recovery. Global exact duplicate templates are flagged and retained.

Status checks distinguish success, partial (including success+abstention), all_abstained, failed, no_candidate_slots and no_feasible_family. Old contracts are read-only on replay; cross-contract resume/recovery/postprocessing and old cache fields are rejected.

## Conclusions that remain unverified

No real API request or paid pilot was performed. No real participant experiment or human evaluation was performed. Therefore objective accuracy, frame/FE appropriateness, entity suitability, slot usefulness, ATOMIC relation direction, Family semantic equivalence, naturalness of templates and empirical discrimination remain unverified model/method properties. Model yes/no labels are proposals, not ground truth. Illustrative examples are unverified values; B must choose and independently confirm an incorrect detail before using a template.

This delivery establishes engineering contracts only. Subsequent semantic/quality comparisons are separate work; this change does not add a new research module or impose a new FE/Entity main-study evaluation.

## Desktop delivery and migration

The original desktop `CQFG_code_1106V1` directory was checked against baseline files before synchronization: no local edit conflicts and no missing baseline files. 64 changed paths were synchronized, with 38 prior files backed up under `repair_backups/2026-11-24-before-frame-guided-v4/`.

The existing 48-record dataset included old labels/source metadata. It remains byte-for-byte unchanged. An explicit separate projection, `data_local/claims_v4.jsonl`, retains only the same claim IDs and texts; a private provenance JSON records its source hash. New `config.v4.local.json` preserves the old API/model settings and references that claim-only file. Old `config.json` and `config.v3.local.json` remain intact. The private dataset, configs, backup and full run are not committed.

Desktop `python scripts/run_claims.py --check-config` (using the corrected default entry point) exited 0: 48 claims, sample size 3; credentials/config/assets/data validated, no request sent. Desktop compileall exited 0. An initial concurrent import/config check and compile raced on two Windows pycache rename operations; sequential compile completed successfully. The repository clone compilation also exited 0.

The full final Mock directory and its exact ignored `config.v4.mock.local.json` were copied to the desktop under the separate V4 output root. Historical V3 experiments/caches/reports were not overwritten. [Raw final suite output](v6_test_output.txt) is included for inspection.
