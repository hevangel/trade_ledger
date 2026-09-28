# Candidate verification procedure

The candidate is `temp/queue-repairs/verified.sqlite`; the live database is
`data/ledger.sqlite`. Statement PDFs under `Statements/` are immutable inputs.
The checker is deliberately fail closed and writes only redacted diagnostics.

From the repository root, run each step in order:

```powershell
$env:LEDGER_PROFILE = "real"
$env:UV_CACHE_DIR = "B:\chanmainvest\trade_history\temp\.uv-cache"
uv run python task-extract-cleanup/check_candidate.py
```

The command must exit zero and produce
`temp/queue-repairs/verified-check.json` (or an explicitly supplied
`--result` path). It checks both semantic content
hashes against `rebuild-report.json`, equal rebuild hashes, the live PDF
manifest, curated-state counts/config hash, absence of unavailable/skipped
state, and SQLite integrity/foreign keys. It never opens the live database for
writing.

The checker also compares every active ingestion run's parser name/version to
the currently registered parser classes. A parser version change makes an old
candidate a useful historical checkpoint but fails its relevance gate; rebuild
from the reviewed baseline before treating it as a final candidate.

Only after the first check passes, geometry enrichment may be run:

```powershell
uv run python task-extract-cleanup/check_candidate.py --candidate temp/queue-repairs/verified-20260912.sqlite --report temp/queue-repairs/rebuild-20260912-report.json --result temp/queue-repairs/verified-20260912-check.json --enrich
```

This calls `ledger.ingest.layout_enrichment.enrich_layout` on the verified
candidate only, saves `temp/queue-repairs/geometry-report.json`, and fails if
the candidate semantic hash changes. Re-run the checker without `--enrich`
afterward; geometry is expected to add evidence rows while preserving the
reported semantic hash. Curated comparison ignores only importer-local IDs and
identifier-lookup observation timestamps; market-symbol and resolution dates
remain checked. A nonzero exit means stop and investigate the JSON;
do not cut over or mutate the live ledger.

The comparison also ignores `instrument_symbol_normalizations.created_at`.
The shadow importer inserts each reviewed rule into a fresh table and SQLite
supplies that bookkeeping timestamp; every normalization identity, mapping,
effective date, resolution field, note and evidence value remains checked.

If a post-build market-provider verification pass changes only
`instrument_market_symbols.last_checked_at` and `verified_at`, run
`sync_candidate_market_timestamps.py` against the explicit candidate. The
command requires identical mapping keys and all other mapping fields, updates
only the candidate in one transaction, preserves both semantic hashes, and
writes a redacted audit sidecar. Any semantic difference requires a fresh build.

## Recorded run (2026-09-12)

The baseline command was executed with `LEDGER_PROFILE=real` and failed closed;
`--enrich` was therefore correctly not run. Candidate hash, rebuild
reproducibility, PDF manifest, curated unavailable state, SQLite integrity, and
foreign-key checks passed. The live source hash differed from the report
(`1cf507d9...` versus `0722213e...`), live curated market-symbol count was 158
versus the report's 148, and the candidate contained one skipped source file
and one skipped ingestion run. These are evidence of state drift or an
incomplete candidate and require root-agent investigation before enrichment or
cutover. One skipped source is an explicitly documented CIBC tax-document
exclusion (`tax document; no brokerage statement extraction`), with no active
ingestion run or recorded content counts. The private filename is retained
only in the temporary JSON diagnostic; durable documentation records the
parser rule and reason. Other skipped states remain failures.
The candidate is stale against the latest baseline (which currently has 158
market-symbol mappings). Full redacted evidence is in
`temp/queue-repairs/candidate-check.json`.

The 2026-09-12 rebuild produced `verified-20260912.sqlite` and
`rebuild-20260912-report.json`. Its source hash matches the current baseline
and its target/reproducibility hashes match. Curated content comparison was
later narrowed to rebuild-local IDs and observation timestamps, after which
the checker passed and guarded geometry enrichment completed. The checkpoint
state remains explicitly hash-gate failed under the pre-finalized projection;
details are in the private results under `temp/queue-repairs/`.

The old checkpoint’s post-enrichment hash discrepancy is accounted for by the
new `cash_effective_precision` field and schema/contract projection introduced
after that build. It is a stale fingerprint projection, not evidence that the
live database or PDFs were changed. A fresh rebuild is required after that
projection is finalized.

The narrowed post-build probe confirmed the remaining `market_symbols.verified_at`
difference is a later live verification pass: the checkpoint range ended at
`2026-09-12T11:35:15Z`, while the live source reached
`2026-09-13T11:35:31Z`, with 158 verified mappings in each. The import preserves
this field, so it remains checked and is not normalized away.

The next authorized candidate paths are
`temp/queue-repairs/verified-20260914.sqlite` and
`temp/queue-repairs/rebuild-20260914-report.json`. The non-overwriting build
wrapper should be run with `--verify-enrich` only after the initial-cash guard
is accepted; all state, reports, logs, and checker results stay under
`temp/queue-repairs/`.

## Recorded run (2026-09-18)

The reviewed CIBC 2.9.2 worktree produced
`temp/queue-repairs/verified-20260918.sqlite` with
`rebuild-20260918-report.json` via the wrapper with `--verify-enrich`. Both
build hashes equal
`69102814569b26dc29d5edb0ef0ab5b817546d6554810a3c55c86eb9c6f45b97`; the
checker, guarded geometry enrichment and post-geometry recheck all passed,
including parser relevance. Its queue audit is `audit-20260918.json` with
dispositions under `dispositions-20260918/` (458 accounted once, 189 cleared,
269 queued, zero newly exposed). This is the current verification checkpoint;
it is not a cutover candidate until source review completes.
