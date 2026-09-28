# Execution log

## 2026-09-19 — live cutover executed on explicit user instruction

The user directed "cutover now", waiving the completed-source-review
precondition documented in README (269 queue statements remain open and carry
into the live database unchanged). Regression checks and the rollback database
were satisfied; the API/source-link verification remains pending an explicit
review-server restart and is recorded below as still open.

Sequence: the live database had no conflicting locks and no app/review server
was listening. Rollback backup `data/ledger.pre-cutover-20260919.sqlite`
(575 statements, integrity ok). Candidate WAL fully checkpointed, then
`temp/queue-repairs/verified-20260918.sqlite` copied to `data/ledger.sqlite`.

Post-cutover checks on the new live database: integrity ok, zero foreign-key
violations, 579 statements (562 canonical), parser versions cibc 2.9.2 /
hsbc 2.5.1 / rbc 2.8.6 / td 2.10.2, 158 market-symbol mappings and 21 accounts
preserved. The database-only review-server preflight passed with
expected_quality_count 269 and five linkable source references
(`temp/queue-repairs/server-db-preflight-20260919.json`).

Consequences: statement IDs differ from the previous live database, so old
Verify deep links and any ids cited in older notes are dead — re-query. The
HTTP identity/PDF-hash/geometry endpoint verification against a deliberately
restarted review server is still required before calling the cutover fully
verified. Market DuckDB and statement PDFs are untouched.

## 2026-09-18 — CIBC 2.9.2 review, gate restoration and fresh candidate

Root reviewed the uncommitted CIBC 2.9.1 → 2.9.2 delta before rebuilding. The
change is three fail-closed furniture guards: bounded year-end return-of-capital
disclosure block consumption (`_take_year_end_roc_disclosure`, replacing the
loose open-ended loop; dash threshold 3→2 is compensated by requiring the
complete share-class/YEAREND/VALUE block, so a printed amount cannot match),
printer job-code/protection-footer cluster recognition (`HRI-*` star codes with
±3-line matching), and legal/address boilerplate exclusion in activity rows.
Real-text evidence exists under `temp/queue-repairs/26-*.txt` and the CIBC
extracts; the synthetic fixture `tests/fixtures/cibc/roc_footer_guards.txt`
covers positive and negative cases. The postfix audits re-parsed 132 real CIBC
statements under 2.9.2 with zero parser errors and zero validation warnings.

The accepted 2026-09-16 validation state was discovered to be a pure-reuse pass
recorded minutes before the 2.9.2 files were saved; `check_validation.py`
correctly rejected it against current inputs. The 2.9.2 session had also left a
stale fixture-corpus expectation (`tests/test_extraction_audit.py`: files 23→24,
statements 35→36); that expectation was corrected and the corpus gates held
(zero validation errors, cash/positions balanced, unclaimed unchanged).

Fresh validation `temp/queue-repairs/validation/20260918T145317Z-f5f6613d/state.json`
passed and was accepted by the checker: 245 Python tests, Ruff, documentation
build/check fresh; frontend tests/build safely reused with preserved logs.

The two-build candidate `temp/queue-repairs/verified-20260918.sqlite` with
`rebuild-20260918-report.json` passed the checker including parser relevance,
then guarded geometry enrichment, then the post-geometry recheck. Both build
content hashes equal
`69102814569b26dc29d5edb0ef0ab5b817546d6554810a3c55c86eb9c6f45b97`.

Dispositions regenerated as `temp/queue-repairs/dispositions-20260918/` with
audit `audit-20260918.json`: all 458 baseline items accounted for exactly once,
189 cleared and 269 still queued (from 161/297), zero newly exposed and zero
unresolved stable matches. The CIBC year-end ROC guard cleared 22 Investor's
Edge and 2 Investor Direct statements (CIBC_IS 36→14, CIBC_ID 34→32); TD, RBC,
HSBC and TFSA counts are unchanged.

`check_progress.py` now reports candidate_integrity passed, validation passed,
queue_review open (269). No review-server restart and no live cutover occurred;
`data/ledger.sqlite` remains untouched. Remaining flagged 2026 statements and
root-level semantic questions (Rogers mapping, TD SOXS option relationship,
SLV expiry) are unchanged and still require evidence review.

## 2026-09-12 — resumed and delegated

Read the completed two-build report and regenerated `audit-final.json` from the
candidate. Reproducibility passed. Queue count is 297 (baseline 458).

Started three bounded agents:

