# CIBC unclaimed activity-like row triage

This note covers the entire 2026-09-12 checkpoint reason category. The private
inventory `temp/queue-repairs/unclaimed-activity-groups.json` accounts for 204
rows in 46 statements exactly once: 31 CIBC Imperial Service statements and 15
CIBC Investor's Edge statements. Normalization produced 23 institution-pattern
groups (21 normalized shape hashes; two footer shapes occur at both CIBC
institutions). `temp/queue-repairs/unclaimed-activity-pdf-verification.json` reads the
immutable PDFs directly and confirms the representative tokens in order on the
cited page for all 23 groups (23/23). The adjacent source context remains only
in `temp/queue-repairs/unclaimed-activity-contexts.json`.

| Classification | Rows | Statements | Finding |
|---|---:|---:|---|
| Printer/footer furniture | 135 | 32 | Six pattern families are page/job codes, starred codes, address, or protection-fund footer text. They are false activity candidates, not transactions. A future filter must match the bounded footer forms or cluster, never arbitrary numeric lines. |
| Return-of-capital tax/book disclosure continuations | 23 | 2 | The dated owner prints blank quantity, price, and amount cells. Its `CLASS F` / `RTN OF CAPITAL YEAREND` / `VALUE` block is descriptive tax/book history, not cash. The demonstrated defect is incomplete annotation consumption only. |
| Instrument/trade metadata continuations | 24 | 8 | Legal ETF/fund-name continuations and printed FX-rate notes belong to the adjacent dated trade. They do not support standalone events. Preserve as attached evidence; do not create another transaction. |
| Corporate-action, transfer, reinvestment, and income annotations | 22 | 7 | Printed record/pay dates, transfer type codes, share-count notes, cash-in-lieu ratios, and reinvestment annotations belong to adjacent parsed rows. They are not independently dated/amounted transactions. Consume only with section, page, and adjacency guards. |

Statement counts overlap classifications; row counts do not. Thus the row
equation is `135 + 23 + 24 + 22 = 204`. This review does not clear any statement
on count alone. The return-of-capital family does not demonstrate a missing
transaction amount. Visual checks of representative pages from both affected
source years show dashes in all three financial columns on the dated owner row.
All 23 saved source pointers have the same owner/continuation relationship. The
parser already intends to treat this shape as furniture, but its inner block
consumer can stop at the printed share-class continuation before reaching the
year-end and `VALUE` lines. A repair should consume the complete guarded
bounded adjacent annotation block without populating `net_amount` or emitting a transaction.
The other 181 rows are either definite furniture or supporting evidence whose
owning event is already printed on an adjacent dated row. Whether consuming or
attaching that evidence clears a statement still requires a rebuilt equation
and queue audit.

## Representative PDF pointers

These IDs and links refer to the immutable `verified-20260912.sqlite` checkpoint.
Pattern IDs are hashes of redacted normalized shapes; no private statement text
is reproduced here.

| Pattern IDs | Rows | Source page | Verify |
|---|---:|---|---|
| `f8c1e73c6faa`, `7bfafcccc374`, `5d35b8d2f767`, `406fca782a0c` | 128 | `Statements/CIBC Imperial Service/2018_02_eStatements.pdf`, p.1 | `http://127.0.0.1:5175/verify?statement=18` |
| `f8c1e73c6faa`, `7bfafcccc374` | 7 | `Statements/CIBC Invest Direct/2023_02_eStatements.pdf`, p.1 | `http://127.0.0.1:5175/verify?statement=91` |
| `92a128a4374b` | 23 | `Statements/CIBC Invest Direct/2025_02_eStatements.pdf`, p.2 | `http://127.0.0.1:5175/verify?statement=117` |
| `2b72d7459def` | 15 | `Statements/CIBC Invest Direct/2022_08_eStatements.pdf`, p.1 | `http://127.0.0.1:5175/verify?statement=83` |
| `1c5f69768517` | 5 | `Statements/CIBC Invest Direct/2024_06_eStatements.pdf`, p.3 | `http://127.0.0.1:5175/verify?statement=108` |
| `e05114422edd` | 4 | `Statements/CIBC Invest Direct/2022_05_eStatements.pdf`, p.2 | `http://127.0.0.1:5175/verify?statement=80` |
| `78dfbd4d1c82`, `d799b04b6584`, `9c280aaf20a9` | 5 | `Statements/CIBC Invest Direct/2024_06_eStatements.pdf`, p.4 | `http://127.0.0.1:5175/verify?statement=108` |
| `0dffa4d1c882`, `37f1af7ac6bd`, `01f3d4d217b9`, `d25941a498ce`, `f12a8ee5e967` | 7 | `Statements/CIBC Invest Direct/2022_06_eStatements.pdf`, p.2 | `http://127.0.0.1:5175/verify?statement=81` |
| `773952aa20a2`, `aa3315dfb46b` | 4 | `Statements/CIBC Invest Direct/2023_07_eStatements.pdf`, p.2 | `http://127.0.0.1:5175/verify?statement=96` |
| `2c58d5c0e282` | 2 | `Statements/CIBC Invest Direct/2023_07_eStatements.pdf`, p.1 | `http://127.0.0.1:5175/verify?statement=96` |
| `ae62aab560da`, `9d64a8173e92` | 4 | `Statements/CIBC Invest Direct/2024_03_eStatements.pdf`, p.3 | `http://127.0.0.1:5175/verify?statement=105` |

The table covers all 23 institution-pattern groups and all 204 rows. Some shapes
also occur in other statements; their complete private source-pointer lists are
in the generated group inventory.
