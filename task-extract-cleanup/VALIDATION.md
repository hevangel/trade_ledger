# Cleanup validation procedure

Run from the repository root after parser or UI changes:

```powershell
$env:LEDGER_PROFILE = "real"
uv run python task-extract-cleanup/run_validation.py
```

The runner executes, in order, the full Python tests, Ruff, frontend tests,
the frontend production build, documentation generation, and the documentation
consistency check. It stops at the first failure. Each run creates a unique
directory under `temp/queue-repairs/validation/` with one log per step and a
machine-readable `state.json`.

When only documentation or another narrow input set changed, a prior state can
be supplied. A step is reused only when its manifest, before/after hashes,
successful exit, and nonempty log still match current inputs; reused steps keep
their original log path and record `reused_from` provenance. The overall result
is always recomputed and is never reused:

```powershell
uv run python task-extract-cleanup/run_validation.py `
  --reuse-state temp/queue-repairs/validation/<prior-run>/state.json
```

Run the lightweight reuse safety check after changing this automation:

```powershell
uv run python task-extract-cleanup/check_reuse.py
```

Use the checker as the completion gate. It requires every expected step to be
present, passed with exit code zero, and the overall run to be passed; missing
or skipped steps cannot be reported as success:

```powershell
uv run python task-extract-cleanup/check_validation.py `
  temp/queue-repairs/validation/<run-id>/state.json
```

A failed step's log is the first place to investigate. The runner does not
modify statements or ledger databases. Documentation generation may update
the tracked `docs/index.html`, as required by the repository validation rules.

For an offline monitor, aggregate the latest validation, candidate integrity,
and queue audit states:

```powershell
uv run python task-extract-cleanup/check_progress.py `
  --audit temp/queue-repairs/audit-final.json `
  --candidate-check temp/queue-repairs/candidate-check.json `
  --validation-state temp/queue-repairs/validation/<run-id>/state.json
```

This writes `temp/queue-repairs/progress.json`. It reports `passed`, `failed`,
`pending`, and `open` separately and exits nonzero unless every gate passes;
an open review queue can never be reported as all green.

After the candidate database is selected and the review server is explicitly
restarted with it, verify the server identity and source integrity:

```powershell
uv run python task-extract-cleanup/verify_review_server.py `
  --base-url http://localhost:5175 `
  --database temp/queue-repairs/verified.sqlite `
  --output temp/queue-repairs/review-server-checks.json
```

The check requires the API title, health endpoint, canonical statement count,
quality count, read-only PDF hashes, and extracted boxes to agree with the
specified database.

Validation state includes canonical input manifests and before/after hashes.
The checker recomputes current hashes and rejects stale state, missing
manifests, skipped or duplicate steps, missing logs, and nonzero exits. The
earlier successful run without these manifests is historical evidence only and
is intentionally rejected by the current checker.

The server verifier also supports a database-only preflight:

```powershell
uv run python task-extract-cleanup/verify_review_server.py `
  --db-only `
  --database temp/queue-repairs/verified-20260912.sqlite `
  --output temp/queue-repairs/server-db-preflight.json
```

The recorded preflight passed the current candidate queries: 562 canonical
statements, 297 quality rows, and five linkable source references. Endpoint
identity and live PDF responses remain pending until the final candidate is
selected and the review server is deliberately restarted.

## Latest accepted reuse checkpoint

On 2026-09-18, the fresh state
`temp/queue-repairs/validation/20260918T145317Z-f5f6613d/state.json` passed
`check_validation.py`: pytest (245 tests), Ruff, documentation build and check
ran fresh against the CIBC 2.9.2 worktree, while frontend tests/build were
safely reused with preserved logs. It supersedes the 2026-09-16 state below,
which was recorded minutes before the 2.9.2 files were saved and is historical
evidence only.

On 2026-09-16, the fresh state
`temp/queue-repairs/validation/20260916T062657Z-5cd91d8a/state.json` passed
`check_validation.py`. All six steps matched the canonical manifests and
before/after/current fingerprints, so they were safely reused from
`20260915T063004Z-9097a13e` with exit code 0 and nonempty logs. The preserved
logs record 243 Python tests, Ruff success, 17 frontend tests, a successful
frontend production build, and passing documentation build/check. The reuse
self-check also accepted a valid record and rejected stale hashes, missing
logs, malformed prior JSON, and duplicate prior step names.
