# Repair verification report — 2026-11-23

Baseline: bbd5214e4994eef254b96a31e796830564dd200b. Local source text matched that commit after newline normalization. This repair uses staged commits for graph contracts, objective-aware targets, and shared search/recovery.

## Code and offline protocol validation

`python scripts/run_tests.py`: 76 tests passed. Final CLI --check-config and an eight-claim dual-objective --mock --all batch also exited 0 (four identity, four veracity), exporting CSV/JSONL/Markdown successfully. These are software checks only. The suite retains the original 43 regression tests and adds typed entities/roles/subtypes, target kinds/modality, NONE, both objectives, cache isolation, contrastable/direct anchors, exact duplicate provenance, uniform policy, explicit multi-sampling, budget accounting, recovery and migration cases. Re-run this command for the current tree's exact count and status.

A golden fixture was captured by running the unmodified original local V1 code offline at seed 42 on the borrowing claim. All 12 selected (node,relation) actions match the repaired legacy_v1 run, not merely two runs of the new implementation. The selector also matches the original rng.choice RNG state on identical pools. objective_v2's changed semantic outputs can change subsequent pools; it is not claimed to reproduce V1 graph semantics.

Injected malformed Feasibility/Family and transport failures verify: no hidden retry; one expansion request per selected action; NONE/format/transport failures consume budget; no clustering of a silent partial subset; recovery reuses a graph and successful evaluations even with cache disabled; recovery produces zero Expansion requests; history is not overwritten; repeated recovery aggregates its request lineage without counting the saved search prefix twice.

## Mock verification

Both identity and veracity complete end to end with explicit objective records, conditions, Targets and provenance. Same-input cache reuse and cross-objective isolation are checked. No hidden-story marker reaches model prompts. Mock judgments and questions are synthetic software fixtures only.

## Not established

No new paid live API quality experiment or independent human pilot was performed. No semantic precision/recall, verified-false-premise rate, discrimination result, inter-annotator agreement or policy superiority is established. Entity/role contract validation and lexical modality checks are incomplete natural-language heuristics. Accepted ATOMIC tails remain uncertain/unverified; quality fields remain null or failed without independent evidence.

Human-review rubric and blank schema: evaluation/README.md and evaluation/human_review_template.jsonl. Input-only examples are hand-written regression examples, not real model outputs or validated benchmark scenarios. The prior live/API report is preserved in verification_report_legacy_v1.md and must not be mixed with the new protocol.
