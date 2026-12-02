"""Assemble the minimal API deployment bundle for the Vercel Python runtime into .deploy/api/.

Only runtime code is copied (no docs, inputs, tests, notebooks, data/raw) so the function stays well below the
500 MB bundle limit (ADR-006). The same bundle layout works for Docker/Render (see infra/).
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / ".deploy" / "api"
PACKAGES = {
    "apps/api/app": "app",
    "apps/api/alembic": "alembic",
    "data": "data",
    "ml": "ml",
    "copilot": "copilot",
}
IGNORE = shutil.ignore_patterns(
    "__pycache__", "*.pyc", "raw", "generated", "cache", "tests", "*.ipynb", "eval_runs"
)

INDEX = '''"""Vercel Python entrypoint: exposes the FastAPI ASGI app."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.main import app  # noqa: E402

__all__ = ["app"]
'''


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for child in OUT.iterdir():  # empty the folder but keep it (and its .vercel link)
        if child.name == ".vercel":
            continue
        shutil.rmtree(child) if child.is_dir() else child.unlink()
    for src, dst in PACKAGES.items():
        if (ROOT / src).exists():
            shutil.copytree(ROOT / src, OUT / dst, ignore=IGNORE)
    (OUT / "results").mkdir(exist_ok=True)
    for f in (ROOT / "results").glob("*.json"):  # measured metrics served by /models (small files)
        shutil.copy(f, OUT / "results" / f.name)
    model_src = ROOT / ".fastembed_cache"
    if model_src.exists():  # bundle the embedding model so cold starts need no download
        shutil.copytree(
            model_src, OUT / "models" / "fastembed", ignore=shutil.ignore_patterns("*.lock", ".locks")
        )
    shutil.copy(ROOT / "apps/api/alembic.ini", OUT / "alembic.ini")
    shutil.copy(ROOT / "apps/api/requirements.txt", OUT / "requirements.txt")
    (OUT / "index.py").write_text(INDEX, encoding="utf-8")
    vercel = {"functions": {"index.py": {"maxDuration": 60}}}
    (OUT / "vercel.json").write_text(json.dumps(vercel, indent=2), encoding="utf-8")
    (OUT / ".python-version").write_text("3.12\n", encoding="utf-8")
    sha = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True
    ).stdout
    (OUT / "BUILD_INFO.json").write_text(json.dumps({"git_sha": sha.strip()}), encoding="utf-8")
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
    print(f"bundle ready: {OUT.relative_to(ROOT)} ({size / 1024:.0f} KiB source, git {sha.strip()})")


if __name__ == "__main__":
    main()
