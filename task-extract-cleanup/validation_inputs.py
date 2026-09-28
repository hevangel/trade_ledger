"""One source of truth for validation inputs and freshness fingerprints."""
from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON_INPUTS = ["pyproject.toml", "uv.lock", "src", "tests"]
FRONTEND_INPUTS = ["frontend/package.json", "frontend/package-lock.json",
                   "frontend/tsconfig.json", "frontend/vite.config.ts", "frontend/src"]
INPUTS = {
    "pytest": PYTHON_INPUTS,
    "ruff": PYTHON_INPUTS,
    "frontend_tests": [*FRONTEND_INPUTS, "frontend/tests"],
    "frontend_build": FRONTEND_INPUTS,
    "docs_build": ["scripts/build_docs.py", "spec"],
    "docs_check": ["scripts/build_docs.py", "spec", "docs/index.html"],
}


def fingerprint(paths: list[str]) -> str:
    digest = hashlib.sha256()
    for raw in sorted(paths):
        path = ROOT / raw
        if not path.exists():
            raise FileNotFoundError(f"required validation input missing: {raw}")
        files = [path] if path.is_file() else sorted(
            item for item in path.rglob("*") if item.is_file()
            and not ({".git", "__pycache__", "node_modules", "dist", ".pytest_cache", ".ruff_cache"} & set(item.parts))
            and item.suffix not in {".pyc", ".pyo"}
        )
        for item in files:
            relative = item.relative_to(ROOT).as_posix().encode()
            content = item.read_bytes()
            digest.update(len(relative).to_bytes(8, "big") + relative)
            digest.update(len(content).to_bytes(8, "big") + content)
    return digest.hexdigest()
