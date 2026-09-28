"""Account for every review-queue item across two immutable ledger builds.

The generated reports contain private statement metadata and therefore belong
under ``temp/queue-repairs``.  This script opens both databases read-only and
does not import ledger configuration.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

KEY_FIELDS = (
    "sha256",
    "relpath",
    "institution_code",
    "account_number",
    "period_start",
    "period_end",
    "statement_type",
)


def stable_key(row: dict[str, Any]) -> tuple[str, ...]:
    values = tuple(str(row.get(field) or "") for field in KEY_FIELDS)
    if any(not value for value in values):
        missing = [
            field for field, value in zip(KEY_FIELDS, values, strict=True) if not value
        ]
        raise ValueError(f"stable key has blank fields {missing}: {row!r}")
    return values


def key_dict(key: tuple[str, ...]) -> dict[str, str]:
    return dict(zip(KEY_FIELDS, key, strict=True))


def load_json(path: Path) -> list[dict[str, Any]]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, list) or not all(isinstance(row, dict) for row in value):
        raise ValueError(f"{path} must contain a JSON array of objects")
    return value


def unique_index(rows: list[dict[str, Any]], label: str) -> dict[tuple[str, ...], dict[str, Any]]:
    result: dict[tuple[str, ...], dict[str, Any]] = {}
    for row in rows:
        key = stable_key(row)
        if key in result:
            raise ValueError(f"duplicate {label} stable key: {key!r}")
        result[key] = row
    return result


def db_statement_index(path: Path) -> dict[tuple[str, ...], dict[str, Any]]:
    uri = f"file:{path.resolve().as_posix()}?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    try:
        rows = connection.execute(
            """
            SELECT sf.sha256, sf.relpath, i.code AS institution_code,
                   a.account_number, s.period_start, s.period_end,
                   s.statement_type, s.statement_id,
                   EXISTS (
                       SELECT 1 FROM quarantine_transactions q
                        WHERE q.statement_id = s.statement_id
                   ) OR EXISTS (
                       SELECT 1 FROM transactions t
                        WHERE t.statement_id = s.statement_id
                          AND t.resolution_method = 'unresolved_printed_identity'
                   ) AS has_unresolved,
                   EXISTS (
                       SELECT 1 FROM snapshot_sets ss
                        WHERE ss.statement_id = s.statement_id
                          AND ss.completeness <> 'complete'
                   ) OR EXISTS (
                       SELECT 1 FROM reconciliation_results rr
                        WHERE rr.statement_id = s.statement_id
                          AND rr.status IN (
                              'incomplete_input', 'missing_prior_checkpoint',
                              'ambiguous_transfer'
                          )
                   ) AS has_incomplete,
                   EXISTS (
                       SELECT 1 FROM reconciliation_results rr
                        WHERE rr.statement_id = s.statement_id
                          AND rr.status = 'unexplained_residual'
                   ) AS has_unreconciled
              FROM statements s
              JOIN source_files sf ON sf.source_file_id = s.source_file_id
              JOIN accounts a ON a.account_id = s.account_id
              JOIN institutions i ON i.institution_id = a.institution_id
             WHERE s.statement_id IN (
                 SELECT MAX(canonical.statement_id)
                   FROM statements canonical
                  GROUP BY canonical.account_id, canonical.period_start,
                           canonical.period_end, canonical.statement_type
             )
            """
        ).fetchall()
        # Force a read and an integrity check without modifying either database.
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise ValueError(f"{path} integrity_check returned {integrity!r}")
    finally:
        connection.close()
    output = []
    for source in rows:
        row = dict(source)
        row["quality_flags"] = [
            flag
            for flag, field in (
                ("unresolved", "has_unresolved"),
                ("incomplete", "has_incomplete"),
                ("unreconciled", "has_unreconciled"),
            )
            if row.pop(field)
        ]
        output.append(row)
    return unique_index(output, f"database {path}")


def verify_audit_against_db(
    audit: dict[tuple[str, ...], dict[str, Any]],
    database: dict[tuple[str, ...], dict[str, Any]],
    label: str,
) -> None:
    for key, row in audit.items():
        db_row = database.get(key)
        if db_row is None:
            raise ValueError(f"{label} item absent from its database: {key!r}")
        if not row.get("quality_flags"):
            raise ValueError(f"{label} contains a row without quality flags: {key!r}")
        if list(row["quality_flags"]) != list(db_row["quality_flags"]):
            raise ValueError(
                f"{label} quality flags disagree with database for {key!r}: "
                f"JSON={row['quality_flags']} DB={db_row['quality_flags']}"
            )


def verify_exhaustive_queue(
    audit: dict[tuple[str, ...], dict[str, Any]],
    database: dict[tuple[str, ...], dict[str, Any]],
    label: str,
) -> None:
    flagged = {key for key, row in database.items() if row["quality_flags"]}
    if set(audit) != flagged:
        missing = len(flagged - set(audit))
        extra = len(set(audit) - flagged)
        raise ValueError(
            f"{label} is not the exhaustive database queue: "
            f"missing={missing}, extra={extra}"
        )


def reason_labels(row: dict[str, Any]) -> list[str]:
    labels: set[str] = set()
    for item in row.get("quarantine", []):
        labels.add(f"quarantine: {item.get('reason') or 'unspecified'}")
    for item in row.get("failures", []):
        check = item.get("check_type") or item.get("kind") or "unspecified"
        reason = item.get("reason_code") or item.get("status") or "unspecified"
        labels.add(f"reconciliation: {check} / {reason}")
    for item in row.get("unresolved", []):
        method = item.get("resolution_method") or "unspecified"
        labels.add(f"identity: {method}")
    represented = set()
    if row.get("quarantine") or row.get("unresolved"):
        represented.add("unresolved")
    if row.get("failures"):
        represented.update({"unreconciled", "incomplete"})
    for flag in row.get("quality_flags", []):
        if flag not in represented:
            labels.add(f"quality flag: {flag}")
    return sorted(labels)


def verify_url(statement_id: int, base_url: str) -> str:
    return f"{base_url.rstrip('/')}/verify?{urlencode({'statement': statement_id})}"


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def export_queue_audit(database_path: Path, output_path: Path) -> None:
    """Export the private, exhaustive canonical queue used by this audit."""
    temp_root = Path("temp").resolve()
    if not output_path.resolve().is_relative_to(temp_root):
        raise ValueError(f"private audit output must be below {temp_root}")
    database = db_statement_index(database_path)
    uri = f"file:{database_path.resolve().as_posix()}?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    try:
        rows = []
        for key, db_row in database.items():
            if not db_row["quality_flags"]:
                continue
            statement_id = int(db_row["statement_id"])
            quarantine = [
                dict(row)
                for row in connection.execute(
                    "SELECT * FROM quarantine_transactions WHERE statement_id = ? "
                    "ORDER BY quarantine_id",
                    (statement_id,),
                )
            ]
            failures = [
                dict(row)
                for row in connection.execute(
                    """
                    SELECT r.*, COALESCE(i.option_root, i.symbol) AS symbol
                      FROM reconciliation_results r
                      LEFT JOIN instruments i ON i.instrument_id = r.instrument_id
                     WHERE r.statement_id = ?
                       AND r.status IN (
                           'unexplained_residual', 'incomplete_input',
                           'missing_prior_checkpoint', 'ambiguous_transfer'
                       )
                     ORDER BY r.reconciliation_id
                    """,
                    (statement_id,),
                )
            ]
            unresolved = [
                dict(row)
                for row in connection.execute(
                    """
                    SELECT t.transaction_id, t.trade_date, t.txn_type, t.quantity,
                           t.price, t.net_amount, t.currency, t.description,
                           t.raw_line, t.resolution_method, t.resolution_confidence
                      FROM transactions t
                     WHERE t.statement_id = ?
                       AND t.resolution_method = 'unresolved_printed_identity'
                     ORDER BY t.transaction_id
                    """,
                    (statement_id,),
                )
            ]
            rows.append(
                {
                    **key_dict(key),
                    "statement_id": statement_id,
                    "quality_flags": list(db_row["quality_flags"]),
                    "quarantine": quarantine,
                    "failures": failures,
                    "unresolved": unresolved,
                }
            )
    finally:
        connection.close()
    rows.sort(key=stable_key)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    write_json(output_path, rows)


def run(args: argparse.Namespace) -> dict[str, Any]:
    if args.refresh_candidate_audit:
        export_queue_audit(args.candidate_db, args.candidate_audit)
    baseline_rows = load_json(args.baseline_audit)
    candidate_rows = load_json(args.candidate_audit)
    baseline = unique_index(baseline_rows, "baseline audit")
    candidate = unique_index(candidate_rows, "candidate audit")
    original_db = db_statement_index(args.original_db)
    candidate_db = db_statement_index(args.candidate_db)
    verify_audit_against_db(baseline, original_db, "baseline audit")
    verify_audit_against_db(candidate, candidate_db, "candidate audit")
    verify_exhaustive_queue(baseline, original_db, "baseline audit")
    verify_exhaustive_queue(candidate, candidate_db, "candidate audit")

    dispositions: list[dict[str, Any]] = []
    remaining_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    counts: Counter[str] = Counter()
    for key, original in baseline.items():
        candidate_statement = candidate_db.get(key)
        queued = candidate.get(key)
        if candidate_statement is None:
            disposition = "missing_candidate_statement"
            url = None
            candidate_id = None
            flags: list[str] = []
            reasons = ["candidate database has no canonical statement for stable key"]
        elif queued is not None:
            disposition = "still_queued"
            candidate_id = int(candidate_statement["statement_id"])
            url = verify_url(candidate_id, args.base_url)
            flags = list(queued["quality_flags"])
            reasons = reason_labels(queued)
        else:
            # Absence from the exhaustive candidate queue proves only that the
            # statement has no remaining quality flags. It does not prove that
            # every source row was repaired or semantically verified.
            disposition = "cleared_candidate_flags"
            candidate_id = int(candidate_statement["statement_id"])
            url = verify_url(candidate_id, args.base_url)
            flags = []
            reasons = []
        counts[disposition] += 1
        output = {
            "stable_key": key_dict(key),
            "original_statement_id": int(original["statement_id"]),
            "candidate_statement_id": candidate_id,
            "disposition": disposition,
            "candidate_quality_flags": flags,
            "remaining_reasons": reasons,
            "verify_url": url,
        }
        dispositions.append(output)
        for reason in reasons:
            remaining_groups[reason].append(
                {"stable_key": key_dict(key), "statement_id": candidate_id, "verify_url": url}
            )

    newly_exposed: list[dict[str, Any]] = []
    for key in sorted(candidate.keys() - baseline.keys()):
        row = candidate[key]
        statement_id = int(row["statement_id"])
        newly_exposed.append(
            {
                "stable_key": key_dict(key),
                "candidate_statement_id": statement_id,
                "candidate_quality_flags": list(row["quality_flags"]),
                "remaining_reasons": reason_labels(row),
                "verify_url": verify_url(statement_id, args.base_url),
            }
        )

    dispositions.sort(key=lambda row: tuple(row["stable_key"].values()))
    grouped = [
        {"reason": reason, "statement_count": len(items), "statements": items}
        for reason, items in sorted(remaining_groups.items(), key=lambda pair: (-len(pair[1]), pair[0]))
    ]
    summary = {
        "baseline_queue_items": len(baseline),
        "candidate_queue_items": len(candidate),
        "baseline_items_accounted_once": len(dispositions),
        "dispositions": dict(sorted(counts.items())),
        "newly_exposed_queue_items": len(newly_exposed),
        "unresolved_stable_matches": counts["missing_candidate_statement"],
        "original_database_statements": len(original_db),
        "candidate_database_statements": len(candidate_db),
        "stable_key_fields": list(KEY_FIELDS),
    }
    if len(dispositions) != len(baseline):
        raise AssertionError("baseline accounting is not one disposition per stable key")
    if counts["still_queued"] + len(newly_exposed) != len(candidate):
        raise AssertionError("candidate queue is not fully covered")
    if args.expect_baseline is not None and len(baseline) != args.expect_baseline:
        raise AssertionError(f"expected {args.expect_baseline} baseline items, got {len(baseline)}")
    if args.expect_candidate is not None and len(candidate) != args.expect_candidate:
        raise AssertionError(f"expected {args.expect_candidate} candidate items, got {len(candidate)}")

    temp_root = Path("temp").resolve()
    if not args.output_dir.resolve().is_relative_to(temp_root):
        raise ValueError(f"private output directory must be below {temp_root}")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_json(args.output_dir / "dispositions.json", dispositions)
    write_json(args.output_dir / "newly-exposed.json", newly_exposed)
    write_json(args.output_dir / "remaining-reasons.json", grouped)
    write_json(args.output_dir / "disposition-summary.json", summary)
    return summary


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original-db", type=Path, default=Path("temp/investor-audit/repaired.sqlite"))
    parser.add_argument("--candidate-db", type=Path, default=Path("temp/queue-repairs/verified.sqlite"))
    parser.add_argument("--baseline-audit", type=Path, default=Path("temp/queue-repairs/audit.json"))
    parser.add_argument("--candidate-audit", type=Path, default=Path("temp/queue-repairs/audit-final.json"))
    parser.add_argument(
        "--refresh-candidate-audit",
        action="store_true",
        help="export the exhaustive candidate queue before comparing it",
    )
    parser.add_argument("--output-dir", type=Path, default=Path("temp/queue-repairs/dispositions"))
    parser.add_argument("--base-url", default="http://127.0.0.1:5175")
    parser.add_argument("--expect-baseline", type=int)
    parser.add_argument("--expect-candidate", type=int)
    return parser.parse_args()


if __name__ == "__main__":
    result = run(parse_args())
    print(json.dumps(result, indent=2))
