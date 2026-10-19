# Reconciliation and holdings

This document owns movement rules, checkpoint reconciliation, and holdings at
a date. `ledger ingest reconcile` now resolves defensible name-only trade
identities and writes deterministic, source-linked checkpoint equations. It
never creates a balancing transaction or changes a reported quantity, amount,
checkpoint, or balance.

## Name-only buy/sell resolution

Before building movement links or equations, reconciliation derives a catalog
from canonical equity/ETF position checkpoints. Each observation retains its
account, native currency, canonical instrument, printed name/raw row, date, and
source evidence. The pass considers only buy/sell rows whose parser outcome is
`unresolved_printed_identity`. The same conservative pass also covers DRIP,
dividend, distribution, withholding, return-of-capital, and named security
transfer identities.
RBC journal rows explicitly labelled `DIVREIN` / `DIV REIN` also qualify;
other journal rows do not. Dividend/reinvestment labels and their two numeric
cells are excluded from the identity comparison, preserving the stored text,
quantity and cash debit. This lets a sold-out position's income resolve from
its earlier printed holding rather than requiring a month-end holding.
Financial
tails are removed separately from each physical/description line so a wrapped
fund product name survives; execution instructions (including CIBC's appended
`ASSIGNMENT OF OPTION` stock-sale note) and reference-only notes
are excluded. CIBC transfer-lane (`TFR TO/FR TYPE`) and reinvest-price notes
are also omitted from the comparison name; its printed `GROWT` truncation
normalizes to `GROWTH`. The original descriptions retain every note. Ambiguous
family names still remain unresolved:

1. normalize broker abbreviations and remove activity verbs, legal suffixes,
   execution references, and the numeric trade tail;
2. require a unique strong match to a position name in the same account and
   currency; then
3. only when no same-account candidate exists, allow an exact or near-exact
   distinctive match that is unique across the portfolio in that currency.

Generic issuer/fund-family text (for example, `ISHARES INC`) and close scores
remain unresolved. The resolver does not query the internet, call the broad
name-to-ticker map, use market prices, or choose the candidate that merely
makes a residual zero. A resolved transaction records `account_holding_name`
or `portfolio_holding_name`, its score, and the supporting position evidence.

This derived link is rebuildable: the pass first clears only those two prior
automatic methods with `resolution_source = 'auto'` (or legacy null) and
recomputes them. Rows marked `resolution_source = 'manual'` are left untouched.
Reviewed aliases, printed symbols, same-statement matches, and reported
transaction fields are untouched. The existing transaction description/evidence
plus checkpoint name/evidence are sufficient, so no second alias table is
required. `instrument_aliases` remains reserved for reviewed user mappings
rather than inferred corpus observations.

## Persisted checkpoint equations

Holdings pricing requires an explicit provider mapping when two instruments
share a broker ticker, native currency and asset type. An unmapped generation
does not fall back to the shared ticker and borrow another company's quote.
Unique-ticker fallback and separately keyed option contracts are unchanged.

HSBC fill groups are identified from adjacent compatible trade rows followed
by a unique printed order reference. Cash replay counts the terminal printed
aggregate once and treats preceding blank cells as covered only while every
source fill remains present and compatible. The cash equation records those
constituents with zero contribution for evidence attribution, without changing
their NULL reported amounts. Holdings uses the same membership validation.
Unreferenced, conflicting or incomplete groups retain missing-cash warnings.

