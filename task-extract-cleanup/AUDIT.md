# Queue disposition audit

`audit_dispositions.py` accounts for each statement in the original review
queue using a rebuild-stable identity: source SHA-256 and relative path,
institution, account number, period, and statement type. It opens both SQLite
databases in read-only mode, runs `PRAGMA integrity_check`, recomputes quality
flags from canonical tables, and proves each audit is the exhaustive flagged
set in its owning database. Statement IDs are deliberately not used as identity
because rebuilds allocate them differently.

Canonical means the highest statement ID for an account, period, and statement
type. Superseded physical sources remain available in Verify but do not enter
the review queue or create false omissions in this comparison.

The generated files contain private account and source metadata. They are
written only below `temp/queue-repairs/dispositions/` and must not be committed:

- `dispositions.json`: one row per original queue item (`cleared_candidate_flags`,
  `still_queued`, or `missing_candidate_statement`), with the candidate Verify
  URL where a canonical candidate statement exists.
- `newly-exposed.json`: candidate queue statements absent from the baseline.
- `remaining-reasons.json`: remaining items grouped by quarantine,
  reconciliation, identity, or otherwise unrepresented quality reason.
- `disposition-summary.json`: machine-checkable counts.

Run from the repository root:

```powershell
$env:LEDGER_PROFILE = "real"
$env:UV_CACHE_DIR = "B:\chanmainvest\trade_history\temp\uv-cache"
uv run python task-extract-cleanup/audit_dispositions.py `
  --original-db temp/investor-audit/repaired.sqlite `
  --candidate-db temp/queue-repairs/verified.sqlite `
  --expect-baseline 458 `
  --expect-candidate 297
```

For a new immutable rebuild, export its canonical queue and write a separate
dated disposition set in one checked operation (do not reuse the old paths):

```powershell
uv run python task-extract-cleanup/audit_dispositions.py `
  --candidate-db temp/queue-repairs/verified-20260912.sqlite `
  --candidate-audit temp/queue-repairs/audit-20260912.json `
  --refresh-candidate-audit `
  --output-dir temp/queue-repairs/dispositions-20260912 `
  --expect-baseline 458
```

The command fails closed for duplicate or incomplete stable keys, audit rows
missing from their database, SQLite
integrity errors, unexpected queue counts, missing baseline dispositions, or
candidate queue rows omitted from both the baseline and newly exposed report.
Successful output currently requires `baseline_items_accounted_once` to equal
458, `candidate_queue_items` to equal 297, and `unresolved_stable_matches` to
equal zero. Verify URLs assume the review UI base `http://127.0.0.1:5175`; pass
`--base-url` when the reviewed candidate is served elsewhere.
