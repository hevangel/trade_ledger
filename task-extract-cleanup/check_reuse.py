"""Small offline self-check for validation-step reuse safety."""
from __future__ import annotations

import tempfile
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))
from run_validation import reusable_step  # noqa: E402
from validation_inputs import INPUTS, fingerprint  # noqa: E402


def main() -> int:
    with tempfile.TemporaryDirectory(dir=Path(__file__).parents[1] / "temp") as raw:
        log = Path(raw) / "step.log"
        log.write_text("passed\n", encoding="utf-8")
        current = fingerprint(INPUTS["ruff"])
        state = {"name": "ruff", "status": "passed", "exit_code": 0,
                 "log": str(log), "input_paths": INPUTS["ruff"],
                 "input_fingerprint": current, "input_fingerprint_after": current}
        assert reusable_step(state, "ruff", current, Path(raw) / "state.json")
        stale = {**state, "input_fingerprint": "stale"}
        assert not reusable_step(stale, "ruff", current, Path(raw) / "state.json")
        log.unlink()
        assert not reusable_step(state, "ruff", current, Path(raw) / "state.json")
    print("reuse self-check passed: valid reused, stale hash rejected, missing log rejected")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
