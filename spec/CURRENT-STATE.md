# Current state

## Live RBC exact fund-name checkpoint — 2026-09-27

RBC 2.8.22 resolves an unresolved purchase/sale only when its complete activity
name appears directly beside one unique holding symbol in the same currency.
The August and November 2023 account 8036 purchases now resolve to the printed
ZCM holding. Both duplicate PDFs for each month were replayed after a shadow
audit and local backup. All transaction financial/source fields and all
holding fields are unchanged; all four extracted statements have no quality
flags. Database integrity and foreign keys pass.

These were noncanonical unresolved warnings: the canonical queue remains 153
statements, eight unresolved identities, four quarantines, eight residuals and
571 incomplete checks. No noncanonical statement has remaining quality flags.
Validation: 411 tests, Ruff and the frontend build pass. This supersedes the
previous checkpoint.

## Live RBC assignment replay — 2026-09-27

Replaying April 2022 source 184 with the existing RBC 2.8.21 parser recovers
the printed three-contract NTR call assignment. Its blank cash cell is NULL,
replacing the older extraction's unprinted zero. Every other transaction
financial/source field and all holdings are unchanged. PDF page 3 was visually
checked; a shadow audit and local backup preceded activation. All 15 source
reconciliation checks now pass, and database integrity/foreign keys pass.
No parser code change was needed; the current code already passed the 408-test
suite and build gates at the preceding checkpoint.

The canonical queue is now 153 statements, eight unresolved identities,
four quarantines, eight residuals and 571 incomplete checks. This clears one
statement and nine incomplete checks. Documentation generation/check passes.
This supersedes the preceding measurement.

## Live January 2023 layout checkpoint — 2026-09-27

TD 2.10.32 recognizes the unqualified COMMON SHARES heading and an explicitly
closed 100%-cash portfolio. Source 287 now has complete CAD/USD snapshots;
eight previously skipped USD holdings match the PDF quantities, prices,
book costs and values. One PDF was replayed after shadow verification and a
local backup. All transactions and pre-existing holdings are unchanged.
Integrity and foreign keys pass. The January statements' remaining checks
are missing prior checkpoints, not incomplete extraction.

The canonical queue remains 154 statements, eight unresolved identities,
four quarantines and eight residuals. Incomplete checks rise from 575 to 580
as newly recovered positions expose their missing prior checkpoints. Validation:
408 tests, Ruff, frontend build and documentation checks pass. This supersedes
the previous checkpoint.

## Live legacy fund-exchange checkpoint — 2026-09-27

TD 2.10.31 captures the leading fractional quantities on two April 2016
Stock Exchange rows. The TDB968C debit and TDB161C credit now reconcile with
the printed holdings and reinvestments. One PDF was replayed after shadow
verification and a local backup. All transaction dates, cash amounts,
currencies, source rows and existing holding fields are unchanged; only the
two previously absent unit quantities and their identities are recovered.
Integrity and foreign keys pass.

The canonical queue falls to 154 statements and 575 incomplete checks,
clearing April 2016 CAD and 21 blocked position checks. Eight unresolved
identities, four quarantines and eight residuals remain. Validation: 402 tests,
Ruff, frontend build and documentation checks pass. This supersedes the
previous checkpoint.

## Live CIBC split checkpoint — 2026-09-27

TD 2.10.30 captures the May 2022 printed CIBC additional-share credit.
The live equation reconciles 1,200 opening shares plus 1,200 additional shares
to 2,400 closing shares. One PDF was replayed after shadow verification and a
local backup. Transaction dates, cash amounts, currencies, source rows and
all existing holdings are unchanged. Database integrity and foreign keys pass.

The canonical queue remains 155 statements, eight unresolved identities,
four quarantines and eight residuals. Incomplete checks fall from 613 to 596;
the affected statement still has unavailable valuation checks. Validation:
400 tests, Ruff, frontend build and documentation checks pass. This supersedes
the previous checkpoint.

## Live Altaba predecessor checkpoint — 2026-09-26

