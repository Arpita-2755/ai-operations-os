#!/usr/bin/env bash
# Source me: `source scripts/env.sh`. Puts portable tools on PATH and loads deploy credentials into the
# current shell WITHOUT printing them. Credentials file lives OUTSIDE the repo (never committed).
_REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
_TOOLS="$HOME/.local/aiops-tools"
for d in "$_TOOLS/gh/bin" "$_TOOLS/node-v22.23.5-win-x64" "$_TOOLS/bin" "$_TOOLS/pandoc" "$_TOOLS/graphviz/bin"; do
  [ -d "$d" ] && case ":$PATH:" in *":$d:"*) ;; *) PATH="$d:$PATH";; esac
done
export PATH
# Locate the credentials file (.env.deploy or .env.deploy.txt next to the repo folder)
for f in "$_REPO_ROOT/../.env.deploy" "$_REPO_ROOT/../.env.deploy.txt" "$_REPO_ROOT/.env.deploy"; do
  [ -f "$f" ] && { AIOPS_ENV_FILE="$f"; break; }
done
if [ -n "${AIOPS_ENV_FILE:-}" ]; then
  # Safe parse (values may contain & ? which break `source`). Profile URLs are reduced to usernames.
  eval "$(python - "$AIOPS_ENV_FILE" <<'PY'
import sys, shlex
for line in open(sys.argv[1], encoding="utf-8"):
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    k, v = line.split("=", 1)
    k, v = k.strip(), v.strip().strip('"').strip("'")
    if not v:
        continue
    if k == "HF_USERNAME" or k.startswith("GITHUB_USER_"):
        v = v.rstrip("/").split("/")[-1]
    print(f"export {k}={shlex.quote(v)}")
PY
)"
fi
# GitHub token: prefer existing GH_TOKEN, else the user's Git Credential Manager entry (never printed)
if [ -z "${GH_TOKEN:-}" ]; then
  GH_TOKEN="$(printf 'protocol=https\nhost=github.com\n\n' | GCM_INTERACTIVE=never GIT_TERMINAL_PROMPT=0 git credential fill 2>/dev/null | sed -n 's/^password=//p')"
  export GH_TOKEN
fi
export AIOPS_REPO_ROOT="$_REPO_ROOT"
# Local bridge URLs (dev machine blocks 5432; see ADR-007). Built without printing anything.
if [ -n "${DATABASE_URL:-}" ]; then
  eval "$(python - <<'PY'
import os, shlex, urllib.parse as up
p = up.urlparse(os.environ["DATABASE_URL"])
base = f"postgresql://{p.username}:{p.password}@127.0.0.1:5433"
print(f"export DATABASE_URL_LOCAL={shlex.quote(base + p.path + '?sslmode=disable')}")
print(f"export DATABASE_URL_TEST_LOCAL={shlex.quote(base + '/aiops_test?sslmode=disable')}")
print(f"export DATABASE_URL_TEST_REMOTE={shlex.quote(up.urlunparse(p._replace(path='/aiops_test')))}")
PY
)"
fi

# Embedding model cache inside the project (never a system folder)
export FASTEMBED_CACHE="$_REPO_ROOT/.fastembed_cache"
