"""Count non-blank, non-comment source lines for the COCOMO estimate -> results/loc.json (WP-006)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AREAS = {
    "api": ("apps/api/app", ".py"),
    "migrations": ("apps/api/alembic/versions", ".py"),
    "web": ("apps/web/src", (".ts", ".tsx")),
    "e2e": ("apps/web/e2e", ".ts"),
    "data": ("data", ".py"),
    "ml": ("ml", ".py"),
    "copilot": ("copilot", ".py"),
    "tests": ("tests", ".py"),
    "scripts": ("scripts", ".py"),
}


def count(path: Path) -> int:
    n = 0
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        t = line.strip()
        if t and not t.startswith(("#", "//")):
            n += 1
    return n


def main() -> None:
    out = {}
    for name, (d, ext) in AREAS.items():
        files = [
            f
            for f in (ROOT / d).rglob("*")
            if f.suffix in (ext if isinstance(ext, tuple) else (ext,))
            and "node_modules" not in f.parts
            and "generated" not in f.parts
        ]
        out[name] = {"files": len(files), "loc": sum(count(f) for f in files)}
    total = sum(v["loc"] for v in out.values())
    res = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "script": "python scripts/loc_count.py",
        "rule": "non-blank lines not starting with # or //",
        "areas": out,
        "total_loc": total,
        "kloc": round(total / 1000, 2),
    }
    (ROOT / "results/loc.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps({"total_loc": total, **{k: v["loc"] for k, v in out.items()}}))


if __name__ == "__main__":
    main()
