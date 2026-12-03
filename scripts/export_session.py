"""Export a Claude Code session transcript (.jsonl) to a readable, REDACTED Markdown + HTML chat log.

python scripts/export_session.py <session.jsonl> <out_dir>

Redaction: every value from ../.env.deploy(.txt) and ../.aiops-secrets.local, token-like patterns (GitHub, Groq,
Hugging Face, Vercel, JWTs, Postgres URLs with passwords) and the database host name are replaced with [REDACTED].
Tool results are shortened so the log stays readable; the raw .jsonl should be kept privately as the full record.
"""

from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_RESULT = 1500
MAX_INPUT = 1200


def secrets() -> list[str]:
    vals: list[str] = []
    for f in (ROOT.parent / ".env.deploy", ROOT.parent / ".env.deploy.txt", ROOT.parent / ".aiops-secrets.local"):
        if f.exists():
            for line in f.read_text(encoding="utf-8").splitlines():
                if "=" in line and not line.strip().startswith("#"):
                    k, v = line.split("=", 1)
                    v = v.strip().strip('"').strip("'")
                    if len(v) >= 12 and not k.strip().startswith(("GITHUB_USER", "HF_USERNAME", "LLM_BASE_URL")):
                        vals.append(v)
                        m = re.search(r"@([^/:?]+)", v)  # database host inside a URL
                        if m:
                            vals.append(m.group(1))
                            vals.append(m.group(1).split(".")[0])
    return sorted(set(vals), key=len, reverse=True)


PATTERNS = [
    re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})"),
    re.compile(r"\bgsk_[A-Za-z0-9]{30,}"),
    re.compile(r"\bhf_[A-Za-z0-9]{30,}"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
    re.compile(r"postgres(?:ql)?(?:\+\w+)?://[^\s'\"]+:[^\s'\"@]+@[^\s'\"]+"),
    re.compile(r"\bep-[a-z]+-[a-z]+-[a-z0-9]+(?:-pooler)?\b"),
]


def redact(text: str, vals: list[str]) -> str:
    for v in vals:
        text = text.replace(v, "[REDACTED]")
    for p in PATTERNS:
        text = p.sub("[REDACTED]", text)
    return text


def blocks(msg: dict) -> list[dict]:
    c = msg.get("content")
    if isinstance(c, str):
        return [{"type": "text", "text": c}]
    return c if isinstance(c, list) else []


def result_text(b: dict) -> str:
    c = b.get("content")
    if isinstance(c, list):
        return "\n".join(x.get("text", "[image]" if x.get("type") == "image" else "") for x in c)
    return str(c or "")


def main() -> None:
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    vals = secrets()
    md: list[str] = ["# Capstone build session — AI Operations OS / Kriyora", "",
                     "Exported, redacted chat log of the Claude Code session that built the project (2026-12-03).",
                     "Secrets are replaced with [REDACTED]; long tool outputs are shortened.", ""]
    turns = 0
    for line in src.read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if e.get("type") not in ("user", "assistant") or e.get("isSidechain"):
            continue
        msg = e.get("message") or {}
        ts = (e.get("timestamp") or "")[:19].replace("T", " ")
        for b in blocks(msg):
            t = b.get("type")
            if t == "text" and b.get("text", "").strip():
                text = redact(b["text"], vals)
                if msg.get("role") == "user":
                    if text.lstrip().startswith(("<system-reminder>", "<task-notification>", "[SYSTEM NOTIFICATION")):
                        md += [f"> *system note ({ts})*: " + text.strip().splitlines()[0][:300], ""]
                        continue
                    turns += 1
                    md += [f"## 🧑 User — {ts}", "", text.strip(), ""]
                else:
                    md += [f"### 🤖 Assistant — {ts}", "", text.strip(), ""]
            elif t == "tool_use":
                inp = b.get("input") or {}
                desc = inp.get("description") or inp.get("file_path") or inp.get("query") or ""
                body = inp.get("command") or inp.get("content") or inp.get("prompt") or json.dumps(inp)[:MAX_INPUT]
                body = redact(str(body), vals)
                if len(body) > MAX_INPUT:
                    body = body[:MAX_INPUT] + f"\n… [{len(body) - MAX_INPUT} more characters]"
                md += [f"<details><summary>🔧 {b.get('name')} — {html.escape(redact(str(desc), vals))[:200]}</summary>", "",
                       "```", body, "```", "", "</details>", ""]
            elif t == "tool_result":
                r = redact(result_text(b), vals)
                if len(r) > MAX_RESULT:
                    r = r[:MAX_RESULT] + f"\n… [{len(r) - MAX_RESULT} more characters]"
                if r.strip():
                    md += ["<details><summary>↳ result</summary>", "", "```", r, "```", "", "</details>", ""]
    text = "\n".join(md)
    (out / "SESSION_TRANSCRIPT.md").write_text(text, encoding="utf-8")
    body = html.escape(text)
    page = ("<!doctype html><html><head><meta charset='utf-8'><title>Capstone build session</title><style>"
            "body{font-family:system-ui,Segoe UI,sans-serif;max-width:1000px;margin:2rem auto;padding:0 1rem;"
            "white-space:pre-wrap;line-height:1.5;color:#0f172a}</style></head><body>" + body + "</body></html>")
    (out / "SESSION_TRANSCRIPT.html").write_text(page, encoding="utf-8")
    print(f"exported {turns} user turns -> {out / 'SESSION_TRANSCRIPT.md'} ({len(text) // 1024} KiB)")


if __name__ == "__main__":
    main()
