# RBC parser

Implementation: `src/ledger/parsers/rbc.py`, parser name `rbc`, current
version `2.8.22`.

## Purchase/sale identity from an exact printed holding (2.8.22)

Unresolved buy/sell names can use the same strict evidence already supported
for reinvestments: the complete activity name must appear directly beside a
unique holding symbol on one Asset Review line in the same currency. Copy
that holding's instrument metadata and mark same_statement_holding provenance.
Different names or multiple matching symbols remain unresolved. Quantities,
cash amounts and source text do not change. August and November 2023 account
8036 statements print BMO MID CORPORATE BOND beside ZCM and use that full name
on their purchases; these are source-backed matches, not residual matching.

## Compact 12-month Treasury ETF name (2.8.21)

December 2022 holdings print OBIL beside RBBFUNDINC and the continuation
USTREASURY12MONTHBILLETF. The exact combined name resolves compact activity
and income descriptions to OBIL. The issuer alone or a different maturity
does not establish that identity.

## Mutual-fund trailer fee rebates (2.8.20)

The May and August 2023 statements for account `669-28036-2-7` print
`EXCHANGE` cash credits followed by `MUTUAL FUND TRAILER FEE REBATE`.
When that exact note accompanies a cash amount and no printed unit quantity,
record a cash adjustment with zero position movement. Preserve the amount,
printed fund code, and source text; do not invent reinvested units.

## Adjusted option contract exchange (2.8.19)

The 2024-10-31 statement prints a dated, zero-cash `EXCHANGE` pair moving
20 `CALL .TRP 09/19/25 65` contracts out and 20 `CALL .TRP1 09/19/25 65`
contracts in. Its closing holding prints the adjusted `TRP1` root, with a
replacement glyph between book cost and market value in extracted text.
Preserve both printed contract roots and their full expiry, strike, type and
quantity as distinct option journals; the glyph is a value-column marker.

## Short positions with a trailing minus (2.8.18)

The September and October 2023 TSLA holdings print `100-` in the quantity
column. Parse that as a negative 100-share holding. It is a separate row
after XBIL, not a wrapped description of XBIL; the September short sale and
November cover then reconcile to the printed checkpoints.
The February-July 2024 SMCI short holdings use the same `100-` form;
their February sale and August cover reconcile across those checkpoints.

## Dividend reinvestment identity from a printed holding (2.8.17)

The 2024-01-31 BMO statement prints `DIV REIN BMO MID CORPORATE BOND`
without a symbol and prints `BMO MID CORPORATE BOND ZCM` in Asset Review.
For a reinvestment, an exact full-name and symbol pair on one holding row in
the same currency supplies the broker symbol. An unmatched or ambiguous name
stays unresolved; the parser does not infer a symbol from a share residual.

## Spaced dividend reinvestment verb (2.8.16)

The 2023-06-30 Enbridge statement prints `DIV REIN` as two words, followed
by 37 shares and a $1,801.86 debit. It precedes a sale of 2,083 shares from
an opening position of 2,046. Recognize the spaced verb as the same
share-and-cash journal event as `DIVREIN`; retain the exact printed text.

## May 2024 printed fund-name changes (2.8.15)

The May statement for account `670-27469-2-3` prints two `NAME CHG` pairs:
10,000 units of Horizons/Global X High Interest Savings ETF in CAD and 400
units of Horizons/Global X 0-3 Month U.S. T-Bill ETF in USD. Each old-name leg
has a negative printed quantity and a `TO ...` note; each new-name leg has a
positive quantity and `RESULT OF NAME CHANGE`. The April holdings print CASH
and UBIL.U with the old names, the May sales print both new names, and the
June CAD holding prints CASH with the new name. The two listings keep their
symbols through this issuer-name change; the old and new printed names remain
in separate dated transaction descriptions. The parser keeps `0-3` inside the
USD product name and attaches each continuation to its own name-change row.

## June 2024 currency-side option transfer (2.8.14)

Account `670-27469-2-3` prints the complete `CALL .BCE 09/20/24 54`
contract and signed 40-unit quantities on both June 20 transfer rows. The
USD leg says `MOVE TO CDN SIDE OF ACCOUNT` and the CAD leg says `MOVE FROM USD
SIDE OF ACCOUNT`; May holds the 40 contracts in USD and June holds them in
CAD. The parser records a zero-cash option transfer in each native currency,
using the printed contract fields and quantity sign. It does not infer a
cross-currency instrument pair from the issuer name.

