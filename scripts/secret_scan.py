"""Lightweight secret scanner (fallback when gitleaks is unavailable).

Scans the given files (default: git staged + tracked files) for high-risk token patterns and for any literal
value from the local deploy-credentials file. Exits 1 on findings. Never prints the secret itself.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

PATTERNS: dict[str, re.Pattern[str]] = {
    "github_token": re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b"),
    "hf_token": re.compile(r"\bhf_[A-Za-z0-9]{30,}\b"),
    "groq_key": re.compile(r"\bgsk_[A-Za-z0-9]{40,}\b"),
    "openai_like_key": re.compile(r"\bsk-(?:or-|proj-)?[A-Za-z0-9_-]{32,}\b"),
    "google_api_key": re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    "aws_access_key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "postgres_url_with_password": re.compile(
        r"postgres(?:ql)?(?:\+\w+)?://[^:\s/]+:(?!aiops@|postgres@|password@|test@)[^@\s]{8,}@[^\s]*(neon\.tech|supabase\.co|render\.com|amazonaws\.com)"
    ),
    "vercel_token_assignment": re.compile(r"VERCEL_TOKEN\s*[=:]\s*['\"]?[A-Za-z0-9]{20,}"),
    "private_key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
}
SKIP_SUFFIXES = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".pdf",
    ".pptx",
    ".docx",
    ".doc",
    ".zip",
    ".pkl",
    ".joblib",
    ".onnx",
    ".parquet",
    ".xlsx",
    ".ico",
    ".woff",
    ".woff2",
    ".bundle",
}


def _deploy_values(repo: Path) -> list[str]:
    vals: list[str] = []
    for cand in (repo.parent / ".env.deploy", repo.parent / ".env.deploy.txt"):
        if cand.exists():
            for line in cand.read_text(encoding="utf-8").splitlines():
                if "=" in line and not line.strip().startswith("#"):
                    key, v = line.split("=", 1)
                    v = v.strip().strip('"').strip("'")
                    # usernames / base URLs are public identifiers, only secrets are checked
                    if len(v) >= 16 and not key.strip().startswith(
                        ("GITHUB_USER_", "HF_USERNAME", "LLM_BASE_URL", "LLM_MODEL")
                    ):
                        vals.append(v)
    return vals


def main(argv: list[str]) -> int:
    repo = Path(__file__).resolve().parent.parent
    if argv:
        files = [Path(a) for a in argv]
    else:
        out = subprocess.run(
            ["git", "ls-files", "-co", "--exclude-standard"],
            cwd=repo,
            capture_output=True,
            text=True,
            check=True,
        )
        files = [repo / f for f in out.stdout.splitlines() if f]
    secrets = _deploy_values(repo)
    findings = 0
    for f in files:
        if f.suffix.lower() in SKIP_SUFFIXES or not f.is_file() or f.stat().st_size > 5_000_000:
            continue
        try:
            text = f.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for name, pat in PATTERNS.items():
            for m in pat.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                print(f"SECRET? {name} in {f.relative_to(repo) if f.is_relative_to(repo) else f}:{line}")
                findings += 1
        for v in secrets:
            if v in text:
                print(f"SECRET! a value from .env.deploy appears in {f}")
                findings += 1
    if findings:
        print(f"secret_scan: {findings} finding(s) - commit blocked")
        return 1
    print("secret_scan: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
