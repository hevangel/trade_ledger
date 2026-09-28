# Extraction cleanup task

Start with [PLAN.md](PLAN.md) and [PROGRESS.md](PROGRESS.md).
[SEMANTIC-DECISIONS.md](SEMANTIC-DECISIONS.md) records decisions that cannot be
delegated to simple warning-count cleanup.

## Execution procedure

Run from the repository root in PowerShell. Every Python process must use `uv`.

```powershell
$env:LEDGER_PROFILE = 'real'
$env:UV_CACHE_DIR = 'B:/chanmainvest/trade_history/temp/uv-cache'
```

The delegated procedures are:

1. `AUDIT.md`: generate stable-key dispositions for every original queue item.
2. `CANDIDATE.md`: verify rebuild/PDF/preserved-state hashes and SQLite integrity,
   then enrich the candidate's PDF geometry and recheck its semantic hash.
3. `VALIDATION.md`: run required checks with persistent per-step exit status/logs.

These files and scripts are being produced by the assigned agents. A missing
procedure or result is pending, never successful. Generated private audit data,
logs, geometry reports and runner state belong under `temp/queue-repairs/`.

## State transitions

`planned -> running -> passed | failed | blocked`

The runner owns command completion, exit-code capture and log locations. Checkers
must independently reject absent artifacts and incomplete steps. Root reviews
failed steps, proposed semantic fixes and contradictions between source evidence
and extracted rows. Routine polling and successful command transcripts should not
be copied into conversation; report only transitions or decisions.

`candidate verified` requires reproducibility, preserved source/curated data,
database integrity and semantic invariance after geometry. It does **not** mean
that every source issue is reconciled. `ready for cutover` additionally requires
completed source review, regression checks, explicit-database API/source-link
verification and a rollback database. The current task is not at that state.

## Agent boundaries

- Luna validation runner: scripts, check execution and logs; no parser changes.
- Luna candidate checks: candidate-only geometry and hash/integrity checks.
- Sol queue dispositions: exhaustive accounting, grouped source triage and
  defensible proposals; no live mutation or speculative financial repairs.
- Root: resolve model/evidence questions, review patches and integrate results.

Model assignments and concrete bounded prompts were issued through the session's
collaboration tools. No additional API credentials or external agent service is
needed. An agent result must cite its local result artifact and executed checks.