| Agent | Model | Owned work | Completion evidence |
|---|---|---|---|
| validation_runner | Luna | Validation runner, logs and state checker | Command exit codes and required artifacts |
| queue_dispositions | Sol | Stable-key item dispositions and parser triage | All 458 original items accounted for; all candidate items covered |
| candidate_checks | Luna | Candidate integrity, preserved state, PDF hashes and geometry | Hash/integrity assertions and geometry report |

Root owns integration and evidence-dependent semantics. Agents must not clear
warnings, mutate live data or claim completion from lower counts alone.

The current candidate's five flagged 2026 statements are TD USD March, RBC main
March, TD CAD February, TD USD January and RBC main January. The previously named
CIBC August, TD CAD June, RBC June and TD CAD April statements no longer have
quality flags. TD CAD March DRIP residual is also absent.

The January RBC identity investigation includes an ETF name containing an integer
(`20 PLUS YEAR`), potentially mistaken for a financial-column boundary. Sol is
checking this pattern. Backdated activity and adjusted option relationships remain
root-level semantic questions requiring evidence, not automatic repairs.

## How to resume

1. Read PLAN.md and this log; inspect generated step-state files before rerunning.
2. Use VALIDATION.md, AUDIT.md and CANDIDATE.md once their agents finish.
3. Failed or missing checks remain failed/pending. Inspect their log paths; do not
   repeat successful expensive work unless code or source inputs changed.
4. Any parser change invalidates the candidate's relevance even if its old hashes
   still pass. Rebuild a new candidate twice after final parser changes.
5. Record completed commands, results, remaining evidence and server database here.

## Candidate checker transition: stale baseline detected

The automated candidate checks passed candidate semantic hash, reproducibility,
PDF manifests, candidate preserved-state counts, preferences, SQLite integrity and
foreign keys. They failed the comparison against today's live source: its semantic
hash changed and provider mappings increased from 148 to 158. The older candidate
must not replace this newer reviewed state. Build again from the latest baseline
after final parser decisions. Geometry was correctly not started by the checker.

One skipped source/run was also flagged. Root requested examination of its exact
reason: an explicitly recognized non-broker PDF is a supported exclusion, whereas
an unexplained skipped source is a blocker. This distinction must be encoded in
the checker without silently allowing all skipped sources.

## Disposition audit and next approved repair

Sol's stable-key checker accounted for all 458 original entries exactly once:
161 have no candidate warning flags and 297 remain queued; no missing matches or
newly exposed queue statements. This is flag accounting, not blanket source sign-off.

Sol confirmed that RBC's parser, before shared name matching, splits a description
at its first numeric token. It truncates the printed `20 PLUS YEAR` fund name.
Root approved replacing that boundary with the financial tail and requiring a
synthetic regression preserving quantities, signs, cash and raw evidence. The
candidate will need rebuilding after this semantic change as well as for live
curated-state drift. A proposed Rogers mapping is not approved pending analysis
of existing same-currency holdings-name evidence and share-class ambiguity.

## Procedural execution checkpoint

RBC 2.8.6 now preserves numeric product names before the financial columns;
the targeted regression passes. A fresh two-build candidate is running at
`temp/queue-repairs/verified-20260912.sqlite` from the newer live curated state.
The candidate agent owns execution, state recording, integrity checks and guarded
geometry enrichment. No review-server restart or live cutover has occurred.

The elevated Python suite ran successfully through the environment: 237 tests
passed and one synthetic-corpus audit failed. The TD synthetic fixture contains
an added purchase with a printed running balance of -49,649.99 but retains its
old closing balance of 360.00. Luna owns correcting that inconsistent fixture
and its replacement anchors, then running the final validation procedure. This
does not authorize changing a real statement amount or inserting a balancing row.

Root reviewed the automation and requested stronger candidate checks for actual
curated record content, not only counts, and for absence of active content on
the explicitly excluded tax document. Sol owns exhaustive stable-key queue
accounting against database-derived flags and the next candidate's audit.

## 2026-09-13 — resumed after agent usage interruption

The fresh two-build candidate completed reproducibly; its wrapper stopped at
the stronger curated-content comparison before geometry. The candidate agent
is diagnosing semantic values separately from regenerated observation metadata.
The fresh audit is `temp/queue-repairs/audit-20260912.json`; exhaustive dispositions
are in `temp/queue-repairs/dispositions-20260912/`. All 458 original items remain
accounted for: 161 cleared flags, 297 still queued, no missing or new keys. The
RBC numeric-name repair removed TLT unresolved rows, but that statement still
has an ambiguous Rogers dividend. Five 2026 statements therefore remain flagged.

