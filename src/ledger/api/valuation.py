"""Conservative native-currency totals shared by investor read models."""
from collections import defaultdict

from ..db import sqlite as sqlite_db
from ..statement_selection import canonical_statement_clause


def scope_blockers(as_of: str, account_ids: list[int], *, path=None) -> dict[str, int]:
    """Count latest incomplete scopes, including scopes with no readable holdings."""
    params = [as_of]
    account_clause = ""
    if account_ids:
        account_clause = f" AND account_id IN ({','.join('?' for _ in account_ids)})"
        params.extend(account_ids)
    with sqlite_db.session(path if path is not None else sqlite_db.SQLITE_PATH) as conn:
        rows = conn.execute(
            """WITH ranked AS (
                SELECT currency, completeness, ROW_NUMBER() OVER (
                    PARTITION BY account_id, currency, section_type, scope_key
                    ORDER BY as_of_date DESC, statement_id DESC, snapshot_set_id DESC
                ) AS rank FROM snapshot_sets
                WHERE as_of_date <= ? AND section_type IN ('positions','cash') AND """
            + canonical_statement_clause("snapshot_sets.statement_id") + account_clause
            + """ ) SELECT currency, COUNT(*) AS count FROM ranked
                WHERE rank=1 AND completeness IN ('partial','unknown') GROUP BY currency""", params,
        ).fetchall()
    return {row["currency"]: row["count"] for row in rows}


def with_scope_blockers(coverage: dict[str, dict], blockers: dict[str, int]) -> dict[str, dict]:
    for currency, count in blockers.items():
        total = coverage.setdefault(currency, {
            "market_value": None, "known_value": 0.0, "holding_count": 0,
            "valued_count": 0, "missing_count": 0, "reasons": [],
        })
        total["market_value"] = None
        total["incomplete_scope_count"] = count
        total["reasons"] = sorted(set(total["reasons"]) | {"incomplete_scope"})
    return coverage


def valuation_totals(rows: list[dict]) -> dict[str, dict]:
    groups = defaultdict(list)
    for row in rows:
        groups[row["currency"]].append(row)
    result = {}
    for currency, holdings in groups.items():
        reasons = set()
        known = 0.0
        valued = 0
        for row in holdings:
            value = row.get("market_value")
            if value is None:
                reasons.add("missing_valuation")
            else:
                known += float(value)
                valued += 1
            reasons.update(row.get("quality_warnings", []))
            if row.get("holding_state") == "incomplete":
                reasons.add("incomplete_scope")
            if row.get("price_status") in {"stale_checkpoint", "expired_checkpoint"}:
                reasons.add(row["price_status"])
            if row.get("reconciliation_status") in {"unexplained_residual", "incomplete_input", "ambiguous_transfer"}:
                reasons.add("reconciliation_" + row["reconciliation_status"])
        result[currency] = {
            "market_value": None if reasons - {"reconciliation_unavailable"} else known,
            "known_value": known,
            "holding_count": len(holdings),
            "valued_count": valued,
            "missing_count": len(holdings) - valued,
            "reasons": sorted(reasons),
        }
    return result
