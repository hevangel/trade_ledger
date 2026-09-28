"""Summarize cleanup gates for an offline monitor, without declaring false green.

This reads only generated JSON artifacts and writes ``progress.json`` under
``temp/queue-repairs``. Missing artifacts are reported as ``pending``.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
import importlib.util
from pathlib import Path
import sys
import argparse


ROOT = Path(__file__).resolve().parents[1]
QUEUE = ROOT / "temp" / "queue-repairs"


def read_json(path: Path) -> object | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default=str(QUEUE / "progress.json"))
    parser.add_argument("--audit", default=str(QUEUE / "audit-final.json"))
    parser.add_argument("--candidate-check", default=str(QUEUE / "candidate-check.json"))
    parser.add_argument("--validation-state")
    args = parser.parse_args()
    output = Path(args.output)
    queue_root = QUEUE.resolve()
    if queue_root not in output.resolve().parents:
        parser.error("--output must be under temp/queue-repairs")
    audit_path = Path(args.audit)
    candidate_path = Path(args.candidate_check)
    audit = read_json(audit_path)
    candidate = read_json(candidate_path)
    if args.validation_state:
        runs = [Path(args.validation_state)]
    else:
        runs = sorted((QUEUE / "validation").glob("*/state.json"), key=lambda p: p.stat().st_mtime) if (QUEUE / "validation").exists() else []
    validation = read_json(runs[-1]) if runs else None
    checker_path = Path(__file__).with_name("check_validation.py")
    spec = importlib.util.spec_from_file_location("cleanup_validation_checker", checker_path)
    checker = importlib.util.module_from_spec(spec) if spec and spec.loader else None
    if checker and spec and spec.loader:
        spec.loader.exec_module(checker)
    queue_count = len(audit) if isinstance(audit, list) else None
    candidate_passed = candidate is not None and candidate.get("passed") is True if isinstance(candidate, dict) else False
    validation_errors = checker.evaluate(validation, runs[-1]) if checker and validation is not None else ["validation state is missing"]
    validation_passed = not validation_errors
    checks = {
        "candidate_integrity": "passed" if candidate_passed else ("pending" if candidate is None else "failed"),
        "validation": "passed" if validation_passed else ("pending" if validation is None else "failed"),
        "queue_review": "passed" if queue_count == 0 else ("pending" if queue_count is None else "open"),
    }
    overall = "passed" if all(value == "passed" for value in checks.values()) else "in_progress"
    result = {
        "schema": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "overall": overall,
        "checks": checks,
        "review_queue": {"audit": str(audit_path), "open_statement_count": queue_count},
        "candidate_check": str(candidate_path),
        "latest_validation": str(runs[-1]) if runs else None,
        "validation_errors": validation_errors,
        "note": "Queue reductions and candidate hashes do not establish semantic correctness; unresolved evidence remains open.",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0 if overall == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