TD 2.10.29 recovers the two unpriced October/November 2019 predecessor
holdings, retaining signed book cost/gain and NULL price/value. AABA remains
separate from the escrow claim. Both months reconcile at 400 shares; December
reconciles the predecessor's 400-share removal and the escrow's 400-unit
receipt. Existing printed dates and statement-period exchange timing are
unchanged. One PDF was replayed after shadow verification and a local backup.
All existing transaction and holding financial/source fields are unchanged.
Integrity and foreign keys pass.

The live canonical queue is 155 statements, eight unresolved identities,
four quarantines, eight residuals and 613 incomplete checks. All remaining
quarantines are HSBC option quantity glyphs. This clears one additional
statement and 33 incomplete checks. Validation: 395 tests, Ruff, frontend
build and documentation checks pass. This supersedes earlier measurements.

## Live Battery checkpoint — 2026-09-26

TD 2.10.28 and resolver v14 recover 68 Battery Technologies common-share
holdings and resolve the printed defunct-security removal. Its share equation
reconciles 1,000 minus 1,000 to zero. N/D prices/values remain NULL; printed
book costs and modern loss amounts are retained. Eighteen PDFs were replayed
after a shadow audit and local backup. All existing transaction financial/source
fields and holding financial/source fields are unchanged. Each addition matches
a prior source quarantine. No provider mapping was assigned. Integrity and
foreign keys pass.

The canonical live queue falls from 170 to 156 statements. Unresolved identities
fall from nine to eight, quarantines from 74 to six, and incomplete checks from
1,559 to 646. The same eight residual equations remain. Two Altaba holdings and
four HSBC option quantity glyphs remain quarantined. All four originally named
statements have no quality flags. Validation: 391 tests, Ruff, frontend build
and documentation checks pass. This supersedes earlier measurements below.

## Live Nortel checkpoint — 2026-09-26

TD 2.10.27 and resolver v13 recover 87 Nortel common-share holdings using
the reviewed security identifier, retaining a blank broker ticker and NULL
N/D prices and values. All 24 affected PDFs were replayed after shadow
verification and a local backup. Existing transaction financial/source fields
and holding financial/source fields are unchanged; each added holding matches
a prior source quarantine. No provider symbol is assigned. SQLite integrity
and foreign keys pass.

The live queue remains 170 statements with nine unresolved identities and
eight residuals. Quarantines fall from 161 to 74, and incomplete checks from
1,753 to 1,559. The eight residual equations are unchanged. Remaining
quarantines comprise 68 Battery holdings, two Altaba holdings and four unreadable HSBC option
quantity rows. Validation: 382 tests, Ruff, frontend build and documentation
checks pass. This supersedes the earlier same-day measurements below.

## Live BMO distribution checkpoint — 2026-09-26

TD 2.10.26 recovers two backdated distribution reclassification rows from
the March 2022 current cash table, preserving their December dates and
signed cash amounts with statement-period precision. The printed capital-gain
quantity is retained without creating a share movement. One source PDF was
replayed after a shadow comparison and local backup; all existing transaction
financial/source fields are unchanged, and the only additions are the two
previously quarantined rows. SQLite integrity and foreign keys pass.

The live queue remains 170 statements, nine unresolved identities, eight
residuals and 1,753 incomplete checks. Quarantines fall from 163 to 161;
the affected statement still has an unavailable holding identity/value.
Validation: 376 tests, Ruff, frontend build and documentation checks pass.
This supersedes the earlier same-day measurements below.

## Live Alcoa checkpoint — 2026-09-26

The live API reports 170 queued canonical statements, nine unresolved
identities, 163 quarantined rows, eight unexplained residuals and 1,753
incomplete reconciliation checks. TD 2.10.25 and resolver v12 distinguish
the original Alcoa Inc. from the new corporation's reused AA listing.
The October 2016 reverse split and November separation now reconcile;
both USD statements have cleared the review queue. A wrapped fund adjustment
also recovered its printed units and zero cash.

Forty-five source PDFs were replayed after shadow verification and a local
backup. Transaction dates, currencies, source rows and all previously present
cash amounts are preserved; the sole missing cash field recovered is an
explicitly printed zero. The existing Yahoo AA mapping now belongs to the
new corporation, retaining its verification metadata. Unmapped historical
generations cannot borrow another company's quote. SQLite integrity and
foreign keys pass. Validation: 370 tests, Ruff, frontend build and documentation
checks pass. This supersedes the earlier same-day measurements below.