## June 2024 split typography (2.8.13)

The June statement for account `669-28036-2-7` prints `DISTRIB. CANADIAN
NATURAL RESOURCES 700` followed by `STK SPLIT ON 700 SHS`. Its own asset
review prints 1,400 CNQ shares. The 700-share printed split increment and
700-share base uniquely identify that holding, so the parser records a
zero-cash 700-share journal. The existing compact `STKSPLITON` form remains
supported. A split note without a unique name/base/closing-quantity match
does not become a movement.

## July 2022 split and USD-unit transfer (2.8.12)

The July cash section prints a 900-share `DISTRIB.` with `STKSPLITON 100SHS`.
The same statement's SHOP holding prints 1,000 shares. A unique matching
holding, the printed split base, and the printed 900-unit increment establish
a zero-cash 900-share journal movement. Other distribution rows retain their
existing treatment.

The June holding prints `CIGALAXYETHEREUMETF ETHX.U` with `ETFUNITUSD`; July
prints the same class in equal 10,000-unit CAD-out and USD-in transfers, then
a USD sale. Once the `ETFUNITUSD` continuation is attached, the exact reviewed
name/class rule resolves those July rows to ETHX.U in each native-currency
scope. The printed transfer legs provide the cross-currency relationship;
instrument identities and cash remain currency-specific.

## Squeezed option activity (2.8.11)

The March 2022 statement prints `CALL.NTR` and `CALLSHOP` without the usual
space between option type and root. The activity parser now accepts that same
shape already recognized in holdings, preserving the printed root, expiry,
strike, quantity, and cash amount. The signed `CALL.NTR` sale matches its
closing option holding; the two `CALLSHOP` trades match the USD holdings.

## Notional book-cost adjustments (2.8.10)

The May 2025 statement prints three `ADJUST` rows for Mackenzie US TIPS Index
ETF with `NOTIONAL DISTRIBUTION` and `ADJUSTMENT TO BOOK COST` continuations.
They carry the printed signed book-cost amounts and no cash or share effect.
The December 31 row uses the printed 2024 note as its prior-year date; the two
May 13 corrections retain their current-year dates even when their notes refer
to 2024. A missing notional or book-cost note keeps the row quarantined.

## Wrapped dividend identity (2.8.9)

A dividend's first line can print a broad issuer name and financial columns,
with the specific ETF or share class on the next line. After the continuation
is attached, an exact reviewed name rule may resolve the full description.
The December 2024, June 2025, and December 2025 Mexico, Malaysia, and
Singapore ETF dividends match their statements' holdings symbols EWW, EWM,
and EWS. The July and October 2025 and January 2026 Rogers class B dividends
match RCI.B in the same account's holdings. The printed amount and withholding
remain unchanged.

## Backdated DRIP price correction (2.8.8)

Some statements print paired `CORRECTDRIPPRICE` and `INCORRECTDRIPPRICE`
reinvestment corrections in the current complete cash section, dated at the
previous month end. The parser preserves each printed signed share quantity and
cash amount. Its cash effect belongs to the printing statement period when the
printed date precedes that period; no exact posting date is inferred. The
ordinary out-of-period quarantine rule continues to apply to other rows.

## Statement-period cash (2.8.6)

A reviewed non-resident-tax reversal can print an older `AS OF` date inside a
later complete cash section. The parser preserves that printed trade date and
marks its cash effect as owned by the printing statement period; it does not
invent an exact posting day. The narrow rule requires the printed `REV QI TAX`
note and a parsed cash amount inside a complete cash section.

## Review-queue repair (2.8.5)

Security names containing a meaningful number retain that number until the
three financial columns begin. For example, `ISHARES 20 PLUS YEAR TREASURY`
now reaches the existing conservative TLT name rule intact; the following
quantity, price, and amount keep their printed values and signs.

## Recognition and account shape

The parser handles monthly Direct Investing statements and annual investment
performance reports. Monthly text is split at `CDN $` / `U.S. $` blocks; annual
reports emit annual performance summaries and do not create monthly movements
or positions.

