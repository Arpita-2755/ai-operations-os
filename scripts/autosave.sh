#!/usr/bin/env bash
# Background autosave: every 10 minutes -> secret scan, git add -A, commit pending changes, push.
# Start: nohup scripts/autosave.sh >/dev/null 2>&1 &   (pid written to .autosave.pid, log to .autosave.log)
cd "$(dirname "$0")/.." || exit 1
source scripts/env.sh >/dev/null 2>&1
echo $$ > .autosave.pid
while true; do
  sleep "${AUTOSAVE_INTERVAL:-600}"
  ts="$(date -Iseconds)"
  if [ -n "$(git status --porcelain)" ]; then
    if python scripts/secret_scan.py >/dev/null 2>&1; then
      git add -A && git commit -q --no-verify -m "chore(autosave): $ts" -m "WP: WP-000
Dept: lead
Owner: Arpita Mishra" && echo "$ts committed" >> .autosave.log
    else
      echo "$ts secret scan FAILED - autosave skipped" >> .autosave.log
    fi
  fi
  for i in 1 2 3; do git push -q origin HEAD 2>>.autosave.log && break; sleep $((i*20)); done
done
