# V6 ordered engineering acceptance

Baseline: branch `fix/random-objective-contracts`, commit `de8fc3ce3a8a63eff7226c4bc79503497cfd59e5`, exactly the supplied specification baseline. No newer upstream commits required reconciliation. Internal contract is `auto_objective_v4 / frame_guided_v4` as requested by the V6 package.

| Spec implementation order | Files / implemented behavior | Evidence in tests/test_v4.py |
|---|---|---|
| 1 Schema | Two objectives; one root; roles with semantic_roles; new Frame/FE/Slot/Feasibility/Family/Challenge dataclasses; retired fields removed | 02,04,05,08,09,12 |
| 2 Prompts | Exact 12 attached prompts in prompts/v4 | Asset hash verification and full Mock; 05,14 |
| 3 Parser | All six strict protocols; dynamic frame references; ordered incremental assignments; template membership | 02,04,06,09,11,12 |
| 4 Input/Init/Objective | Claim-only; unknown keys rejected; single initialization request; identity/veracity; scopes preserved in text | 01,02,03 |
| 5 Entity/Registry | Literal entity spans; no taxonomy; same 23/22 relations; explicit x/others and depth guards | 02,05,06 |
| 6 Decompose/Graph | One request per proposition; OPEN_SLOTS only; typed local frames; entities skip decomposition | 04,05,07,08 |
| 7 Expansion/Admission/Search | No affected participant or lexical semantic guards; Random policy and budgets unchanged | 06,07,19 |
| 8 Candidates | Full paths in dedup keys; no known-value/node fallback; asserted/hypothetical separate from extraction origin | 08 |
| 9 Feasibility | Five fields; isolated successful-only cache; retry once/split once; partial results continue | 09,10,15,16 |
| 10 Family | 10/10/remainder batches; all existing descriptions; stable F and local N; context halving; saved prefix | 11,16 |
| 11 Generation | All members passed; one call per family; same-call member selection; B-fill template/rule/example | 12,13 |
| 12 Metrics/Logs/Reports | Member contribution; selected-member attribution; status matrix; new CSV/JSONL/Markdown | 13,14,15,16,18 |
| 13 Config/Assets | Separate paths; bounded retries/splits; new hashes; defaults corrected at both entry points | 01,05,09,14,18 |
| 14 Mock/Recover/Replay/CLI | New protocol fixtures; partial recovery; prefix reuse; chained recovery; old read-only | 03,14,16,17 |
| 15 Test runner | Existing 20-case upper bound retained; 19 top-level cases; one isolated golden child | 19 and scripts/run_tests.py |

The mock fixtures explicitly distinguish help/revision from stated feedback, general elementary school from a named school, direct participation from mere ownership, and hypothetical descendants from assertions. These are fixed engineering fixtures; they are not independent evaluations of a real model.

Search/Random, budget counting and isolated old golden have been preserved. Removing entity subtype filters intentionally broadens the legal entity action pool, so new-protocol seed paths may differ from V3 without changing the random selection mechanism. There are no new relations, judges, scoring policies, training models, online value evaluators or method-validation experiments.

All acceptance claims here are software checks. No private truth is certified, and no new FE/Entity human-study requirement or real-API human experiment has been added.
