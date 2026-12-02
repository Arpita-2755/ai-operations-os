"""Idempotently create GitHub labels, milestones and one issue per WP from docs/memory/wp_backlog.yaml.

Requires `gh` on PATH and GH_TOKEN (source scripts/env.sh). Closes issues whose WP status is done/cut.
"""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
OWNERS = {"A": "Arpita Mishra", "F": "Ajatshatru Singh", "D": "Dhiraj Gupta"}
LABELS = {
    "dept:ai-ml": ("7057ff", "AI/ML department (Arpita Mishra)"),
    "dept:fullstack": ("0e8a16", "Full-Stack department (Ajatshatru Singh)"),
    "dept:data-science": ("1d76db", "Data Science department (Dhiraj Gupta)"),
    "dept:lead": ("d93f0b", "Lead / integration / management (Arpita Mishra)"),
    "work-package": ("c5def5", "Planned work package"),
}
MILESTONES = {
    "P0": "P0 Pre-flight + bootstrap",
    "P1": "P1 Planning + architecture",
    "P2": "P2 Walking skeleton (v0.1)",
    "P3": "P3 Data layer (v0.2)",
    "P4": "P4 ML (v0.3)",
    "P5": "P5 Copilot + RAG (v0.4)",
    "P6": "P6 Frontend",
    "P7": "P7 Integration + hardening (v0.5)",
    "P9": "P9 Evidence capture",
    "P10": "P10 Report + deliverables",
    "P11": "P11 Final QA + handoff (v1.0)",
}


def gh(*args: str, check: bool = True) -> str:
    for attempt in range(3):
        r = subprocess.run(["gh", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        if r.returncode == 0 or not check:
            return r.stdout
        time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"gh {' '.join(args[:3])} failed: {r.stderr[:200]}")


def main() -> None:
    repo = gh("repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner").strip()
    for name, (color, desc) in LABELS.items():
        gh("label", "create", name, "--color", color, "--description", desc, "--force")
    existing_ms = {
        m["title"]: m["number"]
        for m in json.loads(gh("api", f"repos/{repo}/milestones?state=all&per_page=100"))
    }
    for title in MILESTONES.values():
        if title not in existing_ms:
            gh("api", f"repos/{repo}/milestones", "-f", f"title={title}")
    issues = json.loads(
        gh("issue", "list", "--state", "all", "--limit", "300", "--json", "number,title,state")
    )
    by_wp = {i["title"].split(" ")[0]: i for i in issues}
    data = yaml.safe_load((ROOT / "docs/memory/wp_backlog.yaml").read_text(encoding="utf-8"))["wps"]
    for w in data:
        title = f"{w['id']} {w['title']}"
        body = (
            f"**Owner:** {OWNERS[w['owner']]} (`dept:{w['dept']}`)  \n**Effort weight:** {w['weight']}  \n"
            f"**Phase:** {MILESTONES[w['phase']]}  \n**Outcomes:** {', '.join(w.get('outcomes', [])) or '-'}\n\n"
            f"**Acceptance criteria:** {w['accept']}\n\n_Rendered from `docs/memory/wp_backlog.yaml`._"
        )
        if w["id"] not in by_wp:
            gh(
                "issue",
                "create",
                "--title",
                title,
                "--body",
                body,
                "--label",
                f"dept:{w['dept']}",
                "--label",
                "work-package",
                "--milestone",
                MILESTONES[w["phase"]],
            )
            print("created", w["id"])
        else:
            issue = by_wp[w["id"]]
            if w["status"] in ("done", "cut") and issue["state"] == "OPEN":
                gh(
                    "issue",
                    "close",
                    str(issue["number"]),
                    "--reason",
                    "completed" if w["status"] == "done" else "not planned",
                )
                print("closed", w["id"])


if __name__ == "__main__":
    main()
