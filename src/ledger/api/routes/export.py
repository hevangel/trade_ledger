"""GET /export/yahoo-csv — selected portfolio as a Yahoo Finance lots CSV.

Yahoo's "Import a CSV" portfolio flow accepts one row per holding lot with the
columns ``Symbol, Trade Date, Purchase Price, Quantity``.  Trade Date must be
numeric or empty, so this export leaves it empty (the ledger stores an
aggregated average cost, not dated lots).  Yahoo rejects negative share lots,
so short and other non-positive quantities are skipped and reported.
Rows that cannot be exported without inventing identity — cash, incomplete
holdings, instruments without a Yahoo mapping — are skipped and reported back
via the ``X-Yahoo-Export-Skipped`` header.
"""
from __future__ import annotations

import csv
import io
import json
from datetime import date
from urllib.parse import quote

from fastapi import APIRouter, Response

from ...db import sqlite as sqlite_db
from ...holdings import holdings_at, latest_holdings_date
from ...statement_selection import canonical_statement_clause
from .monthly import _csv_ints

router = APIRouter(prefix="/export", tags=["export"])


def _download(rows: list[dict], columns: list[str], filename: str) -> Response:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(columns)
    for row in rows:
        values = []
        for column in columns:
            value = row.get(column)
            if isinstance(value, (dict, list)):
                value = json.dumps(value, ensure_ascii=False, sort_keys=True)
            # Prevent spreadsheet formula execution in broker-provided text.
            if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
                value = "'" + value
            values.append(value)
        writer.writerow(values)
    return Response(buffer.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/holdings-csv")
def holdings_csv(month_end: date | None = None, account_id: str | None = None) -> Response:
    accounts = _csv_ints(account_id)
    as_of = month_end.isoformat() if month_end else latest_holdings_date(account_ids=accounts)
    rows = holdings_at(as_of, accounts) if as_of else []
    rows = [{**row, "as_of_date": as_of, "reported_book_cost": row.get("book_value")} for row in rows]
    return _download(rows, [
        "as_of_date", "account_id", "institution_code", "account_number", "instrument_key",
        "symbol", "market_symbol", "asset_type", "currency", "quantity", "market_value",
        "reported_book_cost", "checkpoint_date", "price_date", "holding_state", "price_status",
        "reconciliation_status", "quality_warnings", "source_ref", "provenance",
    ], f"holdings_{as_of or 'empty'}.csv")


@router.get("/transactions-csv")
def transactions_csv(account_id: str | None = None, start: date | None = None, end: date | None = None) -> Response:
    accounts = _csv_ints(account_id)
    clauses = [canonical_statement_clause("t.statement_id")]
    params = []
    if accounts:
        clauses.append(f"t.account_id IN ({','.join('?' for _ in accounts)})")
        params.extend(accounts)
    for op, bound in ((">=", start), ("<=", end)):
        if bound:
            clauses.append(f"t.trade_date {op} ?")
            params.append(bound.isoformat())
    with sqlite_db.session(sqlite_db.SQLITE_PATH) as conn:
        rows = [dict(row) for row in conn.execute(
            """SELECT t.*, a.account_number, b.code AS institution_code,
                      owner.period_start AS cash_statement_period_start,
                      owner.period_end AS cash_statement_period_end,
                      i.symbol, i.instrument_key,
                      CASE WHEN t.instrument_id IS NULL AND t.txn_type IN ('buy','sell')
                           THEN 'unresolved_identity' ELSE 'reported' END AS quality_status
                 FROM transactions t JOIN accounts a USING(account_id)
                 JOIN institutions b USING(institution_id)
                 LEFT JOIN statements owner ON owner.statement_id = t.statement_id
                 LEFT JOIN instruments i ON i.instrument_id = t.instrument_id
                WHERE """ + " AND ".join(clauses) + " ORDER BY t.trade_date, t.transaction_id", params)]
    return _download(rows, [
        "transaction_id", "statement_id", "evidence_id", "account_id", "institution_code",
        "account_number", "instrument_key", "symbol", "trade_date", "settle_date", "txn_type",
        "cash_effective_date", "cash_effective_precision",
        "cash_statement_period_start", "cash_statement_period_end",
        "currency", "quantity", "price", "gross_amount", "commission", "other_fees", "net_amount",
        "quality_status", "resolution_method",
    ], "transactions.csv")

# Same status set the holdings service joins on, minus 'failed': a failed
# mapping means Yahoo rejected the identity, so exporting it would send a
# symbol Yahoo has already refused.
_YAHOO_STATUSES = ("candidate", "verified")

_MAX_REPORTED_SKIPS = 20


def _yahoo_symbol_map() -> dict[str, str]:
    with sqlite_db.session(sqlite_db.SQLITE_PATH) as conn:
        rows = conn.execute(
            """
            SELECT i.instrument_key, m.provider_symbol
              FROM instrument_market_symbols m
              JOIN instruments i ON i.instrument_id = m.instrument_id
             WHERE m.provider = 'yahoo'
               AND m.status IN ('candidate', 'verified')
            """
        ).fetchall()
    return {str(row["instrument_key"]): str(row["provider_symbol"]) for row in rows}


def _yahoo_csv(rows: list[dict], symbol_map: dict[str, str]) -> tuple[str, list[str]]:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Symbol", "Trade Date", "Purchase Price", "Quantity"])
    skipped: list[str] = []
    seen_symbols: set[str] = set()

    def skip(symbol: str, reason: str) -> None:
        if symbol not in seen_symbols:
            skipped.append(f"{symbol} ({reason})")
            seen_symbols.add(symbol)
    for row in rows:
        symbol = str(row["symbol"])
        if row["asset_type"] == "cash":
            continue
        yahoo_symbol = symbol_map.get(str(row.get("instrument_key")))
        if yahoo_symbol is None:
            skip(symbol, "no Yahoo mapping")
            continue
        if float(row["quantity"] or 0.0) <= 0.0:
            skip(symbol, "unsupported non-positive quantity")
            continue
        if row["holding_state"] == "incomplete":
            skip(symbol, "incomplete holding")
            continue
        writer.writerow([
            yahoo_symbol,
            "",
            _number(row["avg_cost"]),
            _number(row["quantity"]),
        ])
    return buffer.getvalue(), skipped


def _number(value: float | None) -> str:
    if value is None:
        return ""
    text = f"{float(value):.10f}".rstrip("0").rstrip(".")
    return text if text not in ("", "-0") else "0"


@router.get("/yahoo-csv")
def yahoo_csv(
    month_end: date | None = None,
    account_id: str | None = None,
) -> Response:
    accts = _csv_ints(account_id)
    as_of = (
        month_end.isoformat()
        if month_end is not None
        else latest_holdings_date(account_ids=accts)
    )
    rows = holdings_at(as_of, accts) if as_of else []
    csv_text, skipped = _yahoo_csv(rows, _yahoo_symbol_map())
    reported = ",".join(skipped[:_MAX_REPORTED_SKIPS])
    if len(skipped) > _MAX_REPORTED_SKIPS:
        reported += ",..."
    # HTTP headers are Latin-1; encode non-ASCII broker symbols losslessly.
    headers = {"X-Yahoo-Export-Skipped": f"{len(skipped)}:{quote(reported, safe=' ,():.-_')}"}
    if as_of:
        filename = f"yahoo_portfolio_{as_of.replace('-', '')}.csv"
    else:
        filename = "yahoo_portfolio.csv"
    headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers=headers,
    )