The reviewed QQQ March 15, 2024 PUT relationships apply OCC
[53848](https://infomemo.theocc.com/infomemos?number=53848) on December 27,
2023: strikes 225 and 250 become 224.78 and 249.78, with contract count
unchanged. These are dated contract transitions, not timeless symbol aliases.
Reviewed relationships are selected within their native-currency scope; a USD
contract relationship must not add checks to an unrelated CAD section.

The reviewed SOXS option relationship in `data/ticker_changes.json` applies
only to the USD January 15, 2027 strike-34 CALL. OCC
[58364](https://infomemo.theocc.com/infomemos?number=58364) establishes the
March 5, 2026 SOXS-to-SOXS1 contract adjustment. Contract count and strike
remain unchanged, so the position ratio is one; the five-share deliverable
must not be used as a contract-count ratio. TD's printed `5SOXS` root already
normalizes to SOXS1 for this exact contract. Other contract generations retain
their separate identities.
Holdings-at-date merges source-free reviewed changes into dated replay before
ordinary transactions on the effective date. These are internal derived
events, never fabricated transaction records. A later complete snapshot already
includes the change and prevents the event from being applied twice.

### Reviewed option splits with printed incremental adjustments

`option_splits.py` records reviewed OCC notices for NVDA (June 10, 2024,
[54623](https://infomemo.theocc.com/infomemos?number=54623)), AVGO (July 15,
2024, [54716](https://infomemo.theocc.com/infomemos?number=54716)), and MSTR
(August 8, 2024, [54883](https://infomemo.theocc.com/infomemos?number=54883)),
and SMCI (October 1, 2024,
[55298](https://infomemo.theocc.com/infomemos?number=55298)).
These ordinary option contracts multiply contract count by ten and divide
strike by ten; the premium multiplier stays 100.

TD prints the new contract and only the incremental nine contracts per old
contract as a zero-cash `Adjustment` or `Stock Split`. Preserve the native
CAD/USD account currency; old and new contracts must share that currency.
Reconciliation and holdings-at-date use
the same dated candidate lookup. It requires the ordinary root, expiry,
put/call, native currency, multiplier and strike relationship, a unique
canonical adjustment row, and a prior balance that supports the exact signed
printed increase. An accepted event removes the old balance and credits the
full new balance at the transaction date, before subsequent trades or expiry.
Reconciliation components on both contracts point to that printed transaction;
the public relationship evidence is the reviewed OCC notice. Existing new
contract balances are additive. No printed quantity, instrument, amount or
source row is rewritten, and no balancing transaction is inserted. An
unsupported or inconsistent adjustment retains ordinary replay and remains
reviewable. Duplicate adjustment rows are not accepted as a split relationship.

Each generated result belongs to a current `snapshot_set`, its statement, and
the statement's ingestion run. Position and cash components point to the exact
transaction rows used in the equation; those rows in turn point to source
evidence. A result can therefore be traced back to a source statement without
copying statement contents into logs.

### Positions

For each chronological `(account, currency, position scope)` checkpoint pair,
the engine compares the union of canonical `instrument_key` values in the
prior and current scopes:

```text
expected_close_quantity = prior_reported_quantity
                        + SUM(position_delta after prior checkpoint through current)
position_residual        = current_reported_quantity - expected_close_quantity
```

An instrument missing from a **complete** current scope has a reported close of
zero. A newly reported instrument starts from zero. The engine only evaluates
the equation when both scopes are complete. A first checkpoint is
`missing_prior_checkpoint`; an incomplete current or immediate prior scope is
`incomplete_input`. Transactions which could affect a position but lack an
instrument or a usable quantity/delta also make the interval incomplete rather
than silently contributing zero.

If the prior statement period does not end on the calendar day immediately
before the current period starts, the checkpoint interval is also
`incomplete_input`: transactions from the unobserved period cannot be assumed
absent. For option expiration/assignment/exercise, brokers may print an
absolute contract count. When that magnitude can close all or part of the
position immediately before the event, replay directs it toward zero; otherwise
the stored parser delta remains and normal incomplete/residual rules apply.

An explicit ticker change is replayed across the whole interval: immediately
before the effective date, the engine debits the complete old-symbol balance
and credits the new-symbol balance multiplied by the stored ratio. Interval
replay tracks balances by `instrument_id` so a successor that already exists in
the prior checkpoint receives the moved quantity additively. The same source
transaction is therefore an auditable negative component for the old instrument
and positive component for the new one. It never derives a ticker relationship
from the closing residual.

A reviewed ticker change (`instrument_ticker_changes.status = 'reviewed'`,
recorded by `ingest apply-ticker-changes` from the committed
`data/ticker_changes.json`) carries no printed transaction row. When its
effective date falls inside the interval, the replay moves the whole
predecessor balance to the successor after ordinary transactions are applied,
with no reconciliation components because there is no transaction to cite.
The predecessor's rollforward row is then superseded — status
`not_applicable` with the successor, date, and resolution method in the
reason — while the successor's check opens from the moved balance. A rename
effective after an interval never touches it. Reviewed records are curated
state: re-ingest never deletes them, and both printed symbols stay distinct
instruments.

Reviewed symbol normalizations (`instrument_symbol_normalizations`, applied
by `ingest apply-symbol-normalizations` from `data/symbol_normalizations.json`)
are the complementary case where no rollforward is needed: the printed and
canonical names are one instrument, so extraction already books every period
under the canonical instrument and reconciliation sees a single continuous
lineage. The printed symbol survives only in the rule record and in
statement raw lines.

Zero-cash DRIP reinvestment echoes (TD prints each month-end reinvestment on
the next statement, dated the prior pay date — see `spec/parsers/TD.md`)
settle inside the printing statement's checkpoint interval even though the
printed date precedes the prior checkpoint. Interval replay and position
movement attribution therefore include a pre-period `reinvest_dividend` row in
the interval of the statement that recorded it, and exclude such rows from
earlier intervals that merely contain the printed date. Out-of-period cash rows
stay quarantined and never reach replay. They can include unique later-posted
events; quarantine does not establish that they duplicate prior activity.

RBC can likewise print a prior-month DRIP price correction pair in a later
statement's complete cash section. When the parser marks both signed journal
legs with `statement_period` cash precision, position replay and movement
attribution assign them to the printing statement's interval, while keeping
their printed dates. A missing intervening statement still makes the checkpoint
interval incomplete.

For an empty scope, one scope-level result is stored. It records the same
missing-prior or incomplete condition, or `not_applicable` when both complete
checkpoints are known empty and no unresolved movement is present.

### Cash

The direct cash equation is evaluated for each cash scope with a printed
opening and closing balance:

```text
expected_close_cash = reported_opening_cash + SUM(cash_delta)
cash_residual       = reported_closing_cash - expected_close_cash
```

Exact cash movements are selected by account, currency, and the statement's
calendar period using `cash_effective_date` (falling back to `trade_date` for
legacy rows). A unique `statement_period` row is selected only for its owning
statement; duplicate candidates make the equation incomplete. This preserves the
broker-specific settlement contract: a trade shown in one statement can be a
cash component of the next statement if it settles there. A missing cash effect
or printed opening makes the direct result `incomplete_input`.
Known non-cash corporate-action row types are excluded unless their cash effect
is represented as a separate cash transaction; they are not treated as a zero
balancing adjustment.

A second, independent cash result compares the prior scoped closing balance to
the current printed opening balance. Its expected close is the prior reported
close and its summed delta is zero. That continuity check is
`missing_prior_checkpoint` for the first scope and `incomplete_input` whenever
one of the adjacent scopes or balances is unavailable. It is also incomplete
when the two statement periods do not chain: the next period must start after
the prior one ends and within one week of it, which tolerates brokers that cut
periods on the last business day (CIBC Investor's Edge: May 29 -> June 1)
while still flagging an overlap or a missing statement period as unobserved.

### Statement totals

Where `snapshot_sets.reported_total` is present, the engine stores a
`statement_total` result:

```text
reported securities total ~= SUM(position market values in that scope)
reported cash total       ~= cash closing balance in that scope
reported portfolio total  ~= matching complete position scope + cash scope
```

Portfolio-summary totals only use matching statement/currency/scope-key
components. Missing, incomplete, or unpriced components remain
`incomplete_input`; the engine does not guess that a partial section is a full
portfolio.

When a summary scope also prints opening value and period change, a separate
`statement_change` result verifies:

```text
reported_closing_portfolio = reported_opening_portfolio + reported_change
```

The component-total and change equations remain independently visible.

## Result status and tolerance

`reconciliation_results` uses these statuses:

- `reconciled` — absolute residual at most `1e-9`;
- `within_rounding` — non-zero residual within the documented tolerance;
- `unexplained_residual` — a calculable residual outside tolerance;
- `incomplete_input` — a scope, required balance, or required movement is
  unavailable or untrusted;
- `missing_prior_checkpoint` — the first comparison has no prior scope;
- `ambiguous_transfer` — reserved for conservative transfer-pairing outcomes;
  and
- `not_applicable` — a known-empty scope or total has no applicable equation,
  or a reviewed ticker change superseded the predecessor's close (the reason
  names the successor).

Position tolerance is `1e-8`; cash and statement-total tolerance is one cent.
These are rounding tolerances, not a mechanism for absorbing missing rows.
`unexplained_residual` rows retain a reason with the residual and tolerance;
incomplete rows retain the missing-input reason.
Each generated result also stores a stable `check_type` (for example
`position_rollforward`, `cash_activity`, or `cash_continuity`) and a
machine-readable `reason_code`. The UI groups scope-wide blockers by those
fields while keeping instrument equations/components available for audit; it
does not parse the reconciliation key or free-text reason to infer semantics.

## `ingest reconcile` and rebuild behavior

The CLI command performs five separate derived-data passes:

1. link printed corporate-action leg pairs (below) so a re-ingest's fresh
   transaction rows regain their counterpart links and recorded ratios;
2. resolve defensible name-only buys/sells from observed holdings;
3. pair unambiguous transfer counterparts, plus printed cross-currency
   conversion pairs (below);
4. rebuild `position_transaction_links` for complete position scopes; and
5. replace generated `recon:v1:*` result rows and their components with the
   position, cash, and total equations described above.

The generated-key prefix preserves any future reviewed/manual result rows with
another key. Rebuilding is deterministic and idempotent: it deletes only the
previous generated result set before writing the same equations again. Normal
`ledger ingest run` invokes these passes after an active source scan; the
standalone command is useful after manual database maintenance.

Transfer pairing remains separate from checkpoint reconciliation. Candidates
must have opposite direction, different accounts, equal absolute cash amount or
the same canonical instrument/quantity/currency, and dates within seven days.
An additional security transfer may match across different instruments and
currencies only when `instrument_journal_pairs` contains an active catalog or
reviewed pair and the quantities satisfy its conversion ratio. Effective dates
are enforced. Equally near candidates are skipped as ambiguous. Thus a
DLR/DLR.U journal can pair at 1:1, while two listings that merely share an
issuer/company name cannot. Reconciliation never treats different canonical
keys as identical just to make an equation balance.

Printed cross-currency conversion legs pair separately from the
same-currency amount matching. TD prints the same journal reference and rate
on both legs of one CAD<->USD conversion, so two `fx_conversion` rows link
as counterparts only when both print the TD reference grammar, the reference
and rate match exactly, the signs oppose, the accounts and currencies
differ, the amounts satisfy the printed rate within one cent, and the dates
sit inside the transfer date window; ambiguous candidates stay unpaired.
Each leg keeps its native-currency amount — the printed rate never creates a
converted ledger amount — and HSBC-style per-leg references
(`6Y6HF9F`/`6Y6HF9E`) do not pair. Like transfer links, conversion links are
derived state that is cleared and rebuilt on every reconcile run.

## Corporate-action leg pairs in the position rollforward

The position rollforward resolves printed corporate-action leg pairs
(merger, exchange, split, spinoff) instead of leaving them as missing
deltas. Two shapes are supported, both requiring the legs to be linked as
counterparts and to print quantities on the same day:

- same instrument: the printed equal-and-opposite quantities are the
  deltas themselves; and
- different instruments: an active `instrument_journal_pairs` row must link
  them, and the ratio must reconcile the printed quantities
  (|in| = |out| x ratio within tolerance); the out leg loses its printed
  quantity and the in leg gains it scaled by the ratio.

Inconsistent ratios stay unresolved. `ingest pair-corporate-actions` links
such printed leg pairs and records the derived ratio; it is idempotent
and also runs automatically as the first `ingest reconcile` pass, so a
re-ingest cannot lose the links. Two equal-and-opposite legs of one
instrument pair regardless of other funds converting on the same date (a
multi-fund class conversion prints one pair per fund); otherwise the date
must hold exactly two unlinked legs of the same type, whose out leg is the
negative printed quantity and whose derived ratio is recorded. The
unresolved-instrument scope gate counts
only rows with no cash effect: broker wire transfers that move cash with no
security printed are cash events, not unknown security movements.

In the cash activity equation, in-kind movement types (journal, option
assignment/exercise/expiration, account transfers) whose cash cells printed
blank are no-cash facts, not missing extractions: their empty em-dash cells
are the print, so they are excluded from both the component sum and the
missing-effects count. A row of one of those types that does print an amount
stays a cash component, and cash-only types (dividends, buys, sells, taxes)
still report a blank cash figure as incomplete input.

## Quantity movement rules

`quantity.quantity_delta()` converts transaction type plus parsed quantity:

- buys, buy-to-cover, transfer-in, reinvestment, split credit, and option buys
  use `abs(quantity)`;
- sells, shorts, transfer-out, split debit, and option sells use
  `-abs(quantity)`;
- assignment, exercise, and expiration use `-quantity`;
- journals preserve their printed signed quantity; and
- all other types and missing quantity contribute zero in the legacy helper.

New writes store `transactions.position_delta` and preserve the reported
quantity separately. A generic split, name change, spinoff, or merger with no
explicit normalized effect remains absent rather than receiving the legacy
zero. The reconciliation engine treats a missing or underdetermined
position-affecting effect as incomplete.
The CIBC December 2023 merger prints both a signed share quantity and a
directional `SHRS RECEIVED THRU MERGER` / `SHRS SURRENDERED - MERGER` note on
each leg. The parser stores those signed quantities as explicit deltas. Name
matching may resolve a merger surrender against a unique same-account prior
holding after removing that event note from the comparison name; other
mergers remain subject to the usual identity and delta evidence requirements.

The RBC May 2024 `NAME CHG` pairs are same-listing fund-name changes: April
holdings and May/June sales or holdings print CASH and UBIL.U across the old
and new names. Equal, opposite, same-day name-change legs retain their dated
descriptions and reconcile as paired in-kind movements of those listings. No
old/new ticker alias or cross-currency instrument identity is inferred.

RBC holdings often print a short issuer on the main line and the specific ETF
name in `security_description`. That wrapped name is an additional dated
holding observation for conservative same-account trade matching. RBC transfer
account numbers, market-value annotations, and average-price boilerplate are
excluded from the comparison name. The original transaction description and
PDF evidence remain intact. In June 2024, this matches EWW buys and paired
EWS account transfers to their printed holdings without using a shared issuer
name as an instrument alias.

## Canonical holdings service

Investor API totals distinguish complete valuation from known-value subtotal.
An unavailable price, expired Performance checkpoint, incomplete scope, or
reconciliation blocker cannot silently contribute zero to a complete total.
Coverage and reasons accompany the subtotal; native currencies remain separate.
An absent filtered holding row is unavailable unless zero is explicitly valued.
See [API-UI.md](API-UI.md) for the response contract. This changes presentation
and read models only; it never creates a checkpoint or balancing ledger row.

`ledger.holdings.holdings_at()` is the read-only source of truth for Monthly,
Performance, and all Visualisation holdings/symbol selection. It returns one
row per `(account_id, security lineage, currency)` with a stable `holding_key`.
`/monthly/diff` and the React table use that key, so a CAD and USD position with
the same display symbol cannot overwrite one another. Listings can share a
`security_id` for issuer/security lineage and journal validation without being
merged into one native-currency holding.

For a dated ticker change after the selected checkpoint, holdings moves the
entire old-symbol quantity to the new listing and preserves book value. The
row exposes the current `instrument_key`/symbol plus ordered `ticker_symbols`;
its `holding_key` uses the lineage root, so Monthly diff and Performance do not
show a 1:1 rename as a sale and purchase. Performance symbol filters accept any
symbol in that lineage.

For securities, the service chooses the latest **complete** position scope per
`(account, currency, scope_key)` on or before the requested day and adds later
normalized position movements by canonical instrument key. A complete empty
scope clears only that scope. A partial/unknown later scope does not clear the
prior anchor; it is returned as an `incomplete_position_scope_after_checkpoint`
quality warning. Before a complete checkpoint the service uses the latest
`initial_positions` row plus later movements.

A complete checkpoint also establishes a hard floor for omitted instruments.
An older transaction cannot recreate an initial holding that the later complete
checkpoint omitted; a newly observed post-checkpoint instrument starts at zero.
Same-period duplicate/reissued statements use the latest persisted revision in
initial inference, holdings, movement attribution, and reconciliation.

Transactions do not have a snapshot-scope field. If several complete scopes
for one account/currency are candidates, the service does not fan one movement
out across them; it leaves the quantities unchanged and marks the affected
rows incomplete with an ambiguity warning.

When two or more non-zero complete-scope states resolve to the same
`(account_id, security lineage, native currency)` holding, the service sums the
quantities but treats the result as a composite rather than selecting one scope
as authoritative. The row is incomplete, reconstructed, and not reported; its
`scope_key`, singular source/checkpoint IDs and date, reconciliation result,
average cost, book value, unrealized P/L, and broker valuation are null. Its
provenance type is `multiple_checkpoints`, with a deterministically ordered
`checkpoints` list. Each immutable contributor bundle keeps that contributor's
scope key, checkpoint date, statement ID, snapshot-set ID, quantity, position
source reference, and movement references together. Contributor and aggregate
movement references retain the existing exact/unique geometry linkability
rules and are stably de-duplicated without creating missing evidence.

A composite equity or ETF can receive `market_price`, `market_value`, and
`price_date` only from an independently identified market quote for its native-
currency listing, in which case `price_status` is `market`. Contributor broker
prices and values are never reused directly or as stale-checkpoint fallbacks;
without an independent quote the composite is `unpriced`. Option composites
remain unpriced because underlying-equity quotes are not option-contract
prices. Performance's bounded forward fill uses the oldest contributor date
internally for conservative freshness, without turning it into a singular
aggregate checkpoint field.

Cash is reconstructed independently from a complete cash scope plus later exact
non-corporate-action `cash_delta` values by `cash_effective_date` (falling back
to `trade_date` for legacy rows). Statement-period rows are never added to a
closing checkpoint because that reported balance already includes them. Before
the owning period they have no effect; within it they mark daily cash timing
incomplete until its closing checkpoint. They are excluded from inferred
initial cash. The service falls back to `initial_cash` before the first complete
cash checkpoint. Native totals remain primary; Monthly can add
dated DuckDB FX totals for presentation.

Initial-cash inference is suppressed when the earliest checkpoint's owning or
earlier period contains statement-period cash: its closing balance includes the
row, but the evidence cannot support moving that amount before the history
window. A statement-period row owned by a later period does not block a valid
earlier initial. Manually curated initial cash is preserved in either case.

Every holding includes `checkpoint_date`, checkpoint statement/scope IDs,
`is_reported`/`is_reconstructed`, `holding_state`, reconciliation status/reason,
`price_date`, `price_status`, and `quality_warnings`. At an exact statement
checkpoint it preserves broker-reported price/value. Afterward it uses the
latest available market close (falling back to adjusted close only where that
is all the market store contains) on or before the requested date. Option
contracts are not repriced from an underlying equity quote. If no applicable
market price exists, the service may use a clearly marked stale checkpoint
price/value; otherwise the holding is unpriced. A post-checkpoint position
movement leaves cost basis and unrealized P/L unavailable rather than
recomputing them from an old average cost.
The `provenance` payload labels an exact checkpoint row separately from the
post-checkpoint transaction refs that produced a reconstructed quantity. A
single checkpoint ref is never described as the sole source of the later
calculated quantity. Only refs with persisted exact/unique geometry are
linkable.

Performance evaluates the same service on each complete checkpoint date and
optionally today. Forward fill is limited to 90 days after an account's latest
checkpoint; older account state is omitted rather than carried indefinitely.
CAD and USD remain separate native-currency series and are never added together.
Visualisation sector, correlation, and RRG symbol selection call the same
service. Monthly displays checkpoint/provenance, holding state, reconciliation,
and compact scope/price warnings, while Verify exposes the underlying
statement-level scope and reconciliation evidence. These are read-only views;
they do not change the ledger or mask an incomplete input.

Remaining limits:

- parser v2 can declare recognized complete scopes, but existing active/live
  rows predate that work and remain `unknown` until a reviewed re-ingest or
  shadow rebuild gives the live ledger trusted checkpoints; and
- DuckDB price identity is provider-symbol/date. Schema-v9 listing mappings
  supply distinct keys such as `BCE.TO` and `BCE`, preventing CAD/USD listings
  from overwriting each other. Listings without a verified/candidate provider
  mapping remain visibly unpriced rather than receiving a guessed suffix.

## Initial rows

`ingest infer-initials` derives pre-history positions/cash only from the
earliest **complete** snapshot minus prior parsed movements. Tagged inferred
rows are replaceable; user-curated rows are intended to survive. Because
extraction and signs still require source review, inference must be rerun only
after the canonical ledger rebuild and must never be used to mask a
reconciliation residual.
The Transactions API exposes these anchors as read-only `initial_position`
rows. They are not inserted into `transactions` and do not claim source-PDF
evidence that does not exist.
