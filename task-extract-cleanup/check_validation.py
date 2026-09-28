"""Fail-closed checker for a validation runner state file.

Usage::
    uv run python task-extract-cleanup/check_validation.py temp/.../state.json
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
from validation_inputs import INPUTS, fingerprint


EXPECTED = ["pytest", "ruff", "frontend_tests", "frontend_build", "docs_build", "docs_check"]
ROOT = Path(__file__).resolve().parents[1]


def evaluate(state: object, path: Path) -> list[str]:
    if not isinstance(state, dict):
        return ["state is not an object"]
    items = state.get("steps")
    if not isinstance(items, list):
        return ["steps is not a list"]
    names = [item.get("name") for item in items if isinstance(item, dict)]
    errors: list[str] = []
    if len(names) != len(set(names)):
        errors.append("duplicate step names")
    records = {item.get("name"): item for item in items if isinstance(item, dict)}
    for name in EXPECTED:
        item = records.get(name)
        if item is None:
            errors.append(f"missing step: {name}")
        elif item.get("status") != "passed" or item.get("exit_code") != 0:
            errors.append(f"{name}: {item.get('status')} exit={item.get('exit_code')}")
        elif not item.get("log") or not Path(item["log"]).is_file():
            errors.append(f"{name}: log artifact is missing")
        elif not Path(item["log"]).stat().st_size:
            errors.append(f"{name}: log artifact is empty")
        if item is not None and not item.get("input_fingerprint"):
            errors.append(f"{name}: input fingerprint is missing")
        elif item is not None:
            if item.get("input_paths") != INPUTS[name]:
                errors.append(f"{name}: required input manifest is missing or incorrect")
            else:
                try:
                    current = fingerprint(INPUTS[name])
                    if current != item["input_fingerprint"] or item.get("input_fingerprint_after") != current:
                        errors.append(f"{name}: input fingerprint is stale or changed during execution")
                except OSError as exc:
                    errors.append(f"{name}: cannot verify inputs: {exc}")
    if set(names) != set(EXPECTED):
        errors.append("step set does not exactly match expected steps")
    if state.get("status") != "passed" or state.get("exit_code") != 0:
        errors.append(f"run status: {state.get('status')} exit={state.get('exit_code')}")
    return errors


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: uv run python task-extract-cleanup/check_validation.py STATE.json", file=sys.stderr)
        return 2
    path = Path(sys.argv[1])
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"invalid state file: {exc}", file=sys.stderr)
        return 2
    errors = evaluate(state, path)
    if errors:
        print("VALIDATION FAILED")
        print("\n".join(f"- {error}" for error in errors))
        return 1
    print(f"VALIDATION PASSED: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