The synthetic fixture correction passed targeted checks and a full run reported
238 Python tests, 17 frontend tests, Ruff, frontend build and documentation checks
passing. Yahoo export now skips non-positive quantities rather than emitting zero
lots. The validation agent is ensuring final input fingerprints match the actual
checked source files and excludes generated bytecode from those fingerprints.

Root approved the documented `cash_effective_precision` implementation for the
source-backed later-posted RBC tax reversal and TD dividend. Sol owns the bounded
parser/persistence/reconciliation/holdings change and its regressions. Printed
dates stay unchanged, exact cash dates stay null for statement-period evidence,
and intra-period daily cash remains uncertain. Closing checkpoints already include
these amounts and must never receive them a second time. Ambiguous duplicate
evidence remains unresolved. This implementation requires another candidate build
after code review; the current candidate is a verification checkpoint, not a final
cutover candidate. Validation and candidate agents have been notified of this gate.

## 2026-09-14 — continuation checkpoint

Resumed Sol's cash-precision implementation and the candidate/validation agents
after another usage-limit interruption. The current candidate is still a
checkpoint under the previous hash projection; no live cutover occurred.
TD historical holding triage is recorded in `TD_TRIAGE.md`: 39 escrow and 17
Battery Technologies rows lack sufficient identity evidence for a parser repair.
Five of those source pointers still require visual/source review.

Computer-use inventory was checked again through the available runtime after
reading its skill. It returned no apps and no browsers. Desktop/narrow-screen
visual workflows therefore remain unverified; API and database checks do not
substitute for visual PDF highlighting tests.

The cash-precision implementation now persists the precision in schema v13 and
parser contract v7, preserves explicit RBC `AS OF` reversal dates, and accepts
the reviewed TD prior-month-end dividend shape only inside a complete cash
section. Reconciliation admits a unique period-owned row only in its owning
statement equation. Holdings ignore it before that period, report timing
uncertainty within it, and rely on the closing checkpoint afterward without
double counting. Shadow report v3 records semantic hash projection v2 so an old
report fails compatibility rather than resembling physical source drift.

## Validation automation hardening

The runner and checker now share canonical input manifests through
`validation_inputs.py`. Each step records before, after and current content
hashes while excluding generated bytecode, package installs and build output.
The checker rejects the earlier successful state because it lacks these
manifests; that state remains historical evidence only. Self-checks cover
acceptance of a valid state and rejection of missing or stale inputs.

The database-only review-server preflight wrote
`temp/queue-repairs/server-db-preflight.json` and passed the current candidate
queries: 562 canonical statements, 297 quality rows and five linkable source
references. HTTP identity, PDF hashes and geometry links await the final
candidate and an explicit review-server restart.

## Candidate verification checkpoint

The 2026-09-12 candidate passed its narrowed curated comparison and geometry
enrichment. Its later independent hash check was rejected because the live
source had a later market mapping verification pass: 158 verified mappings
were present in both databases, but the checkpoint ended at
2026-09-12T11:35:15Z and the live source reached 2026-09-13T11:35:31Z.
`verified_at` is preserved by import and remains a checked field. This is
post-build live state drift, alongside the intentional hash-schema version
change, not parser data loss.

The next candidate is prepared as `verified-20260914.sqlite` with report
`rebuild-20260914-report.json`; execution awaits acceptance of Sol’s
initial-cash guard.

## Final validation checkpoint after cash precision and export updates

The current shared-manifest runner completed successfully on 2026-09-15:
243 Python tests passed, Ruff passed, 17 frontend tests passed (0 failed), the frontend
production build passed, and both documentation build and check passed. The
fresh state is `temp/queue-repairs/validation/20260915T063004Z-9097a13e/state.json`;
`check_validation.py` accepted it with matching before/after/current hashes.
This validates code and documentation inputs; candidate rebuild and
review-server endpoint verification remain separate gates.

The 2026-09-16 freshness pass produced
`temp/queue-repairs/validation/20260916T062657Z-5cd91d8a/state.json`, which
`check_validation.py` accepted. All six steps were fresh and reused from the
2026-09-15 state with preserved log provenance and zero exit codes: 243 Python
tests passed, Ruff passed, 17 frontend tests passed, the frontend build passed,
and both documentation gates passed. Reuse safety also rejected stale or
missing artifacts and malformed or duplicate prior states. Candidate rebuild
and review-server endpoint verification remain separate gates.