## Live Arconic/CDV checkpoint — 2026-09-26

The latest live API measurement is 172 queued canonical statements, 11
unresolved identities, 163 quarantined rows and nine unexplained residuals.
Schema 15 preserves the old ARNC listing as a dated generation, separate from
Arconic Corporation's reused ticker. TD 2.10.23 separates the April 2020
book-value allocation from the subsequent Howmet exchange: old ARNC, new ARNC
and HWM now each reconcile. Resolver v11 additionally resolves the original
COM DEV/CDV disposition while leaving its temporary entitlement unresolved.

Thirteen source PDFs were reprocessed after shadow verification and a local
backup. All transaction dates, printed amounts, currencies and raw source rows
match the pre-repair ledger. SQLite integrity and foreign keys pass. The
statement count is unchanged because other valuation/scope issues remain.
Validation: 364 tests, Ruff, frontend build and documentation checks pass.
This measurement supersedes the earlier same-day checkpoint below.

## Earlier live queue checkpoint — 2026-09-26

The live API reports 172 canonical statements in the review queue, with 13
unresolved identities, 163 quarantined rows, 10 unexplained residuals and
1,767 incomplete reconciliation checks. This supersedes the older candidate
measurements below. The latest targeted TD replay used parser 2.10.22 and
resolver v9 on 13 source PDFs after a shadow comparison and local ledger backup.

Compared with the preceding live checkpoint, this batch recovered 40 Altaba
escrow holdings and resolved 10 escrow transaction identities, reducing
quarantines from 203 and unresolved identities from 23. Alphabet's July 2022
split and the Viatris/Kyndryl share distributions now reconcile. All existing
transaction dates, printed amounts, currencies and source rows were preserved;
five corporate-action rows gained source-backed quantities/classifications.
Incomplete checks fell from 2,262 to 1,767. The statement count remains 172:
unavailable valuations remain flagged. Complete quantity checks additionally
exposed an April 2020 Arconic residual involving ticker reuse, increasing the
residual count from nine to ten; it remains unresolved.

The four originally requested statements (TD April 2025 USD and March 2024 CAD;
CIBC January 2025 and April 2024) have no current quality flags. Validation:
359 tests pass, Ruff passes, frontend build passes, documentation is regenerated,
and SQLite integrity/foreign-key checks pass on the reviewed candidate.

## Queue cleanup implementation — 2026-09-14

Schema v13 / parser contract v7 now model source-backed cash activity whose
owning statement period is known but whose day within that period is not.
`cash_effective_precision = 'statement_period'` preserves the printed date,
keeps `cash_effective_date` null, and admits a unique row only to its owning
statement's cash equation. Daily holdings stay uncertain during that period;
the closing checkpoint already includes the row and is never incremented
again. Initial-cash inference refuses to move such activity before the known
history window. RBC `2.8.6` covers the reviewed printed `AS OF` tax reversal;
TD `2.10.2` covers the reviewed prior-month-end dividend shape. Duplicate
candidates remain incomplete. Shadow report v3 records semantic-hash projection
v2, allowing compatibility checks to distinguish an old projection from source
file drift.

The last completed candidate measurement remains the 297-statement checkpoint
below. A post-implementation rebuild and audit are in progress; no new queue
count is claimed here and the live ledger has not been replaced.

## Queue cleanup checkpoint — 2026-09-12

The non-live `temp/queue-repairs/verified.sqlite` candidate was built twice from
all 363 PDFs with matching semantic hashes and unchanged PDF manifests. Source-
backed CIBC, RBC, TD and HSBC parser repairs reduced the canonical statement
review queue from 458 to 297. Five 2026 statements remain flagged. Reduced counts
do not prove that every remaining extraction or equation is correct.

The candidate checker subsequently detected live-state drift: provider mappings
increased from 148 at build time to 158. The candidate is stale relative to those
new changes and must be rebuilt before cutover. Its own semantic hash, SQLite
integrity, foreign keys and preserved build-time curated counts still pass.

