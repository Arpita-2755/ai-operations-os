"""Render TASKS.md + CONTRIBUTION_LEDGER.md from docs/memory/wp_backlog.yaml and check the fairness balance.

Commit SHAs are collected from git trailers `WP: WP-xxx`. Exits 1 if any member is outside 1/3 +/- 5 points.
"""

from __future__ import annotations

import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
OWNERS = {"A": "Arpita Mishra", "F": "Ajatshatru Singh", "D": "Dhiraj Gupta"}


def commits_by_wp() -> dict[str, list[str]]:
    fmt = "%h%x09%(trailers:key=WP,valueonly,separator=%x2C)"
    out = subprocess.run(
        ["git", "log", f"--format={fmt}"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout
    res: dict[str, list[str]] = defaultdict(list)
    for line in out.splitlines():
        sha, _, wps = line.partition("\t")
        for wp in filter(None, (w.strip() for w in wps.split(","))):
            res[wp].append(sha)
    return res


def main() -> int:
    data = yaml.safe_load((ROOT / "docs/memory/wp_backlog.yaml").read_text(encoding="utf-8"))["wps"]
    shas = commits_by_wp()
    live = [w for w in data if w["status"] != "cut"]
    total = sum(w["weight"] for w in live)
    per: dict[str, int] = defaultdict(int)
    done: dict[str, int] = defaultdict(int)
    for w in live:
        per[w["owner"]] += w["weight"]
        if w["status"] == "done":
            done[w["owner"]] += w["weight"]

    tasks = [
        "# TASKS — WP backlog (rendered from `wp_backlog.yaml`; mirrors GitHub Issues)",
        "",
        "| WP | Title | Owner | Dept | Wt | Phase | Outcomes | Status | Acceptance |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    ledger = [
        "# CONTRIBUTION LEDGER (rendered from `wp_backlog.yaml` + git trailers)",
        "",
        "Work is executed by Claude Code under the team's direction; responsibility, review and viva-readiness are",
        "attributed by department. Effort weights are planning estimates (1-5) fixed at planning time, not measured hours.",
        "",
        "## Balance",
        "",
        "| Member | Planned weight | Share | Done weight |",
        "|---|---|---|---|",
    ]
    ok = True
    for key, name in OWNERS.items():
        share = 100 * per[key] / total
        ok &= abs(share - 100 / 3) <= 5
        ledger.append(f"| {name} | {per[key]} | {share:.1f}% | {done[key]} |")
    verdict = "OK" if ok else "VIOLATED"
    ledger += [
        "",
        f"Total planned weight: {total}. Fairness rule: each share within 33.3% +/- 5 points -> **{verdict}**.",
        "",
        "## Work packages",
        "",
        "| WP | Title | Owner | Weight | Status | Commits | Evidence | Tests |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for w in data:
        outcomes = ",".join(w.get("outcomes", []))
        tasks.append(
            f"| {w['id']} | {w['title']} | {OWNERS[w['owner']]} | {w['dept']} | {w['weight']} | "
            f"{w['phase']} | {outcomes} | {w['status']} | {w['accept']} |"
        )
        c = shas.get(w["id"], [])
        more = " …" if len(c) > 6 else ""
        ledger.append(
            f"| {w['id']} | {w['title']} | {OWNERS[w['owner']]} | {w['weight']} | {w['status']} | "
            f"{' '.join(c[:6])}{more} | {', '.join(w.get('evidence', []))} | {', '.join(w.get('tests', []))} |"
        )
    (ROOT / "docs/memory/TASKS.md").write_text("\n".join(tasks) + "\n", encoding="utf-8")
    (ROOT / "docs/memory/CONTRIBUTION_LEDGER.md").write_text("\n".join(ledger) + "\n", encoding="utf-8")
    print("balance:", {OWNERS[k]: f"{100 * v / total:.1f}%" for k, v in per.items()}, verdict)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
