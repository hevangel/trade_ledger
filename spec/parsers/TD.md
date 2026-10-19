# TD WebBroker parser

Implementation: `src/ledger/parsers/td.py`, parser name `td`, current version
`2.10.32`.

## Unqualified common-share and cash-only layouts (2.10.32)

COMMON SHARES, optionally followed by (continued), establishes the equity
section even without a country prefix. A cash row explicitly reporting 100%
of the portfolio, immediately followed by a 100% Total Portfolio row with
matching book and market amounts, establishes an empty security checkpoint.
Absent holdings or an unmatched/missing total alone cannot establish this.
Spot-check: January 2023 account 58MRB0 PDF pages 2 (cash only) and 5–6 (USD
common shares and the portfolio total).

## Legacy fractional stock exchanges (2.10.31)

The quantity-first corporate-action grammar accepts fractional units and the
Stock Exchange verb. It preserves the printed signed quantity, fund name,
cash amount, and running-balance evidence. Existing fund-code name resolution
identifies the fund; no exchange ratio or balancing row is inferred.
Spot-check: January–April 2016 source page 43 shows the TDB968C debit and
TDB161C credit, both with zero cash. The printed holding codes and reinvested
units corroborate each fund's quantity equation independently.

## CIBC additional shares (2.10.30)

