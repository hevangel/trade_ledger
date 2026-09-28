"""Run the cleanup acceptance checks in a fixed, fail-closed sequence.

Usage (from the repository root)::

    uv run python task-extract-cleanup/run_validation.py

Each invocation gets a new directory under ``temp/queue-repairs/validation``.
The state file is deliberately machine-readable so a cheaper monitor can check
the run without interpreting console output.
"""
from __future__ import annotations

import datetime as dt
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import uuid
from validation_inputs import INPUTS, fingerprint


ROOT = Path(__file__).resolve().parents[1]
OUT_ROOT = ROOT / "temp" / "queue-repairs" / "validation"


def write_json(path: Path, value: object) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def reusable_step(old: object, name: str, current: str, prior_path: Path) -> bool:
    if not isinstance(old, dict):
        return False
    old_log = Path(old["log"]) if old.get("log") else None
    return bool(
        old.get("name") == name and old.get("status") == "passed" and old.get("exit_code") == 0
        and old.get("input_paths") == INPUTS[name]
        and old.get("input_fingerprint") == current
        and old.get("input_fingerprint_after") == current
        and old_log and old_log.is_file() and old_log.stat().st_size > 0
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reuse-state", type=Path, help="reuse only fresh passed steps from this prior state")
    args = parser.parse_args()
    prior_path = args.reuse_state.resolve() if args.reuse_state else None
    prior_records: dict[str, dict] = {}
    if prior_path:
        try:
            prior = json.loads(prior_path.read_text(encoding="utf-8"))
            prior_steps = prior.get("steps") if isinstance(prior, dict) else None
            prior_names = [item.get("name") for item in prior_steps] if isinstance(prior_steps, list) and all(isinstance(item, dict) for item in prior_steps) else []
            if not isinstance(prior, dict) or not isinstance(prior_steps, list) or len(prior_names) != len(set(prior_names)):
                print("warning: reuse state has invalid or duplicate steps; running all steps")
            else:
                prior_records = {item["name"]: item for item in prior_steps if item.get("name")}
        except (OSError, json.JSONDecodeError):
            print(f"warning: cannot read reuse state {prior_path}; running all steps")
    run_id = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    run_dir = OUT_ROOT / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    pytest_tmp = run_dir / "pytest-tmp"
    pytest_tmp.mkdir()
    state_path = run_dir / "state.json"
    npm = shutil.which("npm") or shutil.which("npm.cmd") or "npm"
    steps = [
        ("pytest", ["uv", "run", "python", "-m", "pytest", "-q", "--basetemp", str(pytest_tmp / "basetemp")], ROOT, [ROOT / "pyproject.toml", ROOT / "uv.lock", ROOT / "src", ROOT / "tests"]),
        ("ruff", ["uv", "run", "python", "-m", "ruff", "check", "src", "tests"], ROOT, [ROOT / "pyproject.toml", ROOT / "uv.lock", ROOT / "src", ROOT / "tests"]),
        ("frontend_tests", [npm, "test"], ROOT / "frontend", [ROOT / "frontend" / "package.json", ROOT / "frontend" / "package-lock.json", ROOT / "frontend" / "src", ROOT / "frontend" / "tests"]),
        ("frontend_build", [npm, "run", "build"], ROOT / "frontend", [ROOT / "frontend" / "package.json", ROOT / "frontend" / "package-lock.json", ROOT / "frontend" / "src"]),
        ("docs_build", ["uv", "run", "python", "scripts/build_docs.py"], ROOT, [ROOT / "scripts" / "build_docs.py", ROOT / "spec"]),
        ("docs_check", ["uv", "run", "python", "scripts/build_docs.py", "--check"], ROOT, [ROOT / "scripts" / "build_docs.py", ROOT / "spec", ROOT / "docs" / "index.html"]),
    ]
    state: dict[str, object] = {
        "schema": 1,
        "run_id": run_id,
        "started_at": dt.datetime.now(dt.UTC).isoformat(),
        "status": "running",
        "steps": [],
    }
    write_json(state_path, state)
    print(f"validation run: {run_id}")
    overall = 0
    for name, command, cwd, inputs in steps:
        log_path = run_dir / f"{name}.log"
        started = time.monotonic()
        record = {"name": name, "command": command, "cwd": str(cwd), "status": "running", "log": str(log_path), "input_paths": INPUTS[name], "input_fingerprint": fingerprint(INPUTS[name])}
        cast_steps = state["steps"]
        assert isinstance(cast_steps, list)
        cast_steps.append(record)
        write_json(state_path, state)
        print(f"[{name}] running")
        old = prior_records.get(name)
        current = record["input_fingerprint"]
        old_log = Path(old["log"]) if old and old.get("log") else None
        reusable = reusable_step(old, name, current, prior_path) if old else False
        if reusable:
            record.update({"status": "passed", "exit_code": 0, "log": str(old_log),
                           "input_fingerprint_after": current, "duration_seconds": 0,
                           "reused_from": str(prior_path), "reused_command": old.get("command")})
            write_json(state_path, state)
            print(f"[{name}] reused ({old_log})")
            continue
        try:
            with log_path.open("w", encoding="utf-8", errors="replace") as log:
                log.write("$ " + " ".join(command) + "\n\n")
                step_env = {
                    **os.environ,
                    "PYTHONUNBUFFERED": "1",
                    # pytest's default user temp root is ACL-locked in this
                    # environment; keep every disposable artifact in temp/.
                    "TMP": str(pytest_tmp),
                    "TEMP": str(pytest_tmp),
                    "TMPDIR": str(pytest_tmp),
                }
                completed = subprocess.run(
                    command, cwd=cwd, env=step_env,
                    stdout=log, stderr=subprocess.STDOUT, check=False,
                )
            code = completed.returncode
            record.update({"status": "passed" if code == 0 else "failed", "exit_code": code})
            if code != 0:
                overall = code or 1
        except OSError as exc:
            log_path.write_text(f"could not start command: {exc}\n", encoding="utf-8")
            record.update({"status": "blocked", "exit_code": None, "error": str(exc)})
            overall = 1
        record["input_fingerprint_after"] = fingerprint(INPUTS[name])
        if record["input_fingerprint_after"] != record["input_fingerprint"]:
            record.update(status="failed", error="validation inputs changed during execution")
            overall = 1
        record["duration_seconds"] = round(time.monotonic() - started, 3)
        write_json(state_path, state)
        print(f"[{name}] {record['status']} ({record.get('exit_code')})")
        if record["status"] != "passed":
            for later_name, _, later_cwd, _ in steps[len(cast_steps):]:
                cast_steps.append({"name": later_name, "cwd": str(later_cwd), "status": "skipped", "reason": f"{name} failed"})
            break
    state["status"] = "passed" if overall == 0 else "failed"
    state["finished_at"] = dt.datetime.now(dt.UTC).isoformat()
    state["exit_code"] = overall
    write_json(state_path, state)
    print(f"state: {state_path}")
    return overall


if __name__ == "__main__":
    raise SystemExit(main())
