# Remaining queue triage

The generated `temp/queue-repairs/dispositions/remaining-reasons.json` covers
all 37 remaining reason groups and supplies the exact candidate Verify URL for
each affected statement. Counts there are statement counts; one statement can
have several raw rows and several reason groups.

The 46-statement unclaimed-activity category now has an exhaustive, direct-PDF
review in [UNCLAIMED-ACTIVITY-TRIAGE.md](UNCLAIMED-ACTIVITY-TRIAGE.md).

Every generated group was assigned one of these dispositions:

| Reason family | Statement count | Disposition |
|---|---:|---|
| Position rollforward: current scope incomplete | 140 | Downstream of quarantined/incomplete positions; retain |
| Unresolved printed identity | 115 | Source identity review; retain |
| Position-total incomplete input | 112 | Downstream of incomplete positions; retain |
| Portfolio-total incomplete input | 102 | Downstream of incomplete positions; retain |
| Holding without printed symbol | 73 | Source identity uncertainty; retain |
| Unrecognized holding row | 56 | Parser-shape review, source evidence required |
| Unclaimed activity-like row | 46 | Mixed notes/furniture; only bounded patterns proposed below |
| Position residual outside tolerance | 44 | Semantic/source review; no balancing row |
| Position movement identity missing | 28 | Identity review; retain |
| Cash residual outside tolerance | 24 | Posting/source review; no balancing row |
| Out-of-period transaction without pending model | 19 | Posting-period review; retain |
| Cash continuity statement gap | 18 | Missing-period review; retain |
| Legacy holding unavailable price/value | 17 | Printed N/D uncertainty; retain |
| Position statement-period gap | 13 | Missing-period review; retain |
| Otherwise unrepresented incomplete flag | 9 | Inspect owning scopes; retain |
| Cash current scope incomplete | 8 | Downstream of quarantined activity; retain |
| Cash continuity current scope incomplete | 8 | Downstream of incomplete cash; retain |
| Position identity unresolved/not persisted | 7 | Identity review; retain |
| Unrecognized option portfolio row | 7 | Bounded continuation candidate below |
| Unrecognized portfolio row | 7 | Parser-shape review, source evidence required |
| Cash movement value missing | 7 | Printed missing value; retain |
| Cash continuity prior scope incomplete | 7 | Downstream of prior statement; retain |
| Position prior scope incomplete | 5 | Downstream of prior statement; retain |
| Unrecognized activity row | 4 | Parser-shape review, source evidence required |
| Cash-total incomplete input | 4 | Downstream of incomplete cash; retain |
| Incomplete option expiry/strike | 3 | Missing printed/extracted identity; retain |
| Position movement value missing | 3 | Printed missing quantity/value; retain |
| Disposition without quantity/amount/balance tail | 2 | Source row incomplete; retain |
| Unknown RTC verb | 2 | Corporate-action evidence required |
| Three distinct unknown Acquisition shapes | 3 groups | Paired legacy evidence required |
| Two distinct unknown Conversion shapes | 2 groups | Explicit instrument-pair evidence required |
| Unknown ADJUST, NAME, and TSF verbs | 3 groups | Source-specific evidence required |

## Source-backed parser candidates

1. **RBC numeric product names (implemented for the next rebuild).** January
   2026 prints iShares' 20-plus-year Treasury ETF name before three financial
   columns. RBC extraction previously cut the description at the meaningful
   `20`, so the existing conservative TLT rule saw only `ISHARES`. Parser 2.8.5
   now locates the complete quantity/price/amount tail. A synthetic regression
   preserves both buy/sell signs, quantities, prices, amounts, and raw evidence.
2. **RBC Rogers Class B (candidate ambiguity, no mapping added).** Source
   activity repeatedly prints `ROGERS COMMUNICATIONS INC` with the `CL B
   NON-VTG` continuation. The candidate database has correct `RCI.B` holding
   observations in some periods, but also old `RCI` observations and duplicate
   instrument records in the same CAD account history. The shared holding-name
   matcher resolves some Rogers trades and leaves four dividends unresolved;
   it correctly refuses an ambiguous timeless choice. Rebuild with the latest
   curated identity state, then reassess the remaining observations before any
   exact Class B rule is considered.
3. **CIBC legacy printer/footer fragments (bounded candidate).** Repeated bare
   job codes, starred printer codes, the Bay Street address, and the CIPF line
   occur in footer clusters across legacy statements and are quarantined as
   activity-like rows. A repair should recognize the complete footer cluster or
   exact footer forms only; a global rule for arbitrary six-digit lines would be
   unsafe. Add a source-shaped fixture and assert transaction/cash counts do not
   change.
4. **CIBC wrapped option-name continuations (bounded candidate).** Several
   2022 statements quarantine `INVESCO QQQ TRUST SERIES 1` immediately beneath
   valid QQQ option rows. Consume it only as evidence attached to an adjacent
   parsed option row, with section and adjacency guards. Do not discard the same
   text globally because it can be an instrument description in activity.

## Keep unresolved pending stronger evidence

- CIBC 2022 option activity contains extracted expiry fragments such as
  `/20/22` and `/14/22`; the missing month cannot be inferred safely from trade
  date or neighboring contracts. Inspect PDF geometry before changing these.
- CIBC standalone `VALUE` rows and corporate-action/dividend note fragments may
  belong to preceding activity, but adjacency and page evidence must establish
  that ownership before they are consumed.
- TD's 17 legacy NORTEL rows explicitly print `N/D` price and market value and
  no symbol. The TD specification correctly keeps these quarantined; neither a
  market value nor identity should be invented.
- TD symbol-less/escrow holdings and unknown legacy Acquisition, Conversion,
  disposition, and transfer verbs need paired source rows or explicit contract
  evidence. Their reconciliation consequences are not sufficient evidence.
- Out-of-period activity, period gaps, incomplete scopes, missing movement
  identity/value, and residuals remain reconciliation or posting-period review.
  A residual alone does not authorize a parser row or balancing transaction.
