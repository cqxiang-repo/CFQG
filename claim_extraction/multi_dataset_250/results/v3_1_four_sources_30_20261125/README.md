# V3.1 four-source Claim run: 30 per source (2026-11-25)

Completed run snapshot: **120 model-accepted Claims**, 30 each from ROCStories, SHARE, MSC and TeleAntiFraud.

[Combined strict two-field JSONL](all.claims.jsonl) | [Run summary](all.summary.json) | [Coverage report](all.coverage.json) | [Snapshot hashes](snapshot_manifest.json)

| Source | Accepted | Sources attempted | Event | Relation | Commitment | State | Other |
|---|---:|---:|---:|---:|---:|---:|---:|
| rocstories | 30 | 95 | 24 | 0 | 4 | 2 | 0 |
| share | 30 | 53 | 23 | 1 | 5 | 1 | 0 |
| msc | 30 | 52 | 20 | 0 | 5 | 5 | 0 |
| teleantifraud | 30 | 155 | 12 | 4 | 8 | 6 | 0 |

Per-source directories contain strict Claims, full construction/audit/dedup provenance, summary, run manifest, rejection/skip logs and dedup decisions. `coverage_hints.jsonl` consolidates the original per-source hint JSON files, adding `original_file` for traceability. Their original hashes are recorded in the snapshot manifest; no hints were recomputed.

Original final Claim files and reports are preserved byte-for-byte. This is an uncurated archive of actual model-accepted outputs, without independent semantic or human quality validation. Coverage references are soft preferences, not hard quotas. Cross-source candidates remain report-only and are not confirmed semantic duplicates. Local paths in provenance refer to the run machine.

Credentials, bulk API logs, raw source corpora, model/vector caches and stale partial exports are excluded. No model calls or regeneration were performed for this upload. V2 and V3 results remain in their separate historical snapshots.
