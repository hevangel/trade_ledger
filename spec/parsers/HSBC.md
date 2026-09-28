# HSBC parser

Implementation: `src/ledger/parsers/hsbc.py`, parser name `hsbc`, current
version `2.5.9`.

## Referenced split fills (2.5.9)

Adjacent fills can share the final row's printed cash amount. Require the same
date, direction, security and currency, blank preceding cash cells, exactly one
terminal cash amount, and a unique following 16-digit order reference. Known
option opening/closing and expiry continuations are allowed; unknown text
breaks the candidate. Preserve quantities, prices and NULL amounts, and retain
the complete order text for persisted membership and cash reconciliation.
Source spot-checks: February 2023 page 6 (OBIL), March page 6 (TSLA), and
November page 4 (NTR/TRP). November's independent FTS sign remains unresolved.

## Holdings-only cash checkpoint (2.5.8)

January 2024 USD prints an as-of Cash holding without an activity table.
Retain one unambiguous, valid holdings Cash row as the closing cash checkpoint.
Do not substitute the pending-settlement balance or invent an opening balance.
The closing scope is complete, while the separate cash activity equation still
reports its missing printed opening. The next statement can use this actual
checkpoint instead of reporting an unobserved month.

## Pending assignment evidence (2.5.7)

September 2023 prints a quantity-only TRP put closure and an explicitly
`ASSIGNED` TC Energy purchase under Pending transactions, settling October 3.
Retain the pending row as supporting evidence for the option. The staged
resolver requires an exact catalog name for the option's underlying listing,
matching contract multiplier, share quantity, strike, currency, settlement
within four days, and a unique pair before declaring a non-cash assignment.
Unknown identities and ambiguous pairs remain unresolved. The pending stock
purchase is not inserted into September transactions or cash; October owns
that settled purchase. The printed option quantity and blank amount remain
unchanged.

## Explicit put assignments (2.5.6)

Quantity-only `Bought PUT-...` rows can close assigned short puts without an
option cash payment. Recognize this only when a unique nearby stock purchase
explicitly prints `ASSIGNED`, its quantity equals the contracts times the
multiplier, its price equals the strike, and an exact same-statement holding
name supplies the printed underlying symbol. Both rows must be in the same
currency and the stock settlement must be within four days after the option
row. Ambiguous pairs, unprinted symbols, and partial fills with a price remain
unchanged. Preserve the printed positive quantity and blank amount; record the
positive position delta and zero cash effect as an assignment. Retain the
stock assignment and holding lines as supporting source evidence.

The staged identity resolver repeats this check after resolving exact catalog
or reviewed listing identities. This covers June 2023 Rogers Class B holdings
that print the name without a ticker. Matching still requires the same
statement's holding, explicit assignment note, quantities, strike, currency,
and unique pair. Any newly combined evidence replaces the old single-row span;
layout enrichment rebuilds its geometry.

## Unreadable option quantity signs (2.5.5)

The November 2023 through February 2024 FTS option holding has a damaged glyph before
`18` in the PDF. Validate the whole printed quantity token; do not discard
an unknown leading glyph and silently record a positive position. Such a
holding is quarantined and makes its scope incomplete until clearer source
evidence establishes the signed quantity.

## Equity partial-fill financial columns (2.5.4)

The February 2023 OBIL activity prints a 500-share fill at 50.080 with blank
cash, followed by a 4,500-share fill with an aggregate amount. Parse equity
trade columns from the row's numeric tail, excluding digits embedded in the
product name (`RBBFDUSTR12MBILLETF`). Preserve the first row's blank amount;
do not mistake the price for cash or invent a cash allocation.

## Currency ETF internal transfers (2.5.3)

The February and September 2023 PDFs print `InternalTfr.` followed by
`HORIZONSUSDOLLCURRETF` and a signed integer in the quantity column, with
blank cash columns. Retain that quantity as a zero-cash journal. Use the
catalog's explicit DLR (CAD) / DLR.U (USD) listing pair; never treat the
80,000 or 1,500 units as a cash amount. Other internal-transfer descriptions
remain subject to their own source evidence.

## Recognition and account shape

HSBC PDFs can contain several account sections. The parser emits one statement
per printed account and infers currency from the account type or the observed
`-E` (CAD) / `-F` (USD) suffix convention. Annual fee summaries emit annual
records with no fabricated monthly holdings.

Adjacent sections for the same account are merged before scope declaration, so
a continued account page does not create a duplicate account-period statement.

## State and evidence handling

- Normalization repairs compact dates such as `Sep5 Bought` without corrupting
  valid closing-balance text such as `Sep30 Closing Balance`.
- The state machine tracks account, currency, holdings/activity section, and
  continuation rows. It preserves compact option contracts and printed/
  parenthesized holding symbols.
- Repeated holdings column headers such as `Description Quantity ... (CAD)` are
  skipped before row parsing, so `CAD`/`USD` header labels cannot become
  position tickers.
- Compact page/account/period headers, printer barcodes, closing-settlement
  labels and fixed legal disclosure markers are furniture, including on a
  continued holdings page. `FB` is accepted as the printed February option code.
- Parentheses and trailing-negative money text flow through the shared money
  parser. A cash scope is complete only with a valid printed closing balance;
  invalid quantities, cash values, or unclaimed numeric rows are quarantined
  rather than made zero.
- Option trade tails retain printed quantity, price, and cash amount. A partial
  fill with blank cash keeps `None`, even when a later fill prints an aggregate
  amount; the parser does not invent an allocation or multiply price by quantity.
- Holding names containing digits are sliced from the final financial columns,
  not split at the first digit. Distinct printed lots for one contract/listing
  are aggregated at persistence; exact duplicate raw rows remain deduplicated.
- `Convert$`/`Convert` FX legs and printed refunds participate in the cash
  equation. Repeated legal/footer text is filtered before it can become a
  holding.
- An `TSF RTN...NSF` row with a parenthesized amount is a returned transfer
  outflow. The March 2023 CAD cash table prints the 270,000 return after a
  matching deposit; its negative amount participates in the cash equation.
  Other unknown `TSF` shapes remain quarantined.
- Parsed transactions, positions, cash, and quarantine rows receive source
  spans. Real PDF coordinates are retained when available; text-only fallback
  evidence is deterministic page/line information.
- Account sections retain their physical pages while they are merged, and
  incomplete scopes emit structured blockers rather than only a generic status.
- Normalized name/symbol/ticker-change activity verbs are recognized; the
  shared contract still requires both printed symbols before linking them.
- Activity descriptions without an independently printed ticker are explicitly
  marked unresolved. Compact strings such as `BCEINC`, `NUTRIENLTD`, or an ETF
  name can be resolved by the shared listing catalog/known-instrument pipeline,
  but can no longer pass through as a ticker by regex shape alone.

## Remaining limits

- Some old holdings lack an explicit symbol. The parser preserves the printed
  identity or quarantines uncertainty; resolution remains a separate reviewed
  ingest step.
- New account-header variants and broker column changes require a fixture or
  PDF spot-check before declaring their sections complete.
- Complete scopes are parser evidence, not proof that a cash or position
  equation balances. They feed the reconciliation engine and still require
  source review when it reports a residual.

Fixtures cover two accounts/currencies, parentheses negatives, compact options,
continued account pages, cash, and source evidence. See
[PARSER-CONTRACT.md](../PARSER-CONTRACT.md) for the shared output rules.
