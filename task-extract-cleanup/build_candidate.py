"""Safely launch a reproducible shadow build into a new temp candidate."""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUEUE = ROOT / "temp/queue-repairs"


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a non-overwriting verified shadow candidate.")
    parser.add_argument("--target", type=Path, required=True, help="new SQLite path under temp/queue-repairs")
    parser.add_argument("--report", type=Path, required=True, help="new redacted report path")
    parser.add_argument("--source", type=Path, default=ROOT / "data/ledger.sqlite")
    parser.add_argument("--expected-source-hash", help="optional current source semantic hash to require")
    parser.add_argument("--verify-enrich", action="store_true", help="run checker, then guarded geometry enrichment")
    args = parser.parse_args()
    target = args.target.resolve()
    report = args.report.resolve()
    if not target.is_relative_to(QUEUE.resolve()) or not report.is_relative_to(QUEUE.resolve()):
        raise SystemExit("target and report must be under temp/queue-repairs")
    companion = target.with_name(f"{target.stem}.config.json")
    log_dir = target.with_name(f"{target.stem}.logs")
    for path in (target, report, companion, log_dir):
        if path.exists():
            raise SystemExit(f"refusing to overwrite existing path: {path}")
    from ledger.shadow import _content_hash, build_shadow
    state_path = target.with_name(f"{target.stem}.state.json")
    if state_path.exists():
        raise SystemExit(f"refusing to overwrite existing path: {state_path}")
    source_before = _content_hash(args.source)
    if args.expected_source_hash and source_before != args.expected_source_hash:
        raise SystemExit("source semantic hash does not match --expected-source-hash")
    build_command = ["uv", "run", "python", str(Path(__file__).resolve()),
                     "--target", str(target), "--report", str(report)]
    state_path.write_text(json.dumps({"status": "running", "source_hash_before": source_before,
                                      "command": build_command}, indent=2) + "\n", encoding="utf-8")
    try:
        out = build_shadow(source_db=args.source, target_db=target, statements_dir=ROOT / "Statements",
                           repo_root=ROOT, report_path=report, verify_reproducible=True)
        source_after = _content_hash(args.source)
        if source_after != source_before:
            raise RuntimeError("live source semantic hash changed during build")
        state_path.write_text(json.dumps({"status": "succeeded", "source_hash_before": source_before,
                                          "source_hash_after": source_after, "report": str(report),
                                          "command": build_command}, indent=2) + "\n", encoding="utf-8")
        if args.verify_enrich:
            checker = Path(__file__).with_name("check_candidate.py")
            result_path = target.with_name(f"{target.stem}-check.json")
            common = ["uv", "run", "python", str(checker), "--candidate", str(target), "--report", str(report),
                      "--source", str(args.source), "--result", str(result_path)]
            subprocess.run(common, check=True)
            subprocess.run([*common, "--enrich"], check=True)
            state_path.write_text(json.dumps({"status": "verified_and_enriched", "source_hash_before": source_before,
                                              "source_hash_after": source_after, "report": str(report),
                                              "result": str(result_path), "command": build_command,
                                              "verify_enrich": True}, indent=2) + "\n", encoding="utf-8")
    except Exception as exc:
        state_path.write_text(json.dumps({"status": "failed", "source_hash_before": source_before,
                                          "error": f"{type(exc).__name__}: {exc}"}, indent=2) + "\n", encoding="utf-8")
        raise
    print({"target": str(target), "report": str(report), "reproducibility": out.get("reproducibility")})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
