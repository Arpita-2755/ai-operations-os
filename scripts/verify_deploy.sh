#!/usr/bin/env bash
# Verify every link of the deployed chain: web -> API -> DB -> (documents/storage) -> LLM, plus auth and tenancy.
# Prints a PASS/FAIL table; exits 1 if any required check fails. Uses only the public SYNTHETIC demo login.
set -uo pipefail
API="${API_URL:-https://aiops-api-phi.vercel.app}"
WEB="${WEB_URL:-https://aiops-web-dun.vercel.app}"
EMAIL="${DEMO_EMAIL:-owner@demo.aiops-demo.com}"
PASS="${DEMO_PASSWORD:-Demo@2026!}"
fail=0
rows=()
check() { # name, required(1/0), command...
  local name="$1" req="$2"; shift 2
  local out
  if out=$("$@" 2>&1); then rows+=("PASS|$name|${out:0:70}"); else
    rows+=("$([ "$req" = 1 ] && echo FAIL || echo WARN)|$name|${out:0:70}"); [ "$req" = 1 ] && fail=1; fi
}
http_ok() { local c; c=$(curl -s -o /dev/null -m 60 -w "%{http_code}" "$1"); [ "$c" = "200" ] && echo "200" || { echo "HTTP $c"; return 1; }; }
json_get() { python -c "import sys,json;d=json.load(sys.stdin);print(eval('d'+sys.argv[1]))" "$1"; }

check "web: login page" 1 http_ok "$WEB/login"
check "api: /health" 1 http_ok "$API/health"
check "api->db: /ready database" 1 bash -c "curl -s -m 60 '$API/ready' | python -c \"import sys,json;d=json.load(sys.stdin);c=d['checks'];assert c['database']=='ok',c;print('migration',c['migration'],'pgvector',c['pgvector'],c['db_ms'],'ms')\""
TOKEN=$(curl -s -m 60 -X POST "$API/auth/login" -H 'Content-Type: application/json' \
  -d "{\"email\":\"$EMAIL\",\"password\":\"$PASS\"}" | python -c "import sys,json;print(json.load(sys.stdin).get('access_token',''))" 2>/dev/null)
check "auth: demo login" 1 bash -c "[ ${#TOKEN} -gt 50 ] && echo token-issued"
H="Authorization: Bearer $TOKEN"
check "tenancy: /auth/me demo tenant" 1 bash -c "curl -s -m 60 '$API/auth/me' -H '$H' | python -c \"import sys,json;d=json.load(sys.stdin);assert 'DEMO' in d['tenant_name'];print(d['tenant_name'][:40])\""
check "analytics: /analytics/kpis" 1 bash -c "curl -s -m 60 '$API/analytics/kpis' -H '$H' | python -c \"import sys,json;d=json.load(sys.stdin);print('products',d['products'],'as_of',d['as_of'])\""
check "cors: web origin allowed" 1 bash -c "curl -s -m 60 -D - -o /dev/null -X OPTIONS '$API/auth/login' -H 'Origin: $WEB' -H 'Access-Control-Request-Method: POST' | grep -qi 'access-control-allow-origin: $WEB' && echo ok"
check "cors: foreign origin blocked" 1 bash -c "! curl -s -m 60 -D - -o /dev/null -X OPTIONS '$API/auth/login' -H 'Origin: https://evil.example.com' -H 'Access-Control-Request-Method: POST' | grep -qi 'access-control-allow-origin' && echo blocked"
# Optional links (become required once the corresponding phase ships)
check "predictions: /forecasts/summary" 0 bash -c "c=\$(curl -s -o /dev/null -m 60 -w '%{http_code}' '$API/forecasts/summary' -H '$H'); [ \"\$c\" = 200 ] && echo 200 || { echo HTTP \$c; exit 1; }"
check "storage: /documents list" 0 bash -c "c=\$(curl -s -o /dev/null -m 60 -w '%{http_code}' '$API/documents' -H '$H'); [ \"\$c\" = 200 ] && echo 200 || { echo HTTP \$c; exit 1; }"
check "llm: /copilot/status" 0 bash -c "curl -s -m 60 '$API/copilot/status' -H '$H' | python -c \"import sys,json;d=json.load(sys.stdin);assert 'llm_available' in d,d;print(d['mode'],d['llm_available'])\""

printf "\n%-5s | %-32s | %s\n" "RESULT" "CHECK" "DETAIL"; printf -- "------+----------------------------------+----------------------------------------\n"
for r in "${rows[@]}"; do IFS='|' read -r a b c <<<"$r"; printf "%-5s | %-32s | %s\n" "$a" "$b" "$c"; done
exit $fail
