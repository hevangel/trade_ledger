"""Reviewed OCC option splits with TD's incremental Adjustment evidence.

The printed row identifies the NEW contract and the additional contracts,
not an ordinary journal or a full replacement quantity. Never alter that row.
"""
from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass

from .statement_selection import canonical_statement_clause

# Effective date, ordinary root, count factor, OCC source. These notices
# retain root, expiry, put/call, native currency and premium multiplier 100;
# strikes divide by the factor. Adjusted roots are deliberately excluded.
REVIEWED_SPLITS = (
    ("2024-06-10", "NVDA", 10, "https://infomemo.theocc.com/infomemos?number=54623"),
    ("2024-07-15", "AVGO", 10, "https://infomemo.theocc.com/infomemos?number=54716"),
    ("2024-08-08", "MSTR", 10, "https://infomemo.theocc.com/infomemos?number=54883"),
    ("2024-10-01", "SMCI", 10, "https://infomemo.theocc.com/infomemos?number=55298"),
)


@dataclass(frozen=True)
class OptionSplit:
    predecessor_id: int
    predecessor_key: str
    factor: int
    printed_increase: float
    source_url: str

    def matches_balance(self, quantity: float) -> bool:
        return quantity != 0 and math.isclose(
            self.printed_increase, quantity * (self.factor - 1),
            rel_tol=0, abs_tol=1e-8,
        )


def option_split_events(
    conn: sqlite3.Connection, *, before: str, after: str = "",
    account_id: int | None = None,
) -> dict[int, OptionSplit]:
    """Find source-supported candidate events; callers validate prior balances."""
    events = {}
    for effective, root, factor, url in REVIEWED_SPLITS:
        if not after < effective <= before:
            continue
        rows = conn.execute(
            f"""SELECT t.transaction_id, t.quantity, old.instrument_id,
                      old.instrument_key,
                      COUNT(*) OVER (PARTITION BY t.account_id,new.instrument_id)
                 FROM transactions t
                 JOIN accounts a ON a.account_id=t.account_id
                 JOIN institutions broker ON broker.institution_id=a.institution_id
                 JOIN instruments new ON new.instrument_id=t.instrument_id
                 JOIN instruments old ON old.asset_type='option'
                  AND old.symbol=new.symbol AND old.option_root=new.option_root
                  AND old.currency=new.currency AND old.option_expiry=new.option_expiry
                  AND old.option_type=new.option_type
                  AND old.option_multiplier=new.option_multiplier
                  AND ABS(old.option_strike-new.option_strike*?) < 1e-8
                WHERE t.trade_date=? AND new.symbol=? AND new.option_root=?
                  AND broker.code='TD_WB' AND t.txn_type IN ('journal','stock_split')
                  AND new.asset_type='option' AND new.currency IN ('CAD','USD')
                  AND t.currency=new.currency AND new.option_multiplier=100
                  AND t.net_amount=0 AND t.quantity IS NOT NULL
                  AND (t.raw_line LIKE '% Adjustment %' OR t.raw_line LIKE '% Stock Split %')
                  AND {canonical_statement_clause('t.statement_id')}
                  AND (? IS NULL OR t.account_id=?)""",
            (factor, effective, root, root, account_id, account_id),
        ).fetchall()
        grouped: dict[int, list] = {}
        for row in rows:
            grouped.setdefault(int(row[0]), []).append(row)
        for transaction_id, matches in grouped.items():
            if len(matches) == 1 and matches[0][4] == 1:
                row = matches[0]
                events[transaction_id] = OptionSplit(
                    int(row[2]), str(row[3]), factor, float(row[1]), url,
                )
    return events