For a monthly PDF, all CAD and USD blocks for the same physical account and
period are aggregated into **one** `ParsedStatement`. They are represented as
separate native-currency positions/cash snapshot scopes, so a source cannot
overwrite the first currency while writing the second.

## State and evidence handling

- Asset Review and Account Activity are separate state-machine sections.
  Continued page markers are ignored and continuation text remains attached to
  the open activity row rather than becoming a new verb. Historical compact
  extraction such as `AUG.10`, `OpeningBalance(...)`, and
  `ClosingBalance(...)` is accepted. Activity dates print either month form —
  abbreviated (`AUG. 10`) or full (`JULY 31`) — and both parse; a dated row
  whose date falls outside the statement period is quarantined, never
  recorded. Activity ends at the printed closing
  balance so dated rows under Open Orders are not recorded as executions.
  The per-page furniture ("Cdn./U.S. Dollar Statement <year>",
  "Your Account Number: … n of m", and the repeated
  "Order Execution Only <MMM. DD>" page header) is skipped in both sections
  rather than quarantined.
- Corporate-action legs print in-kind quantities with no cash: `MGR`/
  `MERGER` rows become merger legs and `EXCHANGE` rows become in-kind
  journals. When the wrapped description carries the printed broker fund
  code — `(648)`, the same number Asset Review prints as `RBF648` — the leg
  resolves to that fund symbol (`printed_fund_code`); the dividend path
  falls back to the same code when the fund is no longer held. A currency
  block with an Asset Review but no printed Account Activity (a month with
  no trades in that currency) still declares its positions scope.
- Printed call/put, root, expiry, strike, multiplier, and quantity form the
  option identity. 2021-2022 statements lose spaces in text extraction: the
  verb prints squeezed to its root (`CALLSHOP`, `CALL.NTR`) and the FX-rate
  and section-total furniture prints without any spaces
  (`(Exchangerate1USD=...)`, `TotalValueofOther`); the optional verb space
  and squeezed-furniture match keep both parseable. Unknown numeric
  holding/activity rows are quarantined.
  The Asset Review "Other" section is not options-only: rows that do not
  match the option grammar fall through to the standard holding-row grammar
  (for example BHP depositary shares printed next to a PUT contract), and
  only rows matching neither grammar quarantine.
  Footnote markers printed inside a holding row — `#` marks a book cost
  obtained from a source other than RBC — are furniture: the marker is
  dropped before matching, the amounts still parse, and the quarantined or
  stored `raw_line` keeps the printed row verbatim.
- A holding row may wrap: RBC prints the share-class / security-type text
  under the holding line and restates the quantity — `COM NEW 1,500` or a
  bare `2,000` under a Common Shares row, `AMERICAN DEPOSITARY SHARES ON
  1,700` plus `ECH RPSNTNG TWO ORD SHS` for a two-line depositary wrap, or
  the option underlying's issuer name under an option row. The wrapped text
  attaches to the previous holding row as its printed security description
  (stored as `position_snapshots.security_description`); the restated
  quantity is duplicate evidence retained in `raw_line`, never a second
  position. Page-break furniture between wrapped lines — the
  `-CONTINUEDONNEXTPAGE-` marker and the footnotes block — is skipped so it
  cannot attach to the open holding. A restated number that disagrees with
  the holding row quarantines as `continuation quantity does not match the
  holding row` unless the printed `QUANTITY/SEGREGATED` header establishes that
  it is a segregated subset between zero and the absolute held quantity. The
  subset is retained as evidence and never changes total holdings. A final
  `SERIES 1`/`SER 1` belongs to the security name, not the quantity column.

- A currency cover's explicit opening/closing Cash Balance table supplies the
  checkpoint when Asset Review has no Account Activity section. An unchanged
  balance makes that no-activity cash scope complete; differing balances remain
  partial. This prevents a correctly printed no-activity month from becoming a
  false gap in the next month's cash continuity check.
- Explicit `UNPRICED` options retain their printed contract, quantity and book
  cost; the unavailable market price/value stay null, including a blank value
  cell. They are not misclassified as malformed continuation quantities.
- Debit/credit direction uses page-word geometry from RBC's printed columns.
  When one row contains both withholding debit and gross-income credit, its
  cash effect is the net credit minus debit. Printed signs remain fallback
  evidence, including a trailing-negative option quantity such as `20-`.
  Invalid quantity or closing-cash text is quarantined; no numeric parse
  failure becomes zero.
