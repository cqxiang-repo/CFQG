# Five-source Claim run: 20 per source (2026-11-25)

Completed run snapshot: **100 model-accepted Claims**, 20 each from ROCStories, SHARE, MSC, TeleAntiFraud and DialFact-Personal.

[Combined strict two-field JSONL](all_five.claims.jsonl) | [Run summary](all_five.summary.json) | [Snapshot manifest and SHA-256 hashes](snapshot_manifest.json)

| Source | Accepted | Sources attempted | Constructor passed | Auditor passed |
|---|---:|---:|---:|---:|
| rocstories | 20 | 75 | 45 | 21 |
| share | 20 | 48 | 47 | 20 |
| msc | 20 | 39 | 39 | 21 |
| teleantifraud | 20 | 40 | 39 | 20 |
| dialfact | 20 | 200 | 41 | 20 |

Each source directory contains `claims.jsonl` (only `claim_id` and `claim`), `claims.full.jsonl` (construction/audit/dedup provenance), summaries, manifests and rejection/skip logs. Local provenance paths in full metadata refer to the original run machine.

This is an uncurated archive of the actual model-accepted output. Completion denotes the configured count and software checks, not independent semantic correctness. In particular, earlier inspection identified questionable DialFact acceptances; they are preserved for review rather than silently removed or rewritten. Cross-source matching is report-only, not global semantic deduplication.

Credentials, raw source corpora, model/vector caches, bulk API logs and stale partial exports are excluded. Empty dedup files preserve the run's actual reports; they do not establish absence of all possible semantic duplicates. No new model inference was performed for this upload.
