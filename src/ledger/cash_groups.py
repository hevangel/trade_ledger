"""Validated source-linked shared cash cells; never allocate cash to fills."""
from __future__ import annotations

import re
import sqlite3
from collections import defaultdict

from .statement_selection import canonical_statement_clause


def covered_cash_fills(conn: sqlite3.Connection) -> dict[int, int]:
    """Map blank constituent IDs to their unique printed aggregate row ID."""
    groups = defaultdict(list)
    for row in conn.execute(f"""
        SELECT t.*, g.order_reference, g.source_text
          FROM transaction_cash_groups g JOIN transactions t USING(transaction_id)
         WHERE {canonical_statement_clause('t.statement_id')}
    """):
        groups[(row["statement_id"], row["order_reference"])].append(row)
    covered = {}
    for rows in groups.values():
        if len(rows) < 2:
            continue
        first = rows[0]
        keys = ("account_id", "currency", "trade_date", "settle_date", "txn_type",
                "instrument_id", "cash_effective_date", "cash_effective_precision", "source_text")
        if first["instrument_id"] is None or any(
            any(row[key] != first[key] for key in keys) for row in rows
        ):
            continue
        cash = [row for row in rows if row["net_amount"] is not None]
        if len(cash) != 1 or any(
            row["cash_delta"] is not None for row in rows if row["net_amount"] is None
        ):
            continue
        aggregate = cash[0]
        printed_fills = [line for line in first["source_text"].splitlines()
                         if re.match(r"^[A-Z][a-z]{2}\d{1,2}\s+(?:Bought|Sold)\s", line)]
        if (len(printed_fills) != len(rows)
                or sorted(printed_fills) != sorted(row["raw_line"].strip() for row in rows)
                or aggregate["quantity"] is None):
            continue
        if any(row["quantity"] is None or not row["quantity"] * aggregate["quantity"] > 0
               for row in rows) or not aggregate["source_text"].endswith(first["order_reference"]):
            continue
        for row in rows:
            if row["net_amount"] is None:
                covered[int(row["transaction_id"])] = int(aggregate["transaction_id"])
    return covered