- An in-kind transfer whose number is in the quantity column has zero cash
  effect plus a signed security quantity/instrument. A nominal-cost buy with
  only quantity plus one other number uses geometry to distinguish a rate with
  zero cash from a cash-column amount.
- Compact `TFR OUT`/`TRFIN<reference>` account-transfer variants retain their
  printed direction and cash column. If the Activity cell is blank but a dated
  row has an unambiguous debit/credit value, the parser stores a generic cash
  adjustment without inventing an income or instrument subtype. A
  `TRFIN<reference>` security row names no ticker, so its identity comes from
  the statement's own Asset Review first: when exactly one same-currency
  holding's name extends the row's printed name at a word boundary, the
  transferred shares take that holding's identity (`same_statement_transfer`)
  — the matching printed `BOOK VALUE` is the statement pairing the row with
  its holding. The name-to-ticker fallback stays available when no (or more
  than one) holding matches, so this never joins by name across statements or
  by reconciliation residual.
- The abbreviated `RTC` verb records a prior-year return of capital
  (2.8.7): `DEC. 31 RTC <fund wrap>` folds its continuation lines
  (`<YYYY> RETURN OF CAPITAL`, `ADJUSTMENT TO BOOK COST`, the amount) into
  one row dated from the printed `<YYYY>` note, which may fall outside the
  statement period — the documented pending-row representation for a
  book-cost-only row (cash delta forced to zero, no quantity, so neither the
  cash nor position rollforwards see it; the printing statement is its only
  appearance). Corpus instance: the 2024 return-of-capital book-cost
  adjustments for BMO bond ETFs printed on the 2025-05-30 statement
  ($479.22 / $715.10), spot-checked against the printed page.
- Name-only fallback identities are explicitly unresolved. They may match one
  exact same-statement holding during staged resolution but cannot persist as
  invented ticker symbols.
- When the historical curated name fallback is applicable, it receives the
  row's native currency so it cannot collapse CAD/USD dual listings.
- A recognized Asset Review currency block declares a complete positions scope;
  a cash scope is complete only with a valid printed closing balance.
- Parsed transactions, positions, cash, and quarantines receive source spans,
  including coordinate/word evidence when extraction exposes it.
- Currency blocks retain their physical page membership, and every incomplete
  scope carries a structured evidence-linked blocker.
- Explicit name/symbol/ticker-change activity is retained, but a relationship
  is emitted only when both old and new symbols are printed.
- A dividend followed by a printed fund-series code and `REINVEST @` becomes
  `reinvest_dividend`: printed units and price are retained against the matching
  mutual-fund holding, with zero cash effect.
- A legacy dividend reinvestment prints as its own dated `DIVREIN` or
  `DIV REIN` row with the unit count and the cash debit it moved (`SEPT16 DIVREIN
  FIRSTMAJESTICSILVERCORP 1 16.12` over `REINV@U$12.8182`). Both printed
  facts are load-bearing, so the row records as a journal leg on the
  security its squeezed name prints (2.8.3): the staged resolver ties the
  synthetic name to the same-statement holding, exactly as for the adjacent
  `DIVIDEND` rows. Rows dated outside the statement period keep the
  pending-row quarantine. The spaced verb is visible on the 2023-06-30
  Enbridge statement, which prints 37 reinvested shares before selling 2,083.
- Strict printed `RBF###`/`RBF####` codes remain broker identifiers, not
  inferred market-provider tickers.

## Remaining limits

- RBC has historical column variants. The parser derives each page's cash
  boundaries from its own `RATE`/`DEBIT`/`CREDIT` header. A new layout needs a
  fixture or source spot-check before its sign mapping is trusted.
- `TRANSFER TO/FROM` and ambiguous journals remain event-specific and must not
  be paired or balanced by parser invention.
- Complete parser scopes feed the residual engine. An approved re-ingest/shadow
  rebuild is still required before they improve the dated live ledger.

Fixtures cover one dual-currency monthly account, compact historical activity,
multi-page activity, option transactions, cash, and annual-performance parsing. See
[PARSER-CONTRACT.md](../PARSER-CONTRACT.md) for the shared output rules.
