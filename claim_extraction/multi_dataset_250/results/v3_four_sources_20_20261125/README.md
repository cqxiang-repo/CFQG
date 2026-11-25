# V3 four-source Claim run: 20 per source (2026-11-25)

Completed run snapshot: **80 model-accepted Claims**, 20 each from ROCStories, SHARE, MSC and TeleAntiFraud.

[Combined strict two-field JSONL](all.claims.jsonl) | [Run summary](all.summary.json) | [Coverage report](all.coverage.json) | [Snapshot hashes](snapshot_manifest.json)

| Source | Accepted | Sources attempted | Event | Relation | Commitment | State | Other |
|---|---:|---:|---:|---:|---:|---:|---:|
| rocstories | 20 | 90 | 17 | 0 | 2 | 1 | 0 |
| share | 20 | 33 | 12 | 1 | 3 | 4 | 0 |
| msc | 20 | 42 | 10 | 2 | 6 | 2 | 0 |
| teleantifraud | 20 | 70 | 8 | 6 | 2 | 4 | 0 |

Per-source directories contain strict Claims, full construction/audit/dedup provenance, summary, run manifest, rejection/skip logs and dedup decisions. `coverage_hints.jsonl` consolidates the original per-source hint JSON files, adding `original_file` for traceability. Their original hashes are recorded in the snapshot manifest; no hints were recomputed.

Original final Claim files and reports are preserved byte-for-byte. This is an uncurated archive of actual model-accepted outputs, without independent semantic or human quality validation. Coverage references are soft preferences, not hard quotas. Cross-source candidates remain report-only and are not confirmed semantic duplicates. Local paths in provenance refer to the run machine.

Credentials, bulk API logs, raw source corpora, model/vector caches and stale partial exports are excluded. No model calls or regeneration were performed for this upload. V2 results remain in their separate historical snapshot.
