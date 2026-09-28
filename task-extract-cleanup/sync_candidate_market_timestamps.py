"""Refresh verified market-symbol timestamps in a shadow candidate, fail closed."""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUEUE = (ROOT / "temp/queue-repairs").resolve()
LOCAL_FIELDS = {"market_symbol_id", "instrument_id"}
TIMESTAMP_FIELDS = {"last_checked_at", "verified_at"}


def digest(rows: list[dict[str, object]]) -> str:
    payload = json.dumps(rows, sort_keys=True, separators=(",", ":"), default=str).encode()
    return hashlib.sha256(payload).hexdigest()


def keyed(rows: list[dict[str, object]]) -> dict[tuple[object, object], dict[str, object]]:
    result = {(row["instrument_key"], row["provider"]): row for row in rows}
    if len(result) != len(rows):
        raise RuntimeError("duplicate market-symbol keys")
    return result


def write_timestamps(
    candidate: Path, updates: list[tuple[object, object, object, object]]
) -> None:
    conn = sqlite3.connect(candidate)
    try:
        conn.execute("BEGIN IMMEDIATE")
        for last_checked_at, verified_at, instrument_key, provider in updates:
            cursor = conn.execute(
                """
                UPDATE instrument_market_symbols
                   SET last_checked_at = ?, verified_at = ?
                 WHERE provider = ? AND instrument_id = (
                    SELECT instrument_id FROM instruments WHERE instrument_key = ?
                 )
                """,
                (last_checked_at, verified_at, provider, instrument_key),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("market-symbol timestamp update did not affect exactly one row")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--source", type=Path, default=ROOT / "data/ledger.sqlite")
    parser.add_argument("--audit", type=Path, required=True)
    args = parser.parse_args()
    candidate = args.candidate.resolve()
    source = args.source.resolve()
    audit = args.audit.resolve()
    if not candidate.is_relative_to(QUEUE) or candidate == source:
        raise SystemExit("candidate must be distinct from source and under temp/queue-repairs")
    if not audit.is_relative_to(QUEUE) or audit.exists():
        raise SystemExit("audit must be a new path under temp/queue-repairs")

    from ledger.shadow import _content_hash, export_curated_state

    source_hash_before = _content_hash(source)
    candidate_hash_before = _content_hash(candidate)
    source_rows = keyed(export_curated_state(source).market_symbols)
    candidate_rows = keyed(export_curated_state(candidate).market_symbols)
    if source_rows.keys() != candidate_rows.keys():
        raise SystemExit("market-symbol keys differ; candidate was not modified")

    semantic_fields = None
    updates: list[tuple[object, object, object, object]] = []
    originals: list[tuple[object, object, object, object]] = []
    before_timestamps: list[dict[str, object]] = []
    after_timestamps: list[dict[str, object]] = []
    for key in sorted(source_rows, key=str):
        source_row = source_rows[key]
        candidate_row = candidate_rows[key]
        current_semantic_fields = set(source_row) - LOCAL_FIELDS - TIMESTAMP_FIELDS
        candidate_semantic_fields = set(candidate_row) - LOCAL_FIELDS - TIMESTAMP_FIELDS
        if semantic_fields is None:
            semantic_fields = current_semantic_fields
        if current_semantic_fields != semantic_fields or candidate_semantic_fields != semantic_fields:
            raise SystemExit("market-symbol row schemas differ; candidate was not modified")
        if any(source_row.get(field) != candidate_row.get(field) for field in semantic_fields):
            raise SystemExit("market-symbol semantic fields differ; candidate was not modified")
        before_timestamps.append({"key": key, **{field: candidate_row.get(field) for field in TIMESTAMP_FIELDS}})
        after_timestamps.append({"key": key, **{field: source_row.get(field) for field in TIMESTAMP_FIELDS}})
        if any(source_row.get(field) != candidate_row.get(field) for field in TIMESTAMP_FIELDS):
            updates.append((source_row.get("last_checked_at"), source_row.get("verified_at"), *key))
            originals.append((candidate_row.get("last_checked_at"), candidate_row.get("verified_at"), *key))

    write_timestamps(candidate, updates)
    try:
        source_hash_after = _content_hash(source)
        candidate_hash_after = _content_hash(candidate)
        refreshed = keyed(export_curated_state(candidate).market_symbols)
        if source_hash_after != source_hash_before:
            raise RuntimeError("source semantic hash changed during refresh")
        if candidate_hash_after != candidate_hash_before:
            raise RuntimeError("candidate semantic hash changed during timestamp refresh")
        if any(
            refreshed[key].get(field) != source_rows[key].get(field)
            for key in source_rows for field in TIMESTAMP_FIELDS
        ):
            raise RuntimeError("candidate timestamp verification failed")
    except Exception as exc:
        write_timestamps(candidate, originals)
        failure = {
            "status": "failed_and_restored",
            "error": f"{type(exc).__name__}: {exc}",
            "mapping_count": len(source_rows),
            "attempted_update_count": len(updates),
            "timestamp_digest_before": digest(before_timestamps),
            "timestamp_digest_attempted": digest(after_timestamps),
        }
        audit.write_text(json.dumps(failure, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        raise

    result = {
        "status": "passed",
        "mapping_count": len(source_rows),
        "updated_count": len(updates),
        "checked_semantic_fields": sorted(semantic_fields or ()),
        "timestamp_fields": sorted(TIMESTAMP_FIELDS),
        "timestamp_digest_before": digest(before_timestamps),
        "timestamp_digest_after": digest(after_timestamps),
        "source_semantic_hash_before": source_hash_before,
        "source_semantic_hash_after": source_hash_after,
        "candidate_semantic_hash_before": candidate_hash_before,
        "candidate_semantic_hash_after": candidate_hash_after,
    }
    audit.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