Remaining 2026 evidence includes adjusted option relationships, inconsistent
printed option expiries, backdated cash activity without a posting-interval model,
and unresolved names. The live ledger has not been replaced. The durable execution
plan and delegated validation/audit procedures are under `task-extract-cleanup/`;
private item-level diagnostics and generated step state remain under `temp/`.

## Investor audit — 2026-09-09

The live baseline remains `data/ledger.sqlite` (schema 11, through July 31,
2026). Integrity and foreign-key checks pass. Canonical statement selection
leaves 55 unresolved buy/sell identities (the earlier raw count included
duplicate revisions) and 159 unexplained residuals: 107 position, 22 cash,
and 30 cash-summary checks. The local inventory groups every finding by
institution, parser layout, period, native currency, check type and reason;
position units remain separated by instrument.

`temp/investor-audit/repaired.sqlite` is a non-live schema-12 candidate rebuilt
twice from all 363 immutable PDFs. Both semantic fingerprints match; PDF
hashes, the source semantic fingerprint, portfolio preferences and account IDs
are unchanged. The build preserves 21 accounts, 148 candidate/verified provider
mappings, 16 reviewed resolution candidates, 12 reviewed lookups, and both
symbol normalizations. No manual anchors or manual transaction overrides were
present to transfer. The copied configuration matches the original.

The candidate contains 579 statements, 5,016 transactions and 9,019 position
snapshots; it reaches August 31 because the complete corpus contains three
newer source PDFs. Four August logical statements are added. Two old TD January
statement identities become February identities; the source header was visually
checked and prints February 28, 2026. No source PDF was removed or altered.

The candidate retains 55 unresolved canonical buy/sell identities and 118
unexplained residuals (95 position, 23 cash). The TD `2.10.0` fix removes all
30 erroneous legacy cash-summary comparisons: prior-period cash equivalents
were being compared with current cash. The source PDF was visually checked,
and all 40 cash scopes across the five affected PDFs now agree with printed
closing cash. A synthetic fixture protects this distinction. Sampled RBC
debits, CIBC option expirations, TD zero-cash reinvestments, and HSBC cash
transfers match PDF quantities and cash signs. Remaining interval differences
are unresolved evidence, not balancing adjustments; the net count reduction
does not establish that every interval is correct.

Geometry enrichment processed 362 sources and 3,096 pages: 19,150 exact and
1,469 unique-token matches, with 298 ambiguous and 190 unmatched items left
unlinked. Semantic hashes still match after geometry enrichment.

Investor code now includes summary/downloads/review queue within Verify, explicit partial totals/coverage, chart
gaps for unavailable periods, account-value-change labeling without benchmark
overlays, consistent portfolio filters, native-currency CSV exports, supported
Yahoo-short handling, translated query states, keyboard focus styling and
route-level loading. A candidate review server is configured at port 5175.

Validation: 226 Python tests and 17 frontend tests pass; Ruff and the production
frontend build pass. Documentation is rebuilt and checked. Review API identity
is `Trade History API`; overview, quality, Monthly, Performance, transactions,
statements and all three CSV endpoints return 200 against the explicit candidate.
Five exact source references have matching rectangles and hash-verified PDFs.
The large Yahoo-skip-list header failure discovered during this check is fixed
and has a Unicode/truncation regression. These HTTP checks are not visual UI QA.

Cutover remains blocked on complete interval/source sign-off and desktop/narrow
browser review. Computer-use reports no available browsers and cannot create
an in-app tab, so visual navigation, masking tooltips and bidirectional PDF
highlighting have not been verified in this audit. Local audit/check reports
remain under `temp/investor-audit/`; they are private, disposable artifacts.

## Historical implementation review — July 2026

Implementation review: **2026-07-20**. Parser v2 and the reconciliation engine
were validated in fixtures, full-corpus shadow builds, and a reproducible
two-build fingerprint comparison. The signed shadow was cut over to the real
`data/ledger.sqlite` profile on 2026-07-19; the pre-cutover database remains as
a timestamped local backup.

## Product surface

- The FastAPI backend and React GUI build and run.
- The GUI has Transactions, Monthly, Performance, Research, Visualisations,
  Verify extraction, and Settings tabs.
