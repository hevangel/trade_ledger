# Source triage completion

This note closes the bounded read-only review of the TD unrecognized holdings
and the 2026-09-12 checkpoint's CIBC `unclaimed activity-like row` category.
Statement PDFs were not modified. Private extracted rows, contexts, and crops
remain under `temp/queue-repairs/`; this note contains only redacted findings.

## TD unrecognized holdings

All 56 rows now have source pointers. The last five pointers were established
by rendering and visually inspecting the January-May 2017 source pages. They
are repetitions of the same Battery Technologies holding already described in
`TD_TRIAGE.md`: 1,000 segregated shares, no printed symbol, unavailable price
and market value, a constant printed book amount, and zero portfolio percent.

Disposition: the five visual checks are not parser defects. Together with the
other 51 pointers, they support two source-backed but identity-unsupported
families: 39 escrow rows and 17 Battery rows. Both should remain quarantined.
Neither the recurring name nor the portfolio arithmetic supplies the missing
security identity.

## CIBC unclaimed activity-like rows

The saved triage inventory accounts for 204 rows in 46 statements exactly
once. It contains 23 institution-pattern groups. The saved PDF verification
checks one representative source page per group and confirms the representative
tokens in printed order for all 23 groups. Review of the saved grouping and
contexts supports these dispositions:

| Family | Rows | Disposition |
|---|---:|---|
| Printer/footer furniture | 135 | Supported false positives. Add only bounded footer/address/job-code recognition; do not suppress arbitrary numeric lines. |
| Return-of-capital tax/book disclosure continuations | 23 | Supported annotation-consumption defect. Consume the complete guarded disclosure block; do not emit a transaction or populate `net_amount`. |
| Instrument/trade metadata continuations | 24 | Supporting evidence, not standalone activity. Attach or consume only under guarded adjacency; do not create another transaction. |
| Corporate-action, transfer, reinvestment, and income annotations | 22 | Supporting evidence, not standalone activity. Consume only with page, section, and owner-row guards. |

The row equation is `135 + 23 + 24 + 22 = 204`. Statement membership overlaps
families, so statement counts cannot be added across them.

All 23 return-of-capital `VALUE` pointers belong to dated owner rows whose PDF
quantity, price, and amount columns each print a dash. Representative pages
from both affected years were visually checked, and every saved pointer has the
same owner/continuation relationship. These are year-end tax/book disclosures,
not cash activity. The current parser already intends to consume them as
furniture, but the printed share-class line can stop its inner consumer before
the `RTN OF CAPITAL YEAREND` and `VALUE` lines. The supported repair is to
consume that full block under strict bounded adjacency, all-dash-owner, and
recognized annotation guards. It must not populate `net_amount`.

The remaining 181 rows support narrow furniture recognition or evidence
attachment, but they do not independently support new transactions. Clearing
any affected statement still requires a rebuilt candidate plus equation and
queue review.

Bounded fixture proposals are:

- a year-end return-of-capital owner with three blank financial cells, an
  intervening printed share class, the year-end label, and `VALUE` formatting;
  assert no transaction, no cash, and no quarantine for the block;
- a cash return-of-capital row with a printed amount; assert it remains an
  adjustment with that amount;
- each accepted footer/address/job-code family beside a numeric activity-like
  counterexample; assert only the exact furniture shape is consumed;
- representative trade metadata and corporate-action annotations with their
  adjacent dated owner; assert they attach or are consumed without creating a
  second transaction, and an orphan form remains quarantined.

No unknown-source family remains in these two bounded inventories. Identity
remains intentionally unknown for the TD escrow and Battery holdings because
the PDFs do not print sufficient evidence; that is a supported quarantine, not
an unreviewed source pointer.
