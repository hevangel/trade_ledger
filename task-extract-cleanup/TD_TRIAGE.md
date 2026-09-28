# TD unrecognized holding triage

The private triage run examined the 56 TD WebBroker quarantine rows with reason
`unrecognized holding row` from `audit-20260912.json`. It wrote detailed source
file, period, evidence-id, page-pointer, and printed-row data only to
`temp/queue-repairs/td-holding-triage.json`.

The rows form two stable source-backed patterns:

- 39 recurring escrow holding rows. The printed security is an escrow label
  with quantity 400, unavailable price, and zero percentage. Amounts vary by
  statement period. The label does not establish a canonical instrument or
  ticker, so these remain quarantined pending explicit corporate-action or
  broker evidence.
- 17 recurring segregated holding rows. The printed security is Battery
  Technologies Inc., quantity 1,000, unavailable price, and book amount
  1,522.50. The repeated row is evidence of a holding, but does not by itself
  establish issuer identity, listing, or market symbol. Preserve it as
  quarantined until a source-backed identity is found.

PDF text matching found direct page pointers for 51 of 56 rows. The remaining
five were visually reviewed from cropped renders of the immutable PDFs on
2026-09-15. They are the January through May 2017 Battery rows on physical
pages 6, 18, 30, and 42 of the January-April bundle and physical page 6 of the
May-August bundle. Each prints the same unsupported shape: 1,000 segregated
shares, no printed symbol, `N/D` price and market value, 1,522.50 book amount,
and 0.00 percent. The page headers establish the corresponding month for each
row.

The visual review raises the pointer coverage to 56/56 and confirms that the
five rows belong to the existing Battery pattern. It supplies no issuer,
listing, or symbol evidence. No parser change is proposed by this triage.