- Statement/PDF review endpoints are read-only. Preferences are written to
  `data/config.json`; ledger mutation is CLI-only.
- Ingestion stages one validated PDF source in a savepoint and activates it
  atomically. A failed parse, validation, staged write, or explicit skip keeps
  the prior active extraction.
- The current worktree uses CIBC `2.9.1`, HSBC `2.5.1`, RBC `2.8.6`, and TD
  `2.10.2`.
  They retain semantic source page/line evidence, explicit snapshot scopes,
  and quarantine rather than fabricate unsupported values. Word/box geometry
  is rebuilt separately after semantic activation.
- Monthly, Performance, and Visualisations now consume one read-only scoped
  holdings service. Monthly renders checkpoint/provenance, reported versus
  reconstructed/incomplete state, reconciliation, and stale/unpriced quality
  fields without mutating the ledger.
- Verify extraction now renders statement-owned physical pages, uses
  evidence-specific rectangles and bidirectional pane-local selection, places
  financial rows first, and shows structured scope issues/reconciliation at
  the bottom. Its unresolved/incomplete/unreconciled filters are read-only.
- Schema v13 constrains new ledger currencies to CAD/USD, validates canonical
  business dates/UTC timestamps and SHA-256 text, and stores replaceable PDF
  geometry separately from `ev2` semantic evidence. It adds explicit statement
  pages, scope blockers, structured reconciliation reasons, and printed
  opening/change/closing snapshot totals. Verify reads
  persisted exact links; ambiguous/unmatched rows remain visibly unlinked.
- Transactions exposes initial-position anchors separately from broker events.
  Transactions and Monthly can deep-link exact source rows into Verify; the
  preference is controlled in Settings. Monthly no longer repeats a portfolio
  column, and its tickers link to Research.
- The CLI now has a guarded shadow build/compare/sign-off/cutover/rollback
  workflow. Building a shadow never changes the live ledger; cutover requires
  a signed local review report, a stopped backend acknowledgement, and an exact
  live-filename confirmation.

## Validation and corpus audits

- The committed synthetic-fixture suite covers 14 files. Its extraction audit
  emits 18 statements with zero duplicate keys, zero contract errors, zero
  calculable cash residuals, and zero calculable position residuals. One annual
  RBC fixture and two parser-only HSBC edge fixtures are intentionally
  unclaimed because their generic fixture paths/headers are not production
  broker recognition inputs.
- The 324 stored text dumps produced 323 valid parses and one explicit tax
  document skip; there were zero invalid, unclaimed, or failed files, zero
  contract errors/warnings, and zero duplicate statement keys. The audit still
  reports 287 unbalanced calculable cash checks, 196 incomplete cash checks,
  and 574 unbalanced position intervals: these are unresolved quality findings,
  not hidden adjustments.
- All 338 source PDFs produced 337 valid parses and one explicit tax document
  skip; there were zero invalid, unclaimed, or failed files, zero contract
  errors/warnings, and zero duplicate statement keys. The read-only parser
  audit reports 298 unbalanced calculable cash checks, 205 incomplete cash
  checks, and 588 unbalanced position intervals. The reconciliation engine now
  persists equivalent scoped outcomes when the ledger is ingested or rebuilt;
  these audit counts are not a rerun against the dated live database.
- Reconciliation regressions cover persisted position components and residuals,
  cash settlement dates across statement ownership, adjacent cash continuity,
  position and portfolio totals, incomplete scopes, idempotent rebuilding, and
  a TD bundled-period golden fixture with no unexplained cash or position
  result.
- The normal structural checks are run before a phase is completed: Python
  tests, Ruff, the frontend production build, and generated-docs build/check.
- On 2026-07-20, a fresh schema-v11 shadow rebuilt the full unchanged PDF tree
  with CIBC/RBC/TD `2.7.0`. A prior two-pass build passed its deterministic
  content fingerprint; the final fund-code correction was then checked in a
  fresh one-pass shadow. TD May 2026 owns CAD pages 2–4 and USD pages 6–9;
  both position/cash/summary scopes are complete and all eight printed total
  equations reconcile. NTR is +1,000 units and its one-line evidence maps
  uniquely to physical page 3. The RBC April 2026 reinvestment persists as
  +21.704 `RBF607` units at the printed price with zero cash effect. The CIBC
  May disclosure page is excluded. Targeted TD layout enrichment produced 78
  exact and 13 unique-token links with zero ambiguous/unmatched evidence.
