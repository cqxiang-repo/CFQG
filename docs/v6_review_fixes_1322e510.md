# V6 review follow-up: three engineering fixes

Baseline: `1322e510d1598e22f4583cd6835c1eab62e553b9`, branch `fix/random-objective-contracts`. No protocol/software version bump. Six-stage prompts, Registry, schemas, configuration, Random selection, depth/expansion/decomposition budgets, Feasibility and Family algorithms are unchanged. Previous run files, caches and reports are not rewritten.

## Complete changed-file list

| File | Change |
|---|---|
| src/cfqg/decompose.py | Persist failed node call ID and error in the graph as well as the existing event log |
| src/cfqg/metrics.py | Count completed/failed/budget-skipped nodes separately; retain failed IDs and error provenance |
| src/cfqg/pipeline.py | Incorporate decomposition failures in final status; validate reusable successes after clustering; separate new generation attempts from reused results |
| src/cfqg/parsers.py | Reject additional square/brace/angle placeholders; require the illustrative example to preserve exact template prefix/suffix and a nonblank inserted value |
| src/cfqg/recover.py | Load prior families/candidates/challenges only after existing contract/config/model/prompt guards; allow retrying mixed success/abstention partial results |
| src/cfqg/generate.py | Validate per-Family reuse; preserve successful Challenge records; call only missing/failed/abstained/changed families; record source provenance without charging a call |
| src/cfqg/source_metrics.py | Exclude reused generations from source-attributed new attempt counts; report reused successes separately |
| src/cfqg/report.py | Export reused count and total successful challenges, and explain reuse in Markdown |
| tests/test_v4.py | Extend existing tests 12,15,16; no additional test functions |
| README.md | Update current recovery, metrics and decomposition-failure behavior |
| docs/v6_review_fixes_1322e510.md | This change list and observed verification results |

## Issue 1: decomposition failure is not a normal empty pool

`postprocess()` records decomposition_completed_count, decomposition_failed_count, decomposition_failed_node_ids, decomposition_skipped_budget_count, decomposition_skipped_budget_node_ids and decomposition_errors (node ID, call ID, reason). Existing decomposition_failures search metric remains available.

A decomposition execution/parse failure with no successful challenge yields `failed`; with a successful challenge it yields `partial`. A legitimate completed decomposition returning zero slots remains `no_candidate_slots`. Budget-only skips retain the normal outcome and have their own counters. Existing Feasibility/Generation failed-stage reasons take priority and are retained; simultaneous decomposition failure is also listed in failed_stages. Fatal Family errors continue to stop processing and retain the previously recorded decomposition metrics.

A failed decomposition is not rerun by postprocessing-only recovery, which deliberately reuses the search graph. Use a fresh whole-claim retry to rerun failed search/decomposition. This preserves the existing recovery boundary and budget design.

## Issue 2: deterministic template/example consistency

The only allowed template placeholder is exactly one `[B_FILL_FALSE_DETAIL]`. Additional `[XXX]`, `{XXX}` or `<XXX>` constructs are rejected in template/example/fill rule. After removing the permitted template marker, prefix and suffix must be present literally and in order in illustrative_example, with a nonempty, non-whitespace middle value. No LLM Judge or semantic classification is added. Unchanged fixed wording and punctuation are required; a paraphrase is a format error by design.

## Issue 3: reuse successful generations safely

Existing recovery checks still require the same protocol/contract, effective configuration (including all model/sampling/provider settings), mode, Registry hash, prompt hashes and reconstructed candidate pool. After new eligibility and clustering are known, each saved success additionally needs the same Family ID, description and member set, identical candidate records, the correct claim/selected member and valid current challenge format. Invalid or changed successes are explicitly logged as rejected for reuse and regenerated.

Only `generation_status=success` is reused. Failed and abstained outputs receive a new generation attempt. A newly eligible candidate that changes Family membership prevents reuse for that Family. Accepted old success records are copied without changing their content, call ID or warnings. Each reuse is traced and recorded in generation_reuse.jsonl with family_id, source_run, source_call_id and charged_new_call=false. Call IDs of reused records belong to their source run; the provenance file disambiguates them from local calls, including across chained recovery.

Metrics: generation_attempts/families_attempted count NEW calls; generation_format_success counts NEW format successes; generation_reused_count counts reused successful outputs; families_with_results and challenges_format_successful include reused outputs. Status uses all resulting challenges. Provider requests, tokens and estimated cost only increase for new calls. Historical/cumulative lineage totals remain separate. Source contribution and batch reporting use the same new/reused distinction.

## Actual verification

- `python -m compileall -q src scripts tests`: exit 0, Python 3.13.12.
- `python scripts/run_tests.py`: 19/19 top-level tests passed in 11.462 s. Original unchanged maximum is 20. One of the 19 invokes one isolated historical golden case (20 individual cases if counted separately), not the old full suite.
- Existing test_12 covers correctly filled examples, mismatched wording, blank fills, other bracket/brace/angle placeholders, duplicate permitted placeholders and unfilled examples.
- Existing test_15 covers root parser/API decomposition failure, normal zero-slot completion, child decomposition failure with successful output, combined Feasibility/Generation errors, and budget skip without a false API-failure classification.
- Existing test_16 covers F1/F2 successes plus F3 failure: recovery makes exactly one new generation call, reuses two records verbatim and leaves every source file byte-for-byte unchanged. It also covers abstention retries (including partial success+abstention without a hard generation error), newly eligible members, changed candidate contents and chained recovery.
- A deterministic usage fixture verifies one new call with 10 input and 5 output tokens at configured test prices gives estimated_cost=0.000025; historical unknown costs remain unknown. This is synthetic bookkeeping validation, not measured provider cost or a real API request.
- Full independent Mock CLI run: `runs/auto_objective_v4/v6_issue_fixes_1322e510/mock_batch/`, 3/3 success, 3 templates, 58 simulated calls, 0 real API requests. Old Mock runs were retained. Raw test output is stored separately at `runs/auto_objective_v4/v6_issue_fixes_1322e510/tests.txt`.

No known unresolved item remains in these three requested fixes. Real-model semantics and empirical discrimination remain unverified; no paid API experiment or human evaluation was performed. These changes establish deterministic engineering behavior only.
