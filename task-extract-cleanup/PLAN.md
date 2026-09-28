# Extraction cleanup execution plan

Updated: 2026-09-14. Work is incomplete; no live cutover has occurred.

## Objective and boundaries

Inspect every original review-queue statement, repair demonstrated parser defects,
and distinguish remaining source/model uncertainty from repaired extraction.
Keep summaries, CSV downloads and the queue in Verify with existing PDF behavior.
Never clear a warning by inventing an identity, amount, date or balancing row.
Statement PDFs and historical backups are immutable. Ledger maintenance is CLI-only.

## Recorded progress

- Removed Overview and moved its summaries/downloads/searchable queue into Verify;
  old Overview URLs redirect to Verify. Source navigation and the PDF renderer remain.
- Recorded all 458 original queue statements in the private local baseline
  `temp/queue-repairs/audit.json`; first repair pass reduced this to 331.
- Fixed CIBC disclosures parsed as options, short quantities touching book cost,
  wrapped option strikes, unavailable option prices, reinvestment/ROC notes and
  future-settlement section boundaries. PDF spot-checks and synthetic tests exist.
- Fixed RBC wrapped SERIES names, segregated quantities, no-activity cash cover
  checkpoints and UNPRICED option holdings. PDF spot-checks and tests exist.
- Fixed TD option financial-column alignment, footer rows, bank references parsed
  as securities, printed fractional Security Position adjustments, interrupted
  DRIP notes and zero-cash option Adjustment rows. Source checks and tests exist.
- Fixed HSBC footer furniture, February option codes and discarded option price/
  cash columns. Blank partial-fill cash remains unknown; it is not allocated.
- Expanded conservative native-currency holdings-name matching to wrapped names
  and income events; ambiguous identities remain unresolved.
- Implemented schema v13 / parser contract v7 statement-period cash ownership
  for the source-reviewed RBC tax reversal and TD prior-month-end dividend.
  Printed dates remain intact, inferred initial cash and daily holdings fail
  closed when timing is unknown, and closing checkpoints are not double counted.
  Shadow report v3 now identifies semantic-hash projection v2 explicitly.
- Latest candidate `temp/queue-repairs/verified.sqlite` was built twice from the
  live baseline and all 363 PDFs. Both semantic hashes equal
  `4c796f9c46996f8a6d97dbc742cda693e283dba2a74c1dd28b7df6e8177d2143`.
  Before/after PDF manifest hashes match. All 21 account IDs, 148 provider mappings,
  16 reviewed candidates, 12 lookups, two normalizations and preferences preserved.
- Latest measured queue: 297 statements, recorded in
  `temp/queue-repairs/audit-final.json`. This reduction does not prove all remaining
  equations correct. Newly recovered inputs can expose additional residuals.
- Latest targeted HSBC/TD tests: 31 passed. Prior full Python run: 235 passed and
  one fixture-count expectation failed; expectation subsequently fixed and checked.
  Prior frontend: 17 tests and production build passed. Full final checks pending.
- A subsequent full-test escalation was rejected by automatic approval review
  because of a usage limit; no bypass attempted. Reassess through normal approval
  flow only if an action needs elevated permissions.
- Live `data/ledger.sqlite` is untouched. Review server was last serving the older
  `temp/investor-audit/repaired.sqlite`; verify process/database before restart.

## Known remaining investigations

- TD March 2026 USD adjusted SOXS option relationship needs explicit dated evidence.
- TD January SLV trade/holding expiry disagreement must not be resolved by guessing.
- The RBC March backdated tax reversal and TD February prior-month dividend now
  use explicit statement-period cash ownership. The next candidate audit must
  measure their dispositions; no new count is inferred from the code change.
- Legacy symbol-less/escrow holdings, corporate actions, CIBC malformed option
  dates/activity notes and remaining unresolved identities need grouped source review.
- Latest candidate still has 297 queue statements. Produce one disposition for
  every original item, plus newly exposed items, using stable source/account/period
  keys rather than rebuild-dependent statement IDs.

## Delegation and execution

1. Luna: implement repeatable validation runner and result checker, then execute
   permitted checks. Own only task automation scripts; generated outputs go to temp.
2. Sol: generate item-level queue dispositions and grouped remaining investigations;
   inspect source evidence for bounded remaining parser patterns and report proposals.
   No speculative fixes or live database mutation.
3. Root: assess high-risk semantic proposals, approve source-backed implementation,
   review agent output, integrate fixes and decide whether another rebuild is needed.
4. Automation: check command exit codes, required artifacts, reproducibility, PDF
   manifests, curated-state preservation and database integrity. Record each step's
   status and log path; fail closed rather than announcing success after partial work.
5. Run final parser/Python/Ruff/frontend/docs checks, rebuild twice if parser changes,
   enrich geometry, verify source links/API identity against the explicit candidate.
6. Update owning specs and measured current state. Report repaired and unresolved
   evidence separately. Cutover requires completed source review and rollback backup.

## Artifact convention

Durable plan, handoff and automation code live in `task-extract-cleanup/`.
Private source extracts, queue reports, generated logs/state and scratch databases
live only in `temp/queue-repairs/`. Do not commit private statement contents.
