from __future__ import annotations

import importlib.util
import sqlite3
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "task-extract-cleanup/sync_candidate_market_timestamps.py"
SPEC = importlib.util.spec_from_file_location("candidate_timestamp_sync", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_timestamp_writer_rejects_duplicates_and_rolls_back_partial_update(tmp_path):
    duplicate = {"instrument_key": "ik1", "provider": "yahoo"}
    with pytest.raises(RuntimeError, match="duplicate"):
        MODULE.keyed([duplicate, duplicate.copy()])

    database = tmp_path / "candidate.sqlite"
    with sqlite3.connect(database) as conn:
        conn.executescript(
            """
            CREATE TABLE instruments(instrument_id INTEGER PRIMARY KEY, instrument_key TEXT UNIQUE);
            CREATE TABLE instrument_market_symbols(
                instrument_id INTEGER, provider TEXT, last_checked_at TEXT, verified_at TEXT
            );
            INSERT INTO instruments VALUES (1, 'ik1');
            INSERT INTO instrument_market_symbols VALUES (1, 'yahoo', 'old-check', 'old-verify');
            """
        )

    with pytest.raises(RuntimeError, match="exactly one row"):
        MODULE.write_timestamps(
            database,
            [
                ("new-check", "new-verify", "ik1", "yahoo"),
                ("missing-check", "missing-verify", "missing", "yahoo"),
            ],
        )

    with sqlite3.connect(database) as conn:
        row = conn.execute(
            "SELECT last_checked_at, verified_at FROM instrument_market_symbols"
        ).fetchone()
    assert row == ("old-check", "old-verify")
