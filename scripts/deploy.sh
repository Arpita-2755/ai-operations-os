#!/usr/bin/env bash
# Manual deploy (CI does the same in .github/workflows/deploy.yml): migrate -> API -> web -> verify.
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/env.sh
python scripts/neon_ws_bridge.py >/dev/null 2>&1 &
BRIDGE=$!
sleep 2
(cd apps/api && DATABASE_URL="$DATABASE_URL_LOCAL" python -m alembic upgrade head)
kill "$BRIDGE" 2>/dev/null || true
python scripts/deploy/build_api_bundle.py
python scripts/deploy/vercel_setup.py ensure aiops-api none .deploy/api
(cd .deploy/api && vercel deploy --prod --yes --token "$VERCEL_TOKEN" >/dev/null)
python scripts/deploy/vercel_setup.py ensure aiops-web nextjs apps/web
(cd apps/web && vercel deploy --prod --yes --token "$VERCEL_TOKEN" >/dev/null)
bash scripts/verify_deploy.sh
