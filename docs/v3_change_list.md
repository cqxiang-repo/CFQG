# Complete V3 modification list

Baseline: fix/random-objective-contracts @ 1fd811ea45d765c01c616f6deef71fc7e54031ec. A=added, M=modified, D=removed from active V3 tree. All removed legacy code/assets/tests remain in the original Git commit and immutable legacy ZIP. Historical datasets, experiment caches/runs/reports are unchanged.

## Project root

| Status | File |
|---|---|
| M | README.md |
| A | delivery_manifest_v3.json |
| M | pyproject.toml |

## Configuration and Registry

| Status | File |
|---|---|
| M | config.example.json |
| D | config.legacy_v1.json |
| D | config/atomic_registry_legacy_v1.json |
| D | config/atomic_registry_v1_1.json |
| A | config/atomic_registry_v3_en.json |
| A | config/v3_assets.json |

## Documentation and evaluation

| Status | File |
|---|---|
| A | docs/v3_change_list.md |
| A | docs/v3_detailed_implementation_spec.md |
| A | docs/v3_implementation_acceptance.md |
| A | docs/v3_prompt_budget.json |
| A | docs/v3_schema.json |
| A | docs/v3_schema_and_formats.md |
| A | docs/v3_verification_report.md |
| A | evaluation/v3_pilot_checklist.md |

## Examples

| Status | File |
|---|---|
| A | examples/claims_v3.jsonl |
| A | examples/mock_v3_complete.json |

## Legacy archive

| Status | File |
|---|---|
| A | legacy/README.md |
| A | legacy/scoped_targets_v3_snapshot.zip |

## Prompts

| Status | File |
|---|---|
| D | prompts/decomposition_system.txt |
| D | prompts/decomposition_user.txt |
| D | prompts/expansion_system.txt |
| D | prompts/expansion_user.txt |
| D | prompts/family_system.txt |
| D | prompts/family_user.txt |
| D | prompts/feasibility_system.txt |
| D | prompts/feasibility_user.txt |
| D | prompts/generation_system.txt |
| D | prompts/generation_user.txt |
| D | prompts/initialization_system.txt |
| D | prompts/initialization_user.txt |
| D | prompts/legacy_v1/decomposition_system.txt |
| D | prompts/legacy_v1/decomposition_user.txt |
| D | prompts/legacy_v1/expansion_system.txt |
| D | prompts/legacy_v1/expansion_user.txt |
| D | prompts/legacy_v1/family_system.txt |
| D | prompts/legacy_v1/family_user.txt |
| D | prompts/legacy_v1/feasibility_system.txt |
| D | prompts/legacy_v1/feasibility_user.txt |
| D | prompts/legacy_v1/generation_system.txt |
| D | prompts/legacy_v1/generation_user.txt |
| D | prompts/legacy_v1/initialization_system.txt |
| D | prompts/legacy_v1/initialization_user.txt |
| A | prompts/v3/decomposition_system.txt |
| A | prompts/v3/decomposition_user.txt |
| A | prompts/v3/expansion_system.txt |
| A | prompts/v3/expansion_user.txt |
| A | prompts/v3/family_system.txt |
| A | prompts/v3/family_user.txt |
| A | prompts/v3/feasibility_system.txt |
| A | prompts/v3/feasibility_user.txt |
| A | prompts/v3/generation_system.txt |
| A | prompts/v3/generation_user.txt |
| A | prompts/v3/initialization_system.txt |
| A | prompts/v3/initialization_user.txt |

## Scripts

| Status | File |
|---|---|
| M | scripts/migrate_config.py |
| D | scripts/recover_family_order.py |
| M | scripts/recover_postprocess.py |
| M | scripts/replay_prefix.py |
| M | scripts/run_tests.py |

## Runtime Python

| Status | File |
|---|---|
| M | src/cfqg/__init__.py |
| M | src/cfqg/admission.py |
| D | src/cfqg/allocate.py |
| M | src/cfqg/candidate_pool.py |
| D | src/cfqg/challenge_checks.py |
| M | src/cfqg/cli.py |
| M | src/cfqg/config.py |
| M | src/cfqg/dataset.py |
| M | src/cfqg/decompose.py |
| M | src/cfqg/entities.py |
| M | src/cfqg/expand.py |
| M | src/cfqg/families.py |
| D | src/cfqg/family_duplicates.py |
| M | src/cfqg/feasibility.py |
| M | src/cfqg/generate.py |
| M | src/cfqg/graph_store.py |
| M | src/cfqg/initialize.py |
| M | src/cfqg/logging.py |
| M | src/cfqg/metrics.py |
| M | src/cfqg/migrate.py |
| M | src/cfqg/mock.py |
| M | src/cfqg/objectives.py |
| M | src/cfqg/parsers.py |
| M | src/cfqg/pipeline.py |
| M | src/cfqg/prompts.py |
| M | src/cfqg/recover.py |
| M | src/cfqg/registry.py |
| M | src/cfqg/replay.py |
| M | src/cfqg/report.py |
| M | src/cfqg/schema.py |
| D | src/cfqg/scope.py |
| M | src/cfqg/search.py |
| M | src/cfqg/source_metrics.py |
| M | src/cfqg/target_context.py |

## Tests

| Status | File |
|---|---|
| D | tests/_support.py |
| D | tests/fixtures/v1_seed42_actions.json |
| D | tests/test_cli.py |
| D | tests/test_graph_registry.py |
| D | tests/test_http_client.py |
| D | tests/test_objectives_targets.py |
| D | tests/test_parsers.py |
| D | tests/test_pipeline.py |
| D | tests/test_recovery.py |
| D | tests/test_scoped_semantics_metrics.py |
| D | tests/test_search_recovery_v2.py |
| D | tests/test_semantic_contracts.py |
| A | tests/test_v3.py |
