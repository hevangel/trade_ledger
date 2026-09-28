# Evidence decisions reserved for root review

## Backdated cash activity

Two 2026 PDFs print unique cash events in a later statement than the event date:
RBC's March tax reversal carries a December date; TD's February dividend carries
a January date. Treating every out-of-period cash row as a duplicate is incorrect.
The existing `cash_effective_date` field requires a single date. A statement period
alone does not prove that date; assigning month-end would fabricate precision.

A defensible extension would preserve the printed date and separately represent
the evidenced posting interval or statement ownership. Monthly reconciliation may
use that interval only when the statement's cash section explicitly includes the
row and duplicate-source checks pass. Daily holdings/cash queries inside the
interval must retain uncertainty. This is a cross-cutting model change requiring
parser contract, persistence, cash reconciliation, holdings-at-date and export
tests, not a broker-specific date substitution. Until implemented and tested,
these warnings remain explicit.

### Source evidence and current fields

- The March 2026 RBC cash section prints a December 31 non-resident-tax
  reversal, explicitly annotates it `AS OF 12/31/25`, and includes the unique
  cash amount in the March statement's running activity. The printed event date
  is known, while the exact posting day within the later statement is not.
- The February 2026 TD cash section prints a January 31 dividend and includes
  its unique amount and running balance in the February statement. The same
  later-statement shape recurs in older TD months, so it is not defensible to
  treat every such row as a duplicate solely because its date precedes the
  statement start.
- `transactions.trade_date` and optional `settle_date` represent exact dates.
  Persistence currently fills the single `cash_effective_date` with the parser
  value, settlement date, or trade date. Cash reconciliation and holdings-at-
  date consume that exact field. `statement_id`, `period_start`, and
  `period_end` preserve where the broker printed the row, but statement
  ownership currently is not a cash-posting interval.

### Model options for root review

1. Add nullable `cash_posting_not_before` / `cash_posting_not_after` bounds,
   leaving `trade_date` as printed and `cash_effective_date` null when no exact
   posting date exists. Statement cash reconciliation can include a unique row
   whose bounded interval is wholly owned by that cash statement; daily views
   inside the interval must report uncertainty.
2. Add a statement-owned cash-activity link or explicit `cash_statement_id`.
   Monthly reconciliation would use the broker's printed cash-section
   membership without claiming any posting day. Date-based holdings would omit
   the row or mark the affected interval uncertain until the next checkpoint.
3. Generalize `cash_effective_date` into a precision-bearing temporal value
   (`date`, `interval`, or `statement_period`). This is cleaner conceptually but
   affects persistence, API/export contracts, ordering, and every replay query.

All options need a uniqueness/duplicate gate using source fingerprint,
account/currency, printed date, type, amount, instrument when present, and raw
evidence occurrence. A later statement may include the row only when its cash
section and running balance establish ownership; neither the statement start
nor end may be substituted as an invented exact posting date.

### Minimal viable implementation assessment

The existing `transactions.statement_id` already records the owning printed
statement, so a second cash-statement foreign key would duplicate that fact.
The smallest explicit model is a `cash_effective_precision` column constrained
to `exact` or `statement_period`. Exact rows keep today's
`cash_effective_date`; statement-period rows leave it null and use their owning
statement only for that statement's cash equation.

The affected implementation surface is bounded but cross-cutting:

- `ParsedTxn` and parser validation: carry/validate the precision; accept an
  out-of-period cash row only when the parser positively marks statement-period
  ownership.
- RBC `_parse_activity` and TD activity parsing: mark only the reviewed reversal
  and prior-month dividend shapes while inside a complete cash section, with a
  parsed amount and running-balance evidence. Other out-of-period rows continue
  to quarantine in `quarantine_unsupported_rows`.
- `transactions` DDL, migration, pipeline write, active-run content hash, and
  shadow copy/export: persist the precision and stop the current fallback that
  writes `trade_date` into `cash_effective_date` for statement-period rows.
- `_cash_components`: accept the current statement ID and include either exact
  dates inside its interval or statement-period rows owned by that statement.
  Reconciliation components then preserve the direct printed cash equation.
- Holdings/date replay and initials: exclude statement-period cash before the
  owning closing checkpoint and expose an uncertainty marker for dates within
  that period; apply it at the checkpoint. API/CSV export must expose printed
  date, null exact cash date, precision, and owning period.
- Duplicate gate: before activation or reconciliation, compare canonical rows
  on account/currency, printed date, type, signed cash, instrument identity when
  present, and normalized evidence. A possible duplicate remains quarantined;
  it is never silently dropped or counted twice.

The two reviewed 2026 rows have sufficient evidence for statement-period cash
ownership: each is inside the broker's cash activity section, carries a unique
signed amount, and participates in the printed running balance. They do not
support an exact posting date. Regression coverage must prove the two cash
equations, duplicate rejection, unchanged printed dates, null exact cash dates,
checkpoint application, uncertain intra-period daily cash, exports, and that an
unmarked out-of-period row still quarantines.

## Adjusted options

A residual between SOXS and an adjusted SOXS1 contract does not establish a dated
conversion ratio or deliverable. Likewise, a trade and holding with different
printed SLV expiries cannot be joined by matching quantities. Accept an explicit
broker correction or corporate-action contract evidence; preserve both printed
identities in the meantime.

## Name resolution

Financial-tail detection must not strip product identifiers such as `20 PLUS YEAR`
from a fund name. A correction must preserve numeric product distinctions and
continue rejecting ambiguous matches. No lower similarity threshold or residual-
driven identity assignment is authorized by this repair.
