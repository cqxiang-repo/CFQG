# V3 implementation order and acceptance

Baseline branch: fix/random-objective-contracts, commit 1fd811ea45d765c01c616f6deef71fc7e54031ec. The supplied detailed specification is preserved unchanged as v3_detailed_implementation_spec.md. User's maximum 20 offline cases takes precedence over enumerating every acceptance bullet as a separate test: there are 19 focused test methods; the legacy method runs one original golden case in an isolated subprocess, not the historical suite.

| Ordered step | Implementation | Verification / acceptance evidence |
|---|---|---|
| 1. Preserve old assets/tests, create new contract | Immutable legacy snapshot; protocol auto_objective_v3 / minimal_prompt_v3; new prompt directory | Archive is original git archive; test 19 executes only legacy golden |
| 2. Dataset/Objective/Trace lifecycle | Claim-only input; labels imported as gold; pending trace until initialization result | Tests 01/03/14; no manual CLI objective; no gold-driven branch |
| 3. Init Parser/Mock | OBJECTIVE + five-field nodes + optional explicit relations; ambiguous saves nodes and stops | Tests 02/03; negative/attempt/wish/report/passive/third party fixtures; ERROR recorded |
| 4. Decomposition/entities | Four-column Core FEs and two-column ENTITIES in same request | Test 04; revision_aspect/B's paper; unfamiliar anchored nouns; no extra API stage |
| 5. Registry/Expansion/Admission/Search | Exact supplied all-English Registry; dual shape expansion/NONE; sorted uniform legal actions | Tests 05/06/07; 23/22/filler; subtype, direction, actor, kind and budget guards |
| 6. Slot candidates/compact feasibility | Only partial/unresolved by default; opt-in filled contrast; six-field judgments and versioned cache | Tests 08/09/10; no empty-pool direct fallback; duplicate origin IDs preserved |
| 7. Family | Four output fields; exact global partition; earliest representative | Test 11; representative conditions not member union; no silent chunking |
| 8. One English generation per Family | No K/variants/history; CHALLENGE or abstention; global exact duplicate flags | Tests 12/13/15; 0/1/2/10 attempts; 10 = 8 successes + 1 abstention + 1 failure |
| 9. Logs/report/cache/replay/recovery | Honest counters, pending/resolved objectives and evaluation-only gold; current-only postprocess; old read-only export | Tests 10/14/16/17/18; complete Mock reports; preserved source failures; zero search in recovery |
| 10. Python compatibility and complete validation | Compileall, strict import, same 19-case suite | Python 3.10.0/3.11.16/3.12.14 compile and suite passed; no failed test remains |

Additional static evidence: exact byte comparison of 12 supplied prompts plus Registry passes. Character/token-proxy budgets are recorded in v3_prompt_budget.json. Decomposition static templates: 6294 → 2644 characters (57.99% smaller); ceil(chars/4) proxy 1574 → 661. This is not actual provider token billing, model reasoning cost, or proof FE quality is preserved. Manual FE comparison is pending.

Historical runs/caches/datasets/reports are not edited. The new config is a separate config.v3.local.json. Human semantic/FE quality, objective agreement and real API discrimination studies are explicitly unperformed.