- On 2026-07-15, `ledger shadow build` parsed all 338 source PDFs twice into
  `data/ledger.vnext.sqlite`; both target content fingerprints matched and the
  before/after PDF manifest matched. The shadow contains 548 statements, 757
  canonical instruments, 3,382 transactions, 7,955 position snapshots, 625
  cash balances, and 9,789 reconciliation results. Its redacted comparison
  report is pending human source spot-check/sign-off; no cutover occurred.
- On 2026-07-17, the latest disposable post-repair shadow parsed the same 338 PDFs with
  CIBC/RBC/TD `2.2.0` and HSBC `2.1.0`. The PDF manifest was identical
  before/after. It contains 548 statements, 658 instruments, 3,519
  transactions, 6,669 position snapshots, 625 cash balances, 105 initial
  positions, and 8,490 reconciliation results. Its referenced-symbol audit has
  286 instrument/currency identities, zero reserved/invalid symbols, zero
  `TO`/`FROM` instruments, zero negative reported non-option positions, and
  zero reversed-sign equity buys/sells. This disposable build did not request
  the two-build reproducibility check and was not signed off or cut over.
  TD `2.2.0` retains 132 additional valid transactions, eliminates all 141
  instances of the former name-only buy/sell identity quarantine reason, and
  resolves the May 27 VELO buy to its exact same-statement holding. The false
  May 30 VELO inferred initial is absent.
- On 2026-07-18, a fresh disposable shadow parsed all 338 PDFs with CIBC/RBC/TD
  `2.3.0`; the before/after PDF manifest remained identical. It contains 548
  statements, 657 instruments, 3,519 transactions, 6,669 position snapshots,
  625 cash balances, 103 initial positions, and 8,490 reconciliation results.
  A new rebuildable holding-name reconciliation pass resolved 79 of the 206
  formerly null-instrument buy/sell rows: 75 from unique same-account/native-
  currency checkpoint evidence and four from strict portfolio-wide evidence.
  Remaining unresolved buy/sells are 127 (CIBC ID 70, CIBC TFSA 4, HSBC 1,
  RBC 30, TD 22); generic or ambiguous names remain unresolved. Invalid/
  reserved referenced symbols, negative reported non-option positions, and
  reversed-sign equity buys/sells remain zero. USD Barrick name fallback is
  now `GOLD`, while CAD remains `ABX`. Position results moved from 4,591 to
  4,094 incomplete inputs and from 2,477 to 2,892 reconciled results; 82 newly
  calculable intervals expose real residuals instead of being hidden as
  incomplete. This shadow was not signed off or cut over.

- On 2026-07-19, a fresh disposable shadow parsed the unchanged 338-PDF
  manifest with CIBC `2.5.0`, RBC/TD `2.5.1`, HSBC `2.4.0`, and resolver v5. It contains
  548 statements, 644 instruments, 4,236 transactions, 6,737 position
  snapshots, 648 cash balances, 45 initial positions, and 8,824 reconciliation
  results. Cash results are 827 reconciled, 42 unexplained residuals, 402
  incomplete inputs, and 17 missing-prior checks. Position results are 1,033
  reconciled, 28 unexplained residuals, 6,439 incomplete inputs, 34
  missing-prior checks, and two not-applicable scopes. The remaining position
  residuals are RBC (24) and HSBC (4); TD has none because degraded legacy
  holding tables now remain explicitly incomplete rather than masquerading as
  complete checkpoints. A source audit found zero
  null/contrary quantity signs
  across 360 buys and 223 sells after complete option contracts were prevented
  from collapsing into their root equities. RBC `2.5.1` recovers compact
  historical activity dates and balances and reduced RBC position residuals
  from 42 to 24. TD `2.5.1` retains signed holding quantities: seven negative
  non-option snapshots are source-backed SMCI/RDDT shorts, while NTR has no
  negative equity snapshot. Unrecognized numeric TD holding rows downgrade the
  whole positions scope while retaining readable rows. Two clean rebuilds
  produced the same content fingerprint, the user signed off the report, and
  this database was atomically promoted to the real profile. The prior live
  database is retained as `ledger.backup-20260719T215224Z.sqlite`. A subsequent
  layout-enrichment pass persisted 2,896 pages, 141,250 lines, and 21,808 exact
  evidence links; 2,329 ambiguous and 1,481 unmatched links remain explicit.
  Remaining RBC/HSBC residuals still require source review.

