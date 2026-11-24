# V3 real API and human evaluation — not performed

The following commands are prepared but were NOT run with paid model calls:

```powershell
python scripts/migrate_config.py --source config.json --output config.v3.local.json
python scripts/run_claims.py --config config.v3.local.json --check-config
# The next command sends API requests and costs money; run only when intentionally starting the pilot.
python scripts/run_claims.py --config config.v3.local.json --input examples/claims_v3.jsonl --sample-size 2 --output runs/auto_objective_v3/real_pilot_NEW_DIRECTORY
```

- Use actual claims and actual optional dialogue context. Keep old Objective labels only as gold; do not feed hidden narratives, labels or private scenario truth into inference.
- Independently annotate identity/veracity/ambiguous and scope/role correctness. Report ambiguity separately rather than counting it as default identity or silently forcing it to continue.
- Compare old/new Decomposition on the same manually reviewed propositions. Review Core FE completeness and intrinsic-role precision, statuses, verbatim entity spans/types, wishes/attempts/negation/reported scope. Static prompt reduction does not prove unchanged quality.
- Review ATOMIC direction, role and tail-kind correctness, NONE choices and hypothetical status. The hard sanity guards are not natural-language entailment proof.
- Review candidate/target specificity, condition feasibility, exact Family partition and whether knowledge conditions actually support the mechanism. One Family/question is not automatically an independently useful direction.
- Confirm each proposed premise is false using explicit controlled scenario facts or B's independent confirmation. A source story omitting a detail does not establish falsity.
- Evaluate English naturalness, one main incorrect premise, target alignment and opportunity to correct. Abstentions/failures/exact duplicates remain separate.
- Run informed-versus-impostor response comparisons before claiming empirical discriminability; collect independent labels, agreement, sample sizes and uncertainty. This is not supplied by the generation LLM.
- Control model IDs, temperatures, reasoning settings, seeds, depth and budgets. Compare measured provider input/output/reasoning tokens and actual prices only within clearly declared prompt/contract versions; Mock has no provider usage.
- Human labels, live API quality, FE non-degradation, classifier accuracy, true false-premise rate, source causal ablations and discriminative effectiveness are all pending in this delivery.
