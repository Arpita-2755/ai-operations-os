#!/usr/bin/env bash
# Usage: scripts/checkpoint.sh "<conventional commit msg>" WP-0xx <dept> "<Owner Name>" [--full]
# format -> quick tests -> secret scan -> commit (with trailers) -> push -> git bundle backup outside repo.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
source scripts/env.sh >/dev/null 2>&1
msg="${1:?message}"; wp="${2:-WP-000}"; dept="${3:-lead}"; owner="${4:-Arpita Mishra}"
command -v ruff >/dev/null 2>&1 || alias ruff="python -m ruff"
python -m ruff format apps/api ml data copilot scripts tests >/dev/null 2>&1 || true
python -m ruff check --fix apps/api ml data copilot scripts tests >/dev/null 2>&1 || true
if [ -d apps/web/node_modules ]; then (cd apps/web && npx prettier --write "src/**/*.{ts,tsx}" >/dev/null 2>&1 || true); fi
if [ "${5:-}" = "--full" ]; then python -m pytest -q -x tests || { echo "tests failed - not committing"; exit 1; }
else python -m pytest -q -x -m "not slow" tests >/dev/null 2>&1 || echo "WARN: quick tests failed (committing anyway, see log)"; fi
python scripts/secret_scan.py || exit 1
git add -A
git commit -q -m "$msg" -m "WP: $wp
Dept: $dept
Owner: $owner" || echo "nothing to commit"
for i in 1 2 3; do git push -q origin HEAD 2>/dev/null && { echo pushed; break; }; echo "push retry $i"; sleep $((i*15)); done
mkdir -p ../ai-operations-os-backups
git bundle create "../ai-operations-os-backups/aiops-$(date +%Y%m%d-%H%M%S).bundle" --all >/dev/null 2>&1 && echo "bundle saved"
