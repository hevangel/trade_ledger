"""Recognize explicitly referenced HSBC orders with a shared printed cash cell."""
from __future__ import annotations

import re
from collections import Counter

from .types import ParsedTxn

TRADE_TYPES = {"buy", "sell", "option_buy_to_open", "option_buy_to_close",
               "option_sell_to_open", "option_sell_to_close"}


def link_fill_groups(transactions: list[ParsedTxn], activity: str) -> None:
    """Annotate only contiguous, compatible fills terminated by one order ID.

    Reported cash cells and quantities remain unchanged. Unknown intervening
    text terminates a candidate instead of inferring an order from amounts.
    """
    lines = [line.strip() for line in activity.splitlines()]
    references = Counter(line for line in lines if re.fullmatch(r"\d{16}", line))
    counts = Counter(t.raw_line.strip() for t in transactions)
    by_raw = {t.raw_line.strip(): t for t in transactions if counts[t.raw_line.strip()] == 1}
    pending: list[ParsedTxn] = []
    evidence: list[str] = []
    for line in lines:
        if not line:
            continue
        row = by_raw.get(line)
        if row is not None:
            if (row.txn_type not in TRADE_TYPES or row.instrument is None
                    or row.quantity is None or row.quantity == 0 or row.price is None):
                pending, evidence = [], []
                continue
            if pending:
                first = pending[0]
                compatible = (
                    row.trade_date == first.trade_date and row.currency == first.currency
                    and row.txn_type == first.txn_type and row.instrument == first.instrument
                    and row.quantity * first.quantity > 0
                    and all(t.net_amount is None for t in pending)
                )
                if not compatible:
                    pending, evidence = [], []
            pending.append(row)
            evidence.append(line)
        elif re.fullmatch(r"\d{16}", line):
            if (references[line] == 1 and len(pending) > 1
                    and pending[-1].net_amount is not None
                    and all(t.net_amount is None for t in pending[:-1])):
                source = "\n".join([*evidence, line])
                for fill in pending:
                    fill.cash_group_reference = line
                    fill.cash_group_evidence = source
            pending, evidence = [], []
        elif pending and (line in {"OPENINGTRANSACTION", "CLOSINGTRANSACTION",
                                   "OPENINGTRANS-UNCOVERED"}
                          or re.fullmatch(r"EXPIRESON[A-Z]{3}\d{1,2},\d{4}", line)):
            evidence.append(line)
        else:
            pending, evidence = [], []
