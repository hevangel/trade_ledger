# CIBC parser

Implementation: `src/ledger/parsers/cibc.py`, parser name `cibc`, current
version `2.9.17`.

## Dated Newmont common-share listing (2.9.17)

MX circular [123-25](https://www.m-x.ca/f_circulaires_en/123-25_en.pdf)
confirms the TSX delisting at September 24, 2025 close, with the same common
shares continuing as NEM on NYSE. CIBC August prints `(NGT/TSX)`; September
prints `(NEM/US)` in the CAD section. A reviewed September 25 listing
transition preserves the two dated identities and the CAD amounts. Name-only
Newmont common-share activity uses its transaction date: CAD rows after the
transition use NEM, earlier rows use NGT. Explicit printed symbols and option
roots take precedence. December's separate currency transfer keeps both
printed quantities and native currencies; it is not the listing transition.

## Repeated distribution-notice date fragment (2.9.16)

May/June 2022 TFSA PDFs duplicate `May 6, 2022 to` near the page header.
Ignore that bare fragment only when the same page contains the exact date
within an explicit Return of Capital book-value adjustment notice. Recognize
the notice wording with Return of Capital and Phantom (non-cash) distributions,
including the printed `onn` typo. The note is not activity and does not supply
a new transaction amount; unsupported standalone date fragments remain visible.

## May 2022 damaged Lumen expirations (2.9.15)

Three May 24 activity rows print `PUT LU /20/22` with strikes 10.50, 10,
and 11 and expiration quantities 20, 20, and 12. The preceding April
holdings print the corresponding `PUT LUMN MAY 20 2022` contracts at those
strikes and negative quantities. Those exact account, date, strike, and
quantity matches support recovering the dropped `LUMN MAY` text for these
three rows only; unmatched damaged labels remain quarantined.

## Woodside stock distribution (2.9.14)

The June 2022 USD activity prints `Stock Dist` for 433 Woodside ADR shares,
blank cash cells, and `SPINOFF ON 1200 SHS` with BHP named below. The same
statement's holdings print 433 Woodside ADR shares with `(WDS/US)`. The parser
records the printed 433-share spinoff credit on WDS, with no invented BHP
debit or cash value. The adjacent cash-in-lieu and fee rows retain their
amounts; their ratio, fee, and record/pay-date lines stay attached as notes.

## DBA ETF classification (2.9.13)

The August–November 2022 USD holdings print `INVESCO DB MULTI SECTOR`,
continue through `AGRICULTURE FUND`, and end with `(DBA/US)`. Although the
name contains `FUND`, this printed listing and the reviewed name catalog both
identify the DBA ETF. The parser preserves the ETF type when those two
identities agree, so the complete holding is staged rather than quarantined.

## QQQ option name continuation (2.9.12)

The August–October 2022 Investor's Edge options print `INVESCO QQQ TRUST
SERIES 1` directly under the QQQ contract row, both in holdings and activity.
The `1` belongs to the trust name; the line has no position or cash columns.
It stays attached to the preceding contract rather than quarantining as an
independent row. The separate DLR `ETF UNIT NEW NO PAR DEC 2014` note and
the wrapped DBA fund name/code are also retained by the current parser when
these monthly sources are re-extracted.

## Cash-only TFSA contributions (2.9.11)

The September 2021 TFSA prints two `Contrib REGULAR CONTRIBUTIO` rows with
blank quantity and price cells and C$14,000/C$60,000 cash amounts. Its monthly
contribution summary prints C$74,000. These exact positive, cash-only rows are
deposits with no security identity. `Contrib TRANSFER TO/FROM` rows remain
account transfers with their printed directions and amounts.

## Merger surrender identity (2.9.9)

The December 2023 `NOVA RTY CORP` merger surrender prints `COM SHRS
SURRENDERED - MERGER` below the quantity. The event label stays in the full
transaction description, while identity matching uses the printed name and
`COM` share class. The preceding monthly holdings print `(NOVR/CDNX)` for the
same name and class, so the surrender resolves to that account holding. The
received Metalla shares remain a separate printed merger leg. The statement
prints signed quantities on both legs, paired with `SHRS SURRENDERED - MERGER`
and `SHRS RECEIVED THRU MERGER`; those exact sign/label combinations set their
position deltas. Generic merger rows still have no inferred delta.

## Damaged February 2023 font and page furniture (2.9.8)

The February 2023 Investor's Edge PDF uses distinct text-layer glyphs for
printed negative signs (`–` before a numeric cell), blank cells (`ð`), and
book-value footnotes (`â` directly after a number). The parser normalizes
these only in those numeric contexts. The statement also inserts `!` inside
three portfolio section headings; the exact headings are recognized after
removing those marks, including when deciding whether a line can continue a
security name. Starred printer/HRI code pairs and six-digit job numbers
immediately after a printed account/page footer are page furniture. The source
spot-check recovered 11 option holdings with their printed negative values
and left no quarantined February rows. Missing prior checkpoints still remain
reviewable; no opening positions are inferred from the February snapshot.

## Transfer, dividend and footer continuations (2.9.7)

Broker transfer-lane notes (`TFR TO/FR TYPE`), option-trade exchange rates,
and short-dividend charge/record/pay notes are attached to their dated rows.
The transfer lane is retained as evidence while the security name is resolved
without that lane. The annual auditor message is fixed disclosure prose in the
portfolio area. The July 2023 `GROWT` fund-name truncation is normalized only
for the account/currency holdings-name match; its reinvestment note supplies
share units rather than cash. The June 2023 International Paper delivery and
sale name the same `IP` root in their printed put-option notes. Both remain in
USD. Reingestion also applies the earlier reinvestment and ETF legal-name
continuation repairs to the May–July 2023 sources.

## Damaged Lumen option labels (2.9.6)

The March and April 2022 Investor's Edge activity lines visually lose the
middle of the LUMN root and the three-letter expiry month, printing forms such
as `PUT LU /14/22 10`. The March and April PDFs also print complete matching
LUMN contracts in their holdings tables: April 1/14 and May 20 expiries,
including strikes and quantities. The March 18 sale and March 21 expiration
share the same printed partial contract and issuer; an expiry after March 21
would contradict the explicit expiration. The parser repairs only the nine
reviewed period/date/strike/quantity signatures when the next printed line
identifies Lumen Technologies. It preserves the damaged activity line in
`raw_line`; all other incomplete labels stay quarantined. The `OPEN CONTRACT`
continuation also determines whether a sold option opened or closed the
position, instead of classifying before reading that continuation.

## Guarded disclosure and footer consumption (2.9.2)

Year-end return-of-capital tax/book disclosures may place a share-class line
between the dated all-dash owner and `RTN OF CAPITAL YEAREND` / `VALUE` lines.
The parser consumes the complete bounded adjacent block as annotation furniture. It
does not emit a transaction or treat `VALUE` as cash. An incomplete block or
orphan numeric note remains quarantined, while a return-of-capital row with a
printed amount remains an adjustment with that amount.

Legacy printer job codes are furniture only inside the bounded cluster that
also prints the matching starred HRI protection-fund code. A standalone
six-digit line remains unknown numeric evidence. Fixed address and legal footer
prose are also excluded from activity rows.

## Review-queue repairs (2.9.1)

The printed `Disclosures` heading ends the portfolio table; legal columns below
it never become holdings. Recognized book-cost adjustment prose is likewise
excluded. Negative equity quantity/book columns may touch at `-$`, as in the
already-supported option layout. Wrapped ETF product names may contain duration
numbers, and `VALUE` continuation notes may omit the dollar sign.
An explicit `N/D` option valuation retains the known quantity and book cost
with null price/value, instead of discarding the position or substituting zero.

An option event with one positive number before blank price/amount cells uses
that number as quantity only when the next physical line explicitly prints the
missing strike. Both evidence lines are retained. Without that strike, the
existing missing-quantity warning remains. Older return-of-capital disclosures
whose text layer separates one blank marker from the row require the adjacent
`RTN OF CAPITAL` note before the two remaining blank cells can be treated as
disclosure; their `NL`/`CL F` and `VALUE` continuation lines are consumed together.
The separately headed Future Settlement table is excluded from current-period
activity, just as pending activity is excluded in TD; it remains visible in the
immutable PDF. Its rows are not evidence of incomplete current-period extraction.

## Recognition and account shape

The parser handles the configured CIBC Imperial Service, Investor's Edge, and
TFSA folders/text. It extracts `###-#####` account numbers from text or a
filename and infers account type from statement labels. Tax-document PDFs are
returned as skipped/empty rather than monthly brokerage statements.

One monthly PDF produces one account/period statement. Its CAD and USD
activity/portfolio sections are retained as native-currency child rows with
separate positions and cash snapshot scopes.

## State and evidence handling

- English month ranges establish the period; Canadian/U.S. headings switch the
  current currency and portfolio/activity section.
- A no-date activity line is never assigned blindly to the preceding
  transaction. Numeric/activity-like lines are quarantined, which keeps page
  headers and unrelated fund/corporate-action text out of transfer evidence.
  The per-page furniture CIBC prints on every page — the statement's own
  period line ("July 1-July 31, 2026"), the "(previous statement …)" marker,
  and the page footer that starts with a deposit number before "account #" —
  is recognized structurally and skipped rather than quarantined. Disclosure
  and legal footer prose (fee announcements, GST/HST/QST registration,
  reserved-rights text, the CIBC World Markets address and toll-free line,
  `HRI-*` printer barcodes) is likewise skipped inside portfolio sections;
  those fragments are matched by fixed legal markers, never by amounts.
- Account-transfer direction words followed by an account number (`TO` and
  `FROM`) are not instruments or tickers.
- A named security `Transfer` with a printed share quantity uses that quantity's
  sign for the position direction, even when its separately printed cash amount
  has the opposite sign. The January 2025 ARM option-delivery rows print
  `+2,000` shares with negative cash and `-2,000` with positive cash. The
  subsequent sale's `ASSIGNMENT OF OPTION` continuation is an execution note,
  not part of the ARM security name.
- An en dash immediately before a money value is normalized as a negative
  sign, while an em dash remains a blank-cell marker. In-kind transfer and
  unpriced option-event quantities are read from the printed cell before those
  markers. If an option event prints only a strike, its quantity remains null
  and the row is quarantined for review.
- Equity tickers can be parenthesized; options retain CIBC's printed
  `CALL/PUT .ROOT MON DD YYYY STRIKE` identity. Option buy/sell refinement
  requires `\b(CALL|PUT)\b` tokens and an explicit `OPEN CONTRACT` phrase so
  issuer names containing `OPEN` stay equity. Mutual funds can remain
  printed-name identities pending a reviewed fund-code lookup. The staged
  resolver either proves the identity or removes the pseudo-token before
  persistence.
- Two deviant printed shapes of the "Other" option-holding row also parse
  (2.8.5, reviewed against the 588-93738 Feb-Apr 2026 silver/gold rows).
  First, when both quantity and book value are negative, CIBC may print the
  two columns flush together with no separating space
  (`PUT GLD JUN 18 2026 340 -200-$127,743.05 ...`); the row splits at the
  minus sign, the only valid tokenization. Second, a row whose strike column
  wrapped onto the following continuation line prints the quantity in the
  strike slot (`PUT SLV APR 17 2026 25 $17,463.20 5.400 $13,500.00` over
  `70.50 ISHARES SILVER SHARES`); the account-owner review fixed the
  reading — inline number = quantity (pinned by the printed market value:
  5.400 × 25 × 100 = $13,500.00), wrapped number = strike, echoed
  identically under the Feb 17 `Bought` activity row. The strike-bearing
  wrap is consumed with its row; a strikeless row whose strike prints
  nowhere stays quarantined.
- The same split-description shape exists in Account Activity, where the
  option row's contract description wraps its strike onto the continuation
  line under the row (2.8.6, corpus-wide: `Bought/Sold PUT <ROOT> MON DD
  YYYY <qty> <price> <amount>` over `52.50 BHP GROUP LIMITED ADS`, and
  unpriced `Expired PUT <ROOT> MON DD YYYY -25 — —` the same way). The
  priced variant is gated on the strike line printing below the row; the
  unpriced variant additionally requires a negative quantity, because a
  strike never prints negative — `RE_OPT_EVENT`'s strike-only reading of a
  single positive number is untouched. Both join the strike line into the
  row's description and consume it, so it no longer quarantines as an
  activity-like fragment. Activity rows whose strike prints nowhere keep
  the prior handling (`option identity is incomplete`). Recovered 14
  transactions across 2021-2023 and Feb/Apr 2026; each was spot-checked
  against the printed continuation line.
- Curated name fallback respects native-currency listings for dual-listed
  securities, and a rename's printed name dates the row to one side of the
  rename: Barrick resolves `ABX` in CAD throughout, while a USD row prints
  `GOLD` for `BARRICK GOLD CORP` (pre-May 9, 2025) and `B` for
  `BARRICK (MNG|MINING) CORP` (after) — each the identity that side's
  holdings snapshots use. The static entries may carry a per-currency
  destination for one printed name (`{"USD": "B"}` on the mining-corp
  entry); the entries deliberately do not branch on the statement date.
- The historical Boardwalk Real Estate Investment Trust name resolves to
  `BEI.UN` in CAD: the same CIBC TFSA later prints `BOARDWALK REAL ESTATE
  INVT` and `(BEI.UN/TSX)` on one holdings row (October 2022 PDF, page 2).
- `EFT DEBIT BANK ACCOUNT` is cash entering the brokerage account. Signed
  `Contrib TRANSFER TO/FROM` rows retain their account-transfer direction and
  never turn `TO`/`FROM` into an instrument. The account reference's journal
  suffix (`TRANSFER FROM 588-58964-22`) is masked before number-tail
  extraction so it cannot be read as a negative quantity: such a row is a
  cash transfer, not a position movement. A dated row with two explicit
  blank security cells and a signed cash value is retained as a generic
  adjustment when CIBC prints no activity subtype.
- Explicit name/symbol/ticker-change verbs are retained for the shared v3
  contract; only a printed `FROM <old> TO <new>` pair becomes a dated lineage.
- Wrapped security-name lines and the printed ``(SYM/EXCH)`` ticker
  continuation line under a row are merged into that row's identity, so a
  holding like `VANECK ETF TRUST` + `(NLR/US)` resolves to its printed
  symbol; a printed "… ETF" name types the row as an ETF even when the
  issuer contains "FUND" (e.g. `SPROTT FUNDS TRUST`); digit-free
  corporate-action note lines are absorbed as description evidence.
  Digit-bearing note sub-lines under a row attach to it as well when they
  match the keyword-anchored note vocabulary — `TRANSFER TO`/`FROM <acct>`,
  `REC`/`PAY` dividend dates,
  `CASH DIV ON <n> SHS`, `DIST ON <n> SHS`, `REINVESTED DIV @ <price>`
  (plus bare `@ <price>` continuation lines), `FA`/`ADJ` split ratios, and
  `VALUE $…` value/par text (e.g. `VALUE $0.001 PER SHARE`), the
  option-assignment underlying CUSIP wrap (`HECLA MINING CO A/E 9GDQHF6 2`,
  split as `HECLA MINING CO` + `A/E 9GDQHF6 35`), and the bare contract echo
  CIBC reprints under `ASSIGNMENT OF OPTION` note lines
  (`PUT HL JUN 18 2026 22`); they may fuse with the wrapped name's last word
  (`CORP COM CASH DIV ON 3500 SHS`).
  The lines are row-local evidence, never new rows: activity rows begin
  with a `Mon DD` date prefix and portfolio rows end in a numeric column
  tail. Any other digit-bearing line without a date prefix still
  quarantines as `unclaimed activity-like row`.
- The CAD-converted presentation total `Total closing cash balance in
  Canadian dollars` printed under the currency-conversion footer is
  furniture: FX conversion is presentation-only and the native-currency
  closing balance is recorded from the dated closing-balance row. The
  squeezed wire-confirmation receipt fragments printed under large wire-
  settled fund redemptions — `1000THS=700,WIRE=AAMX0FL` and
  `GA=288662.60; TF=6.95` (wire reference, gross amount, transfer fee) —
  are the same furniture class: they repeat the settled row's proceeds and
  carry no date or row shape, so they are skipped rather than quarantined.
- The pdfplumber `ƒ` glyph (a "book cost estimated from market value"
  footnote marker embedded in portfolio rows) is stripped before column
  parsing, like the older `ð` em-dash artifact.
- Corporate-action verbs from the 2026 Investor's Edge layout: printed
  `Assignment` (noun form of an assigned option event), `Shrs in xc`
  (option-contract exchange after a corporate action — a `journal` movement
  with ±printed contracts and blank price/amount cells), and `Merger` legs
  (quantity, blank price cell, signed cash value). Adjusted option roots may
  carry digits (for example `SOXS1` after a reverse split). The plain stock/
  dividend verb path knows `Shrs in xc` too, so a mutual-fund residual
  flatten (`Shrs in xc 1000THS <FUND> -2 — —` with wrapped fund-name
  continuations) records a `journal` movement of the printed units: its
  identity stays unresolvable (no tradable symbol), so the transaction is
  persisted with `resolution_method = unresolved_printed_identity` instead
  of either dropping the movement or inventing a token. The printed
  `1000THS` qualifier states the quantity's unit — thousandths of a fund
  unit (2.8.7) — so the printed `-2` records as `-0.002`: the dust a full
  redemption leaves behind, exactly the balance the flatten clears
  (`1000THS=639` in the wire footer is the same shorthand).
- The 2025 Investor's Edge layout prints a resulting-name-change pair under
  the abbreviated verb `Rslt nm ch` (2.9.3): one row per identity the same
  day — the old name with a negative quantity under a
  `SURRENDERED - NAME CHANGE` note, the new name with the matching positive
  quantity under `RESULT OF NAME CHANGE` — with blank price/amount cells.
  Each row records as a non-cash `name_change` position delta on its own
  printed identity, so the rollforward consumes the ± legs as ordinary
  deltas (corpus instance: Barrick `GOLD` → `B` and Osisko → `OR`,
  May 2025; spot-checked against the printed page). The identity split is
  still a dated relationship: only a printed `FROM <old> TO <new>` phrase
  creates `instrument_ticker_changes` lineage, so paired CIBC rows stay two
  transactions and never merge by name or residual.
- A dividend whose note line prints a reinvest price with a blank cash cell
  (`REINVESTED DIV @ 15.7635`, or the squeezed legacy `REINVEST. JAN 29 2016
  @ 9.0419` shape) is an in-kind reinvestment: it is recorded as
  `reinvest_dividend` with the printed share count, not as a cash dividend.
  A printed amount keeps the row a cash dividend regardless of its notes.
  The September 2023 PDF extraction splits one printed `REINVESTED DIV` marker
  into `R EINVESTED DIV`; it remains a row-local note, so the 41.498-unit CIBC
  Dividend Income reinvestment participates in the position rollforward.
  `ETF UNIT NEW NO PAR DEC 2014` is a digit-bearing legal-description wrap
  under four currency-transfer/trade rows, not a separate activity row.
- A dividend dated within seven days before the period start but printed in a
  complete current cash section retains its printed date and carries a
  `statement_period` cash effect. The April 2024 USD section first prints the
  March 28 BHP dividend after its April 1 opening balance; that amount is in
  April's closing cash. An incomplete cash section cannot claim this precision.
- `NON-RES TAX WITHHELD` is a fixed label with no security columns (the em
  dashes are the blank symbol cells): the row is a pure cash event and is
  recorded without an unresolved-identity marker. Tax rows that do print a
  security name keep resolving it.
- Bare-name rows respect the printed native-listing symbol (2.8.8): First
  Majestic renamed its TSX ticker `FR` → `AG`, so a bare `FIRST MAJESTIC
  SILVER CORP` row in a CAD account resolves to `AG` — the symbol the
  current holdings rows print as `(AG/TSX)` — instead of a dead legacy
  listing. The 2021-2022 `FR` era lives on its own identity through the
  same-statement holding of those statements.
- Year-end return-of-capital tax disclosure is furniture, not a transaction
  (2.8.9): `Rtn of Cap <FUND> — — —` prints all three data cells blank and
  is followed by `CL F RTN OF CAPITAL YEAREND` / `VALUE <amt>` per-unit
  history lines; every rollforward reconciles without them. A cash
  return-of-capital row (amount printed, cells otherwise blank) still
  records as an adjustment, with its component note lines
  (`ETF RTN OF CAPTL n SHS`, `REC/PAY <date>`) merged into the description;
  dividend component notes (`L/T CAP GNS n SHS`) ride with their dividend
  the same way. Bare digit runs under a dated row are wire/transfer
  confirmation numbers — receipt furniture. Registered-account book-value
  boilerplate whose leading printer-barcode fragment (`RT0001.`) fuses onto
  the sentence is skipped by its prose text.
- A recognized portfolio section is declared `complete`; a cash scope is
  complete only after a valid printed closing balance and no unsupported dated
  numeric activity. Invalid/missing numeric fields and unclaimed numeric rows
  are quarantined, never stored as zero.
- Parsed transactions, positions, cash, and quarantine rows receive
  page/line source spans, with bounding boxes/words when PDF extraction
  supplied them.
- The statement explicitly owns its physical source pages; incomplete scopes
  carry structured blocking issues linked to evidence/quarantine.

## Year-end Account Report (2.9.0)

The December eStatement attaches a four-page "Your Year-end Account Report"
after the monthly statement: a cover page, "The Performance of Your
Investment Account #<acct>", "The Cost of Your Investment Account", and an
information page. The report is its own category with its own
reconciliation, so the parser extracts it as a separate annual statement
(`statement_type = annual`, period January 1–December 31) whose pages are
excluded from the monthly statement, and its printed lines and numbers are
stored on that annual record (`annual_performance_reports`) rather than
mixed into monthly transactions or holdings.

The performance page prints one row per line with either one value
(single-period reports) or two (the report year and since inception); the
stored figure is the report-year column, and the since-inception date comes
from the `... * (CAD)` column header. The "Change in Value" row maps to
`net_investment_return`; the "Per Year" percentages map to the
money-weighted returns (first = 1 year, last = since, third = 3 years when
printed). The cost page's fee lines remain evidence lines on the annual
statement — no monthly transaction or quarantine is created from the
report. December PDFs 2021-2025 all carry the report.

## Remaining limits

- CIBC text can contain `ð`/dash artifacts and unusually wrapped descriptions.
- Disclosure-only pages with no Account Activity or Portfolio Assets section
  are excluded from parsing and statement page ownership.
- A new debit/credit layout still needs a fixture or PDF spot-check before its
  event sign mapping is trusted.
- Section completeness is evidence of a recognized printed section, not yet a
  reconciliation against every printed portfolio total.

Fixtures cover dual currencies, options, funds, EFT/contribution cash rows,
unlabelled signed adjustments, incomplete cash scopes, source evidence, a
TFSA option holding, the 2026 corporate-action layout (`Shrs in xc`,
`Assignment`, `Merger`, wrapped ticker continuations, the `ƒ` glyph), and
the residual shapes (fund residual flatten, wire-confirmation footer,
`NON-RES TAX WITHHELD`, reinvested dividends, option CUSIP/contract-echo
wraps). See [PARSER-CONTRACT.md](../PARSER-CONTRACT.md) for the shared
output rules.