- On 2026-07-19, the schema-v10/parser-contract-v6 worktree produced two clean
  shadow builds with the same content fingerprint and the unchanged 338-file
  coverage: 548 statements and 4,236 transactions, with zero RBC/TD statement
  deltas from the current real ledger. A disposable geometry pass covered 337
  broker sources (the remaining source is an explicit tax-document skip),
  2,896 pages, and 141,250 lines. It produced 24,374 exact, 1,349 ambiguous,
  and 1,156 unmatched evidence matches. Hard audits found zero statements
  without pages, zero incomplete scopes without blockers, zero complete scopes
  with blockers, zero linkable evidence without rectangles, and zero displayed
  evidence outside statement-owned pages. This new shadow remains unsigned and
  was not cut over; the real profile still uses the prior signed July 19
  database until human UI/PDF review approves a separate cutover.

## Listing/provider identity support (fixture validated 2026-07-18)

- Schema v9 separates issuer, security/share class, broker listing, Yahoo
  provider symbol, unresolved candidate, and explicit journal-pair identities.
- Resolver v5 no longer accepts compact HSBC company/ETF names as tickers and
  retains a complete option contract before looking up its root equity.
  Reviewed catalog mappings cover the observed BCE, BMO money-market, Global X
  cash/currency/T-bill, iShares LQD, Nutrien, Rogers Class B, Purpose PSA,
  US Benchmark Treasury, Sprott, TC Energy, TELUS, SPDR BILS, and Vanguard bond
  variants. Unknown names remain queued and absent from financial-row identity.
- On 2026-07-18 the live-profile database was backed up, compatibility-migrated
  from schema v5 to v9, and passed integrity/foreign-key checks. The catalog
  repair repointed 161 transactions, 128 non-conflicting snapshots, and 47
  initial rows; 41 checkpoint collisions remain for clean shadow re-ingest
  rather than merging source facts. The complete observed HSBC pseudo-ticker
  list and bare `RCI` have zero references from transactions, snapshots, or
  initials; Rogers references use `RCI.B`. This was not a full shadow rebuild
  or cutover.
- Yahoo verification is opt-in and requires a unique strong public-name match
  in the expected currency/listing family plus non-empty history. Network
  approval infrastructure was unavailable during this implementation, so
  live Yahoo verification was not claimed; mocked verification and provider-
  symbol selection regressions pass.

## Ticker-change support (fixture validated 2026-07-18)

- Schema v9 preserves old and new tickers as separate canonical instruments
  linked by an effective date and source transaction/evidence. It does not use
  the timeless alias table for this purpose.
- Parser-contract v5 accepts only explicit printed old/new pairs. Generic name
  changes remain incomplete rather than being inferred from names or residuals.
- Reconciliation debits the whole old-symbol balance and credits the new-symbol
  balance at the stored ratio. Holdings, Monthly diff, Performance filters, and
  Research consume the same non-branching lineage; Research constrains each
  ticker's public data to its validity dates.
- Synthetic activation, reconciliation, holdings, and ambiguity regressions
  pass. The 2026-07-19 shadow exercised this code across the full corpus and
  observed no ticker-change source rows; absence of an observed relationship
  does not authorize an inferred one. The promoted live ledger therefore has
  no source-backed ticker-change relationship yet.

## Legacy pre-cutover live-ledger baseline (2026-07-12)

These counts describe the replaced database and are retained only as a
historical comparison with the rebuilt live counts above.