The May 2022 CAD stock-split row prints CDN IMPERIAL BK with a COMMERCE
continuation and zero cash. [CIBC's April 7 issuer notice](https://cibc.mediaroom.com/2022-04-07-CIBC-Announces-Election-of-Directors-Shareholders-Approve-Two-For-One-Share-Split)
specifies one additional common share per share held, paid May 13. Promote
the printed quantity to a split credit only in that month's CAD statement,
with the complete name, an eligible date, no other matching issuer movement,
and a CM closing holding exactly twice the printed credit. Retain TD's actual
posting date. PDF spot-check: May–August 2022 source page 4; April's holding
and May's holding corroborate the share increase. Cash is unchanged.

## Unpriced Altaba predecessor holdings (2.10.29)

The October and November 2019 USD equity rows print ALTABA INC * without a
ticker, with N/D price/value and signed book cost/gain. Recover this exact
dated layout as the predecessor AABA equity, using the earlier TD holdings
that explicitly print ALTABA INC (AABA). Keep it separate from ESCROW-ALTABA
INC and its reviewed escrow identifier. Preserve N/D as NULL and both signed
amounts as printed. Other dates, currencies, and name variants remain subject
to ordinary parsing/quarantine rules.

Spot-checks: September–December 2019 PDF pages 15 and 24 for the two holdings,
and page 34 for the December escrow holding and exchange. The November 28
zero-cash exchange appears in December's current activity table; the existing
statement-period rule retains its printed date while assigning it to December.

## Battery common-share holdings and removal (2.10.28)

The reviewed legacy CAD equity row prints BATTERYTECHNOLOGIESINC; the modern
row prints BATTERY with an immediate TECHNOLOGIES INC continuation. The
identifier-backed extraction shares the Nortel grammar below, preserving
quantity, book cost, and the modern printed loss while retaining N/D price
and value as NULL. Ambiguous or missing continuations remain quarantined.
For a Defunct Security transaction, the exact INC continuation completes
BATTERY TECHNOLOGIES before identity resolution; signed quantity and zero
cash remain as printed. Resolver v14 supplies the reviewed security identifier
documented in DATA-MODEL, without a ticker or provider mapping.

PDF spot-checks: January–April 2016 page 6 (legacy holding), May–August 2021
page 2 (modern holding), September–December 2021 page 4 (removal).

## Nortel common-share holdings (2.10.27)

The reviewed CAD common-share layouts print `NORTELNETWORKS CORP` after
quantity/Seg in legacy statements, or `NORTEL NETWORKS` with an immediate
`CORP` continuation in modern statements. After June 28, 2013, recover the
printed quantity and book cost, retaining both `N/D` price/value cells as
NULL. Modern printed unrealized loss is retained independently; legacy rows
without a loss column retain NULL. Require the equity section and exact
corporation wording; missing or different continuations remain quarantined.

Resolver v13 supplies the reviewed common-share CUSIP, with no broker ticker,
market symbol or cross-currency journal permission. The security identity is
documented in DATA-MODEL. PDF spot-checks: page 6 of the January–April 2016
source and page 3 of the January–April 2022 source. Quantity completeness
does not imply known valuation.

## Backdated distribution reclassification (2.10.26)

A current cash table can begin with a prior-dated Dividend/Reinvestment Plan
ETF reversal and an equal Capital Gains/Dividend ETF credit for the same
printed fund name. Require the same printed date, opposite amounts, both
continuation labels, a running balance from opening through the debit and
back to opening, and a complete cash section with no unrecognized activity.
Both rows retain their source date, amount and quantity; their cash precision
is `statement_period`, without an invented posting day. Income quantities do
not become share movements. A missing counterpart or conflicting evidence
keeps the rows quarantined.

Source spot-check: page 22 of `Statement_77FF49_2022_01-04.pdf` prints the
December 30 BMO pair in the March 2022 current-period cash table.

## Wrapped unit adjustments (2.10.25)

A bare `Security Position` row can continue as `Adjustment <signed units>
<fund name> 0.00 <running balance>`. Preserve those signed units, the reviewed
fund identity and the printed zero cash. A nonzero amount, unknown layout or
row already carrying an instrument/quantity is not promoted by this rule.
The October 17, 2016 USD source prints this shape on page 23.

## Alcoa reverse split and separation (2.10.24)

The reviewed October 6, 2016 two-leg Reverse Split preserves the printed
outgoing and incoming quantities as `stock_split_debit`/`stock_split_credit`,
with zero cash effects. Require the one-for-three whole-share count, equal
printed book amounts, and the matching closing AA holding. November 4's
Stock Dividend parent row allocates basis; it is an `adjustment` with zero
position delta, separately from the actual Exchange debit. Require both
exchange legs and both closing holdings, plus the one-for-three distribution
ratio. All November signed amounts remain as posted in the running-cash
chain; unequal book allocations are not forced to balance or replaced with
a fabricated cash-in-lieu row.

Source: pages 22–23 and 34 of `Statement_77FF49_2016_05-08.pdf` (its printed
periods are September–December), corroborated by the issuer's
[separation notice](https://www.howmet.com/press-release/2016-09-29/alcoa-inc-board-of-directors-approves-separation-of-company/)
and [2016 annual report](https://www.howmet.com/wp-content/uploads/sites/3/2023/05/2016-Annual-Report.pdf).
Resolver v12 keeps old Alcoa Inc. separate from the new Alcoa Corporation's
2016-11-01 AA listing generation. The printed NYSE ticker is AA; ALCA.VI is
not substituted as a broker ticker.

## Arconic April 2020 separation (2.10.23)

Page 35 of the January–April 2020 source prints April 3 Stock Dividend
allocation legs followed by April 6 Exchange legs. The reviewed one-for-four
distribution requires exact names/dates, opposite printed amounts, matching
parent exchange quantities and both closing holdings. The parent allocation
is an `adjustment` with its printed negative quantity and zero position/cash
deltas; the new-company `spinoff` credits the printed whole shares with zero
cash delta. The separate signed exchange journals carry the old listing out
and Howmet in. All printed amounts and the cash-in-lieu row remain intact.
The staged resolver uses the dated listing identity documented in
[Data model](../DATA-MODEL.md), preserving both printed ARNC generations.

The staged resolver also matches exact CAD `COM DEVINTLLTD` (optional trailing
asterisk) to CDV, printed in the January 2016 holding on page 6 of the
January–April source. This resolves the February 9 predecessor disposition.
The distinct `COM DEVINTLLTD-TEMP` entitlement remains unresolved; it is not
an alias for the old shares or the distributed exactEarth shares.

## Reviewed stock distributions (2.10.22)

November 2020 Pfizer/Viatris and November 2021 IBM/Kyndryl Stock Dividend
pairs allocate book value without removing the parent shares. Exact dated
name/symbol pairs, offsetting printed amounts, both closing holdings and the
issuer distribution ratio are required. The parent row becomes `adjustment`
with its reported negative quantity retained and zero position/cash deltas;
the child becomes `spinoff` with its printed positive quantity as the position
delta and zero cash delta. Printed amounts remain unchanged. Cash-in-lieu
remains a separate cash row. Unknown stock distributions retain their prior
classification.

Sources: TD September–December 2020 page 25 and September–December 2021
pages 25–26; [Pfizer completion notice](https://www.pfizer.com/news/press-release/press-release-detail/pfizer-completes-transaction-combine-its-upjohn-business)
(0.124079 Viatris shares per Pfizer share), and
[IBM distribution FAQ](https://www.ibm.com/investor/services/faqs-about-the-kyndryl-holdings-inc-distribution)
(one Kyndryl share per five IBM shares). Fractional entitlements do not create
fractional holdings or synthetic cash rows.

## Alphabet July 2022 additional shares (2.10.21)

The USD July 2022 `ALPHABET INC CL-C` split row is a share credit when its
printed quantity and the printed GOOG closing holding corroborate the
20-for-one distribution, with no other Alphabet activity in that statement.
The row must fall on or after July 15. Alphabet's
[June 2022 8-K](https://www.sec.gov/Archives/edgar/data/1652044/000119312522167375/d294315d8k.htm)
identifies Class C as GOOG and specifies 19 additional shares per existing
share. The May–August 2022 TD source corroborates the preceding 10-share
holding, July 20 credit of 190, and closing 200 shares. Preserve the printed
credit and zero cash; do not turn other zero-cash split totals into deltas.

## Altaba escrow holdings (2.10.20)

Exact USD ESCROW-ALTABA INC holdings retain quantity, book value and each
printed numeric or N/D cell. N/D remains NULL. The staged resolver assigns
the reviewed escrow CUSIP as a security identifier, leaving the broker ticker
empty and preserving the claim separately from the former AABA listing.
This permits quantity reconciliation without inventing unavailable valuations.

## PMC-Sierra acquisition debit identity (2.10.19)

The January 21, 2016 Disposition on page 11 of
`Statement_77FF49_2016_01-04.pdf` prints the compact name PMC-SIERRAINC.
Microsemi's [January 15 completion release](https://www.sec.gov/Archives/edgar/data/310568/000157104916010795/t1600152_ex99-2.htm)
explicitly identifies the acquired common shares as Nasdaq PMCS. Exact USD
name matching retains that predecessor identity; it excludes warrants and CAD.
The printed Microsemi acquisition, cash-in-lieu and cash amounts remain
unchanged. This rule does not merge PMCS into MSCC or invent an opening position.

## Altaba predecessor identity (2.10.18)

May–August 2019 holdings explicitly print ALTABA INC (AABA) on pages 6,
15, 24 and 33 of `Statement_77FF49_2019_05-08.pdf`. The name-only USD
exchange debit in December retains that predecessor identity. The rule is
anchored to the complete name and excludes ESCROW-ALTABA, warrants,
preferred shares and CAD. The escrow claim is independently identified by its reviewed CUSIP;
this is not an alias between the old listing and the escrow claim.

## Prior-period zero-cash exchanges (2.10.17)

December 2019 prints November 28 exchange legs in its current activity table
(`Statement_77FF49_2019_09-12.pdf`, page 34). A zero-cash Exchange with
an explicit quantity, dated at most seven days before the period, can carry
`statement_period` precision when its printed balance chains from the opening
and earlier carried rows and the cash section closes completely. Preserve the
printed date and quantity. Missing closing balances, inconsistent running
balances, older rows and future dates remain quarantined. This does not supply
missing security identities or declare the holdings snapshot complete.

## DPCM Class A exchange identity (2.10.16)

The May–July holdings in `Statement_77FF49_2022_05-08.pdf` (pages 7,
16 and 25) explicitly pair DPCM CAPITAL INC CL-A with XPOA. The August 9
exchange debit on page 35 resolves to that USD predecessor identity.
The rule requires Class A and excludes warrants, other classes and CAD.
D-Wave remains a separate successor; this name rule establishes no ticker
change or conversion ratio. Printed quantities and cash amounts are preserved.

## Option stock-split quantities (2.10.15)

October 2024 prints zero-cash `Stock Split` option rows with the new strike,
signed incremental quantity and running balance. Preserve those quantities
and the stock-split event type. Reviewed OCC contract relationships in the
shared replay explain the old/new contract movement; unknown splits remain
incomplete rather than receiving an invented ratio. This covers the seven
October 1 SMCI rows across CAD and USD account sections.
The independent 200 + 1,800 = 2,000 common-share chain considers equity rows
only, so same-root option splits cannot block its share-credit classification.

## Legacy acquisition/disposition legs (2.10.14)

January/February 2016 print quantity-first Acquisition and Disposition rows
with unsigned amounts and running balances. Apply the existing corporate-action
cash-chain rule to these rows: preserve signed quantities as journal movements
and establish the cash sign only from the printed balance chain. Keep the
printed security descriptions independently unresolved where necessary; these
rows do not establish ticker aliases or a corporate-action conversion ratio.
Amounts that fail the chain remain quarantined.

## Additional legacy fund codes (2.10.13)

January–April 2016 holdings pair TDCDNB/C EQTY-I with TDB968C, TDJPNINDX-I
SER with TDB658C (both CAD), and TDUSM/MKT U$-I with TDB166C (USD).
Exact-series activity names retain these distinct native-currency identities.
The same source confirms compact RBCOSHCDNEQTY / RBF550C and RBCCDNDIV /NL /
RBF266C spellings. Neither other series nor other currencies inherit a code.

## Compact bank common-share names (2.10.12)

January–April 2016 holdings explicitly pair `BANK OFMONTREAL` with BMO and
`BANK OFNOVA SCOTIA` with BNS. Their exact CAD activity names resolve to those
printed common-share symbols. A preferred-series suffix or a USD currency
does not receive this mapping. The name must end or reach financial columns.

## Legacy zero-cash exchanges and compact fund names (2.10.11)

February 2016 prints equal-and-opposite COM DEV temporary-share exchanges
with explicit `0.00` amounts. Preserve each signed quantity and zero cash
even when preceding unparsed activity prevents a running-balance chain.
Nonzero unsigned cash amounts still require that chain to establish direction;
this does not declare the whole statement reconciled. Compact spellings of
the verified TD Series I fund names retain their exact series codes.

## Printed legacy fund series (2.10.10)

The September–December 2017 and January–April 2022 holdings explicitly pair
TD DIV INCM-I / TDB627C, TD CDN S/C EQ-I / TDB628C, TD CDN EQ SER-I / TDB161C,
RBC CDN DIV-F / RBF607C, RBC CDN DIV /NL / RBF266C, and RBC OSH CDN EQTY /
RBF550C. Exact CAD name rules resolve their activity without merging fund
series. USD names and other series do not receive these mappings.

## Canadian money-market Series I (2.10.9)

March/April 2020 holdings print `TD CDN MNY MKT-I /NL` with `TDB164C`.
Use that exact Series I name for CAD trades and reinvestment rows, including
the fractional-unit suffix. Other series and USD rows do not receive this
mapping. The printed share quantities and native cash amounts remain unchanged.

## December 2023 assigned IEP units (2.10.8)

The USD activity prints an assigned `IEP` put immediately before the
`ICAHN ENTERPRISES LPU` delivered-unit buy. A second assigned put precedes
the next buy, and two later sales close the 2,000 purchased units. Those
same-source option roots support `IEP` for this exact USD name in the buys,
sales, and withholding rows. The name rule does not resolve a CAD listing.

## Super Micro Computer October 2024 split (2.10.7)

The September 2024 USD holding prints `SUPER MICRO COMPUTER INC` and `SMCI`
together. October activity wraps `COMPUTER-NEW` below the exchange, split, and
sale rows. The parser completes that printed name and keeps the same broker
symbol `SMCI`; this is a share split, not evidence of a ticker change. The
October source prints a 200-share exchange into the new description, a
1,800-share zero-cash split credit, then a 2,000-share sale. Only this exact
same-statement chain promotes the split's printed quantity to a position
credit; other zero-cash split notes remain underdetermined. The preceding
September buy now uses the symbol supported by its own month-end holding.

## Legacy conversion and corporate-action cash (2.10.6)

The November 2016 dual-currency statement prints `Conversion` rows with a
transfer reference, `TTO`/`TFR` account direction, rate, native-currency amount,
and running balance. The USD `TTO` leg is a negative USD cash movement and the
CAD `TFR` leg is a positive CAD cash movement. Each remains in its own account
and currency; the printed rate does not create a converted ledger amount.
Incomplete conversion rows remain quarantined.

The same USD cash section prints four `Exchange`/`Stock Dividend` corporate-
action legs with signed share quantities, book-value amounts, and running cash
balances. For this legacy shape, the parser records each quantity and derives
the cash direction only when the amount chains exactly to the printed running
balance. The rows remain journals, so their values and share movements are
auditable without treating the stock dividend as income. The source prints
old `ALCOAINC`, new `ARCONICINC`, and new `ALCOACORP`; it does not print an
old-symbol/new-symbol pair on a single row, so these rows do not establish a
ticker alias. The November CAD `Cheque Issued By` continuation likewise records
its printed withdrawal only when the amount chains to the cash balance.

The June 2025 USD exercised-share buy and following sale print `CARVANA CO
CL-A` without a ticker. The same account's preceding holdings print CVNA, so
this exact USD class name resolves to that instrument.

## Spaced conversion rows pair by printed reference (2.11.0)

The 2026 monthly statements print the journal conversion in a spaced, signed
layout: `Conversion JJ014 TTO 58MRB0F @1.4067 -28.13 46,804.77` on the CAD
account and `Conversion JJ014 TFR 58MRB0E @1.4067 20.00 3,093.47` on the USD
account. The parser accepts this shape alongside the 2016 legacy layout
(glued direction/account, unsigned amount). A printed sign and the printed
direction encode the same fact; when both print, they must agree, and a
contradicting row stays quarantined. Each leg remains a native-currency cash
movement in its own account; the printed rate does not create a converted
ledger amount. `ingest reconcile` pairs the two legs by the shared printed
reference and rate (see `spec/RECONCILIATION.md`), so the September 2026
conversion pairs link as counterparts and the cash checks reconcile.

## Statement-period cash (2.10.5)

A prior-month-end dividend printed as the first dated activity in the next
complete cash section carries its printed event date, amount, and running
balance. Its cash effect belongs to the printing statement period without an
invented posting day. The April 2025 USD cash table also prints two older
`Cancel Interest` rebate rows immediately after its opening balance; their
printed running balances and the statement's close include both amounts, so
they belong to that printing statement's cash period. Their printed dates
remain unchanged and no security identity is attached to these cash memos.
Other cash-carrying out-of-period rows remain quarantined.
The January 2024 USD statement first prints a December 29 ETF dividend and
withholding pair after its opening cash. Both running balances chain exactly
from that opening balance; those effects belong to January's printed cash
section while their dates remain December 29. For a prior business-day row two
to seven days before the period, the parser requires this exact running-balance
chain before assigning statement-period precision.

## Review-queue repairs (2.10.1)

Option holdings accept both inline and wrapped expiry/strike terms, including
adjusted roots. Financial cells remain positional: `N/D` stays null in its
own column and never shifts a later market value into book cost. The Canadian
dollar conversion footnotes and `4C=` labels are furniture like their US forms.
Legacy `Totalequities`/`Totalcash&cashequivalents`, Waterhouse legal footers and
`Statement for ... Page ...` page headers are also excluded from holding rows.

Web Banking account/reference digits never become security quantities or
unresolved instrument identities. A `Security Position` correction records the
printed signed fund-unit delta as a zero-cash journal; it is not an amount-only
adjustment. The April fractional unit correction is supported by its PDF row.
Reinvestment notes may insert the fund share class between `Reinvestment Plan`
and `VALUE =`, with the value on the next line. The zero-cash dividend row's
printed quantity still records the reinvested units; it is not a cash dividend.
Option `Adjustment` rows with an explicit signed quantity and zero cash record
that quantity as a journal. They do not themselves establish a split relationship
between old and adjusted contracts; missing corporate-action evidence stays open.

Legacy Portfolio summary tables place prior value/prior percentage before
current value/current percentage. Cash totals use the current value of the
exact Cash row, excluding Cash & cash equivalents (which also includes funds).
The September 2016 legacy source was visually checked; all 40 cash scopes in
the five affected source PDFs agree with their printed closing cash after this
repair. `tests/fixtures/td/legacy_cash_comparison.txt` is the synthetic regression.

## Recognition and account shape

TD PDFs commonly contain separate `Direct Trading - CDN` and `Direct Trading
- US` subaccounts. They remain distinct accounts/currencies. Annual
`*_summary.pdf` files emit annual records rather than monthly holdings.

The parser splits every recognized legacy `Statement for <month> ...` header
and full `<month> <day>, <year> to ...` period header before account splitting.
It aggregates repeated page fragments for the same period/account/currency, so
bundled months and repeated headers emit one statement identity per logical
scope.

## State and evidence handling

- Holdings and activity sections retain account, currency, period, current
  section, and continuation state. An opening cash balance can carry across a
  repeated page fragment until its closing balance is found.
- Multi-line option holdings tolerate harmless page/header lines between their
  contract head and expiry/strike tail. The parser retains the printed option
  root, expiry, strike, type, and multiplier.
- Equity holdings accept a signed printed quantity. A short row such as
  `-2,000 30.480 ...` retains quantity `-2,000` and market price `30.480`;
  the sign is not swallowed into the name or shifted into the price column.
- Adjusted activity identities printed as `ROOT+$'YY MON@STRIKE` retain the
  printed root and option fields; a following signed contract quantity is
  parsed for expiration/exercise/assignment movements.
- Name-only buy/sell rows retain an unresolved printed identity instead of
  being discarded. TD execution references such as `RL-881589` and trailing
  `AS OF` annotations are removed from the identity term. The staged resolver
  can then match one exact same-statement holding (for example,
  `VELO3D INC-NEW` to printed symbol `VELO`); unmatched names keep a null
  persisted instrument rather than an invented ticker.
- Curated holding-name fallback respects native-currency listings for
  dual-listed securities.
- Explicit name/symbol/ticker-change activity can populate the v3 related-
  instrument contract when the row prints both symbols.
- Buy/sell numeric tails are parsed as quantity, price, amount, and optional
  running balance. Digits embedded in a security name such as `VELO3D` or
  `12M` are never treated as the quantity. Legacy rows that print quantity
  before the fund name use their separate leading-quantity grammar.
- Signed balances accept `-$...`; February options accept both TD's `FE` and
  `FB` month codes. Activity-line option tokens reject month/day combinations
  that do not map to a valid expiry. Activity verbs are case-insensitive. The
  current-period state machine stops at the printed pending-activity boundary.
- In-kind transfers retain their security quantity/instrument with zero cash.
  `Disposition`, Web Banking transfers, paper-statement fees, cheques,
  interest rebates, cash-in-lieu, and capital-gain distributions retain their
  printed cash effects.
- Month-end DRIP reinvestments print once, on the statement after their pay
  date: `<prior-month-end> Dividend <fund> <units> 0.00 <balance>` followed by
  `Reinvestment Plan VALUE = <n>`. The row is the only appearance of that
  dividend, so it is recorded on the printing statement as
  `reinvest_dividend` with the printed date (before the period), the printed
  units, and zero cash; the validator warns instead of failing on its date.
  Other out-of-period cash rows quarantine unless the printed current cash
  section supports a `statement_period` effect; the printed date is never
  replaced with an invented posting day.
- Stock splits map to the canonical `stock_split` type. Buy/sell, option
  buy/sell, known fees/taxes, and known income events receive canonical cash
  directions only when TD prints an unsigned debit/credit amount; a printed
  sign (for example negative debit interest on an income row) is source
  evidence and is preserved as printed.
- Missing/invalid quantities or closing cash values, and unrecognized numeric
  candidate rows, are quarantined rather than converted to zero. A cash scope
  containing an unsupported dated numeric event is `unknown`, not complete.
  Likewise, one unrecognized numeric holding row makes the entire positions
  scope `unknown`; readable holdings remain available, but reconciliation may
  not treat a partial table as a complete checkpoint.
- Recognized holdings/cash sections declare explicit scope completeness; cash
  requires a valid printed closing balance. Parsed rows and quarantines receive
  page/line source spans, with coordinates/words when available.
- Repeated account/currency fragments accumulate physical pages and cash state.
  Incomplete scopes emit structured blockers linked to the precise quarantine
  and evidence rows.
- Disclosure pages and pages explicitly headed for the other currency account
  are excluded from sub-statement page ownership.
- One-line holdings retain one evidence line; wrapped holdings and adjusted
  option contracts retain both printed lines for geometry.
- Account Summary opening/change/ending values plus closing equity and cash
  totals populate snapshot sets. Unprinted securities opening values are not
  inferred.
- Strict printed `TDB####`/`TDB####X` mutual-fund codes remain broker
  identifiers, so a complete holdings table is not discarded as a free-form
  unresolved name.
- The account summary captures `Beginning balance`, `Change in your account`,
  and `Ending balance` verbatim, including TD's minus-before-dollar form
  (`-$24,175.14`); a printed negative change stays negative so the
  statement-change continuity check verifies the printed arithmetic.
- A reverse split printed as a two-leg book swap (`Reverse Split NAME -100
  12,196.99 …` / `NAME CORP 98 -12,196.99 …`) carries the out/in share
  quantities as signed deltas: both legs are recorded as in-kind journals
  with their printed quantities and instruments, so the rollforward consumes
  the split without a ratio. A `0.00` split note can print the resulting
  total, which is not a delta. Its quantity stays uncaptured under
  `stock_split` unless the reviewed Alphabet or SMCI rules above establish
  an additional-share credit.
- `Security Position` rows (fractional-residue settlement journals printed
  with `0.00` cash and an internal vehicle name, e.g. `RBC QUBE CDN`) are
  signed position journals for the printed fund quantity. They preserve the
  zero cash amount and do not manufacture a balancing adjustment.
- Interest-period memos (`Interest INTEREST TO JUL 16 -87.81`) are cash
  events that never name a security: they are stored deliberately without an
  instrument and without the unresolved-identity marker.
- Activity option tokens retain OCC adjusted roots, including digit-led
  roots (`5SOXS`) and the `+$` adjustment marker (`98TRI+$`, `BABA+$`), so
  activity rows join the holdings-table instrument for the same contract.
- Holdings wrap symbols for broker fund codes carry `printed_fund_code`
  identity for the full `RBF|TDB` code family, not just `TDB####`.
- `Stock Exchange` rows are in-kind unit exchanges between broker-pooled
  funds (signed quantities, `0.00` cash); the pooled funds resolve through
  the reviewed name catalog (`RBC QUBE CDN` → `RBF678C`,
  `RBC OSH CD` → `RBF610C`) from the holdings rows that print the codes.
- Mutual-fund activity names resolve through the reviewed name catalog
  (`TD CDN EQ-D` → `TDB3089C`, `TD DIV INCM-D` → `TDB3087C`,
  `TD CDN S/C EQ-D` → `TDB3046C`) whose entries
  pair the printed name and `TDB####` code on the same holdings row; a
  catalog hit on a strict broker code carries `printed_fund_code` identity.
  `CDN IMPERIAL BK` → `CM`). The 2024 TD WebBroker abbreviation of the
  0-3 Month U.S. T-Bill ETF resolves as well — `HORIZONS 0-3M US TB`
  (with TD's `-A` lot suffix or the `-*` converted-symbol marker) and the
  post-rename `GLB X 0-3M US TBILL-A` are the same USD-units identity
  (`UBIL.U`): the May 2024 Horizons→Global X rename printed an
  `Exchange` journal pair but kept the ticker unchanged, so both printed
  names map to one instrument and the ± legs net to zero in the
  rollforward (58MRB0-USD May 2024 rows, spot-checked against the printed
  statement).
- The January 2024 `HALLIBURTON CO` stock activity uses `HAL`, printed beside
  that exact name in the same account's tax-document PDF (page 16); the monthly
  activity itself has no ticker or ending position. The June 2017 `YAHOO INC`
  exchange uses `YHOO`, printed on the same source's preceding holdings row
  (2017 May–August PDF, page 10). This preserves the historical broker symbol.

## Remaining limits

- New TD statement generations and non-standard pending rows require a fixture
  or PDF spot-check before their date and sign rules are trusted.
- A complete parser scope is not proof that a broker portfolio total or
  roll-forward reconciles; the engine records that calculation and source
  review remains necessary for any residual.
- Existing active/live TD rows were produced by earlier parser versions and
  require a reviewed re-ingest/shadow rebuild to gain these fixes.

## Annual performance report (2.9.0)

December monthly statements and the `*_summary.pdf` files attach
"Your performance report" and "Your fees and charges report" pages for the
calendar year (one performance page per account currency). Those pages are
their own category with their own reconciliation: the parser excludes them
from the monthly statement's pages — their "January 1 to December 31"
headers would otherwise create bogus year-long monthly statements — and
extracts them as a separate annual statement (`statement_type = annual`)
whose `annual_performance_reports` rows carry the printed performance table
(beginning balance, deposits, withdrawals, change in value, ending balance,
the since-inception date, and the personal rates of return). Summary-sourced
annual statements gain the same rows; a year with both a summary file and a
December statement therefore has two source-distinct annual records that
print the same numbers. Fee lines stay evidence lines on the annual record.

## Legacy 77FF49-era shapes (2.8.7-2.8.8)

The 2016-2018 quarterly statements print several shapes the modern grammar
does not, all verified against printed pages:

- Leader-dot separator rows between holdings rows are pure decoration.
  Extraction drops period glyphs belonging to visual rows that are almost
  entirely dots (`pdf_text._without_leader_dot_rows`), so decimals in
  content rows survive while the interleaved dots disappear.
- 2016 holdings print `<qty> Seg <NAME> <SYM> <price|N/D> <book>
  <market|N/D> <pct>` (legacy grammar); 2017-2018 holdings print the name
  first with an extra unrealized-gain column (`<NAME> <qty> SEG <price|N/D>
  <book> <market|N/D> <gain> <pct>%`). N/D is a printed no-value marker:
  the position persists with those cells uncaptured. Rows whose ticker
  prints nowhere stay quarantined unless an exact reviewed security identifier
  applies (the Nortel and Battery common-share exceptions above).
- A printed FundServ code (`TDB###`/`RBF###`) types its holding row as a
  mutual fund even when no recognized section header precedes it.
- Footnote lines (`4U=US dollars`, `4Book costs/values are converted ...`,
  `4The US dollar conversion rate ...`), squashed portfolio totals
  (`Totalportfolio ...`), and repeated account headers are furniture.
- Activity dates may print squashed (`Dec31 Dividend`); Web Banking rows
  split across two lines with the direction verb, transfer reference,
  amount, and running balance on the continuation (`Deposit RX... 10,000.00
  70,111.90`), which promotes the amount and fixes the direction; DRIP
  rows split the same way (`Dec31 Dividend` over `Reinvestment Plan 0.553
  <FUND> 0.00 <balance>` and a separate `VALUE= 5.53` line).
- Fund-series exchange legs print quantity, transferred value, and running
  balance (`Exchange TD CDN EQ-D /NL'FRAC 2,379.892 -22,516.16 21,288.30`);
  pairs net to zero cash. `Defunct Security` removes a worthless security
  in kind at the printed 0.00 price.

Fixtures cover modern CDN/US holdings and options, legacy 2016–2017 bundled
months, full-header 2018–2022-style bundles, repeated account fragments,
closing cash, and source evidence; `td/legacy_seg_holdings.txt` covers the
legacy Seg grammars and the exchange/defunct/Web-Banking/DRIP shapes. See
[PARSER-CONTRACT.md](../PARSER-CONTRACT.md) for shared rules.
