"""Read-only portfolio oversight and actionable source-review queue."""
from datetime import date

from fastapi import APIRouter

from ...db import sqlite as sqlite_db
from ...statement_selection import canonical_statement_clause
from .monthly import _csv_ints, snapshot
from .statements import _list_statement_rows

router = APIRouter(tags=["overview"])


@router.get("/quality")
def quality(account_id: str | None = None) -> dict:
    accounts = _csv_ints(account_id)
    with sqlite_db.session(sqlite_db.SQLITE_PATH) as conn:
        canonical = {row[0] for row in conn.execute(
            "SELECT s.statement_id FROM statements s WHERE " + canonical_statement_clause("s.statement_id")
        )}
        rows = _list_statement_rows(conn, -1)
    issues = []
    for row in rows:
        if row["statement_id"] not in canonical or (accounts and row["account_id"] not in accounts):
            continue
        if not row["quality_flags"]:
            continue
        issues.append({
            key: row[key] for key in (
                "statement_id", "account_id", "account_number", "institution_code", "period_end", "quality_flags",
                "unresolved_identity_count", "quarantine_count", "unreconciled_count",
                "incomplete_scope_count", "incomplete_reconciliation_count",
            )
        } | {"source_url": f'/verify?statement={row["statement_id"]}'})
    issues.sort(key=lambda row: (
        -int(bool(row["unresolved_identity_count"] or row["quarantine_count"])),
        -int(bool(row["unreconciled_count"])),
        -date.fromisoformat(row["period_end"]).toordinal(), row["statement_id"],
    ))
    return {"rows": issues, "count": len(issues)}


@router.get("/overview")
def overview(account_id: str | None = None, as_of: date | None = None) -> dict:
    result = snapshot(month_end=as_of, account_id=account_id)
    result["quality"] = quality(account_id)
    return result
