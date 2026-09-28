"""Verify a review server against an explicit candidate database.

Run only after the server has been deliberately restarted with that database.
This is read-only and uses stdlib HTTP to avoid client-environment drift.
"""
from __future__ import annotations

import argparse
import hashlib
import http.client
import json
from pathlib import Path
import sqlite3
from ledger.api.routes.statements import _list_statement_rows
from ledger.statement_selection import canonical_statement_clause
from urllib.parse import urlsplit

QUEUE_ROOT = (Path(__file__).resolve().parents[1] / "temp" / "queue-repairs").resolve()


def get(base: str, path: str) -> tuple[int, bytes]:
    url = urlsplit(base)
    conn = http.client.HTTPConnection(url.hostname, url.port, timeout=120)
    conn.request("GET", path)
    response = conn.getresponse()
    body = response.read()
    conn.close()
    return response.status, body


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:5175")
    parser.add_argument("--database", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--db-only", action="store_true", help="check database queries without contacting a server")
    args = parser.parse_args()
    db = Path(args.database).resolve()
    output = Path(args.output).resolve()
    assert QUEUE_ROOT in output.parents, "--output must be under temp/queue-repairs"
    checks: dict[str, object] = {"database": str(db), "base_url": args.base_url}
    with sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True) as conn:
        conn.row_factory = sqlite3.Row
        canonical_ids = {row[0] for row in conn.execute("SELECT statement_id FROM statements s WHERE " + canonical_statement_clause("s.statement_id"))}
        statement_count = len(canonical_ids)
        latest = conn.execute("SELECT MAX(period_end) FROM statements s WHERE " + canonical_statement_clause("s.statement_id")).fetchone()[0]
        rows = _list_statement_rows(conn, -1)
        quality_fields = ("statement_id", "account_id", "account_number", "institution_code", "period_end", "quality_flags",
                          "unresolved_identity_count", "quarantine_count", "unreconciled_count",
                          "incomplete_scope_count", "incomplete_reconciliation_count")
        expected_quality = sorted(
            [{key: row[key] for key in quality_fields} for row in rows
             if row["statement_id"] in canonical_ids and row["quality_flags"]],
            key=lambda row: row["statement_id"],
        )
        refs = conn.execute("""SELECT DISTINCT t.statement_id,t.transaction_id,sf.sha256
            FROM transactions t JOIN statements s USING(statement_id)
            JOIN source_files sf USING(source_file_id)
            JOIN source_evidence_geometry g ON g.evidence_id=t.evidence_id
            WHERE g.status IN ('exact','unique_tokens') AND """ + canonical_statement_clause("s.statement_id") +
            " ORDER BY s.period_end DESC,t.transaction_id LIMIT 5").fetchall()
    checks.update(canonical_statement_count=statement_count, latest_period_end=latest,
                  expected_quality_count=len(expected_quality), linkable_sample_count=len(refs))
    if args.db_only:
        checks["status"] = "database_queries_passed_server_not_checked"
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(checks, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(checks, indent=2))
        return 0
    assert refs, "candidate has no linkable transaction evidence to verify"
    status, body = get(args.base_url, "/api/openapi.json")
    checks["api_title"] = json.loads(body).get("info", {}).get("title")
    assert status == 200 and checks["api_title"] == "Trade History API"
    status, _ = get(args.base_url, "/api/health")
    checks["health"] = status
    assert status == 200
    status, body = get(args.base_url, "/api/quality")
    quality = json.loads(body)
    checks["quality_status"] = status
    checks["quality_count"] = quality.get("count")
    checks["canonical_statement_count"] = statement_count
    checks["latest_period_end"] = latest
    quality_rows = quality.get("rows", [])
    assert status == 200 and isinstance(quality_rows, list)
    actual_quality = sorted([{key: row[key] for key in quality_fields} for row in quality_rows], key=lambda row: row["statement_id"])
    assert actual_quality == expected_quality and quality["count"] == len(expected_quality)
    links = []
    for statement_id, transaction_id, digest in refs:
        status, pdf = get(args.base_url, f"/api/statements/{statement_id}/pdf")
        assert status == 200 and hashlib.sha256(pdf).hexdigest() == digest
        status, boxes = get(args.base_url, f"/api/statements/{statement_id}/boxes")
        assert status == 200
        payload = json.loads(boxes)
        assert payload["statement"]["statement_id"] == statement_id
        transaction = next(row for row in payload["transactions"] if row["transaction_id"] == transaction_id)
        assert transaction["source_ref"]["linkable"] and transaction["source_ref"]["geometry_status"] in {"exact", "unique_tokens"}
        status, page = get(args.base_url, f"/verify?statement={statement_id}&ref=transaction:{transaction_id}")
        assert status == 200 and b"Trade History" in page
        links.append({"statement_id": statement_id, "transaction_id": transaction_id, "pdf_hash_matches": True})
    checks["source_links"] = links
    checks["status"] = "passed"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(checks, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(checks, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
