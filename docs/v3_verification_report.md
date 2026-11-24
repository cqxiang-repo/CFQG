# V3 verification report — 2026-11-24

Software 3.0.0; protocol_version=auto_objective_v3; contract_revision=minimal_prompt_v3. Baseline: branch fix/random-objective-contracts at 1fd811e.

## Compilation and tests actually executed

| Runtime | Compileall src/scripts/tests | Current suite |
|---|---|---|
| Python 3.10.0 (mymad) | exit 0 | 19/19 passed |
| Python 3.11.16 (cfqg) | exit 0 | 19/19 passed |
| Python 3.12.14 (bundled runtime) | exit 0 | 19/19 passed |

Commands: python -m compileall -q src scripts tests; python scripts/run_tests.py. The same 19 cases were executed on each interpreter, not extra distinct cases. The suite enforces a maximum of 20. Its legacy entry runs exactly one original V1 golden test in the archived original code using the host Python 3.13.12, because the historical code includes Python 3.12-era f-string syntax. The original legacy golden passed. V3 itself compiles/imports/runs under actual Python 3.10.

No failed case remains. During development an all-abstained fixture initially reused the preceding all-rejected fixture's cache; fixture isolation was corrected by disabling shared cache in that test. Final result is PASS, not a claim that the initial development run passed.

## Complete Mock pipeline actually executed

Three Claim-only examples: borrowing and personal camping complete; paper-help without disambiguating context returns objective_ambiguous after Initialization. CSV, JSONL and Markdown report generation succeeds. No real API request is sent.

The complete saved seed-42 borrowing example is examples/mock_v3_complete.json:

- Input: I borrowed your car last week.
- Predicted objective: identity, source llm_initialization. No human Objective supplied.
- Initial nodes: 1; raw/unique slots: 13/13.
- Family count: 1; Generation attempts: 1; English format successes: 1.
- Simulated requests: 29 = Initialization 1 + Decomposition 12 + Expansion 12 + Feasibility 2 + Family 1 + Generation 1.
- Actual API requests: 0; actual API charge: 0. Mock has no observed provider token usage; usage_missing_calls=29 and token counters are not model measurements.
- semantic_verified_count=0; empirical_discriminability=null.

Additional contract fixtures cover 0/1/2/10 families; 10 attempts with 8 parsed challenges, 1 NO_CHALLENGE and 1 API failure. They are software behavior fixtures, not scientific outcomes.

## Asset and budget verification

All twelve supplied Prompt files and config/atomic_registry_v3_en.json match the uploaded zip byte-for-byte. Runtime validation uses template/Registry digests, never protocol marker strings inside prompts. New/old caches and postprocessing versions cannot silently mix.

Static Decomposition templates reduce from 6294 to 2644 characters. The rough ceil(chars/4) token proxy reduces 1574 → 661; it is not actual provider token usage. See v3_prompt_budget.json. Manual FE quality comparison has not been conducted; no no-degradation conclusion is made.

## Not established

No paid real API pilot, objective classification accuracy study, independent human semantics/FE/Families review, false-premise ground truth validation or informed/impostor discrimination experiment was performed. There is no quality or effectiveness claim from Mock success, character reduction, number of slots or number of families. Prepared pilot commands and remaining tasks are in evaluation/v3_pilot_checklist.md.

Existing experiment data, reports, cache and config.json are preserved. Full historical code/assets/tests remain in legacy/scoped_targets_v3_snapshot.zip and the original Git commit. New runtime dataclasses do not auto-upgrade or retain obsolete schema aliases.