| Item | Count |
|---|---:|
| source files | 338 |
| statements | 444 |
| accounts | 20 |
| instruments | 33,018 |
| transactions | 2,988 |
| position snapshots | 6,203 |
| cash balances | 459 |
| initial positions | 3,339 |
| initial cash rows | 13 |
| quarantine rows | 5,527 |
| annual performance rows | 5 |
| account links | 7 |
| position/transaction links | 483 |

## Implemented parser repairs; shadow review pending

1. **RBC CAD/USD retention is fixed for parser v2.** One monthly physical
   account/period now contains native CAD and USD child scopes; the committed
   fixture and both full audits emit no duplicate statement identities. Existing
   active rows were produced earlier and remain unchanged. The new shadow has
   92 monthly RBC statements and 3 annual RBC reports; the legacy database had
   91 and 6 respectively, so the annual-report difference remains a manual
   review item rather than an automatic cutover decision.
2. **TD bundled-period splitting is fixed for parser v2.** Full and legacy
   period headers split before account scopes, and repeated account fragments
   merge into one logical statement. The full audits report no duplicate keys
   or contract date violations; rows outside a statement period are quarantined
   until a pending-transaction model exists.
3. **No parser v2 numeric fallback turns a failed parse into zero.** Invalid
   quantities, closing balances, incomplete option contracts, and unmodelled
   activity rows are evidence-linked quarantine items. Historical live rows may
   still contain the old parser output.
4. **New parser output has scoped evidence.** Recognized holdings sections and
   cash sections with a valid printed close can be `complete`; unrecognized or
   incomplete sections remain `unknown`. Text-only extraction supplies stable
   page/line evidence, and `pdfplumber` extraction supplies available
   coordinates/words.
5. **Unresolved printed names no longer become tickers.** CIBC account-transfer
   direction tokens (`TO`/`FROM`) have no instrument, name-only identities must
   resolve through reviewed/exact evidence before persistence, and unresolved
   positions are quarantined with a non-clearing scope. HSBC column headers can
   no longer become `CAD`/`USD` holdings.
6. **Derived same-period statements are canonicalized.** Duplicate/reissued
   PDFs remain verifiable, while initials, holdings, transaction lists, transfer
   pairing, and reconciliation use the latest persisted revision once.
7. **Holdings and performance have bounded state.** Complete checkpoint
   omission cannot revive an obsolete initial position, and Performance stops
   carrying an account after 90 days without a checkpoint. CAD/USD remain
   separate native series.

## Confirmed remaining correctness work

1. **The live ledger uses the prior rebuilt identity model.** Schema v9 and
   resolver v5 keep listing, security, issuer, provider symbol, ticker change,
   and journal-pair identities separate. Remaining unresolved candidates are
   review data, not invented financial-row tickers.
2. **The live ledger now contains persisted reconciliation facts.** Position,
   cash, and printed-total equations are source traceable and available to the
   GUI. Incomplete inputs remain visibly incomplete.
3. **Full-corpus cash and position residuals remain material.** The parser
   audit and shadow reconciliation expose them without fabricating balancing
   rows. The largest residuals and the RBC annual-report count difference still
   need source spot-checks before those intervals can be considered reconciled.
4. **The holdings engine is shared and reads the rebuilt live data.**
   Monthly, Performance, and Visualisations now use canonical identity,
   complete scopes, normalized movements, and explicit stale/unpriced status.
5. **Schema-v10 Verify provenance is validated in a non-live shadow.** Exact
   links drive highlighting; ambiguous/unmatched links remain disabled review
   states and are never resolved by guessing. Human PDF/UI review and guarded
   cutover are still required before the live profile receives these changes.

## Operational and documentation limits

- `ingestion_attempts.jsonl`, `quarantine.jsonl`, and `skipped_pdfs.log` are
  regenerated indexes without raw statement text. Historical local log files
  may still need cleanup.
- Cache validity includes source hash, parser version, parser contract, schema,
  and reviewed-identity resolver state. The v2 parser bump makes v1 active
  output stale for a reviewed re-ingest.
- The GUI quality surface is implemented read-only. Shadow build/cutover
  tooling is implemented, but review sign-off and cutover have intentionally
  not occurred.
