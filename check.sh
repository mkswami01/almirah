#!/bin/bash
# Runs every test, with made-up data only.
set -uo pipefail
cd "$(dirname "$0")/app"
OUT="$(mktemp)"; trap 'rm -f "$OUT"' EXIT; bad=0
for f in test_*.py ../demo/test_demo.py; do
  if uv run -q --no-project --python 3.12 --with-requirements ../requirements.txt --with httpx python -B -W ignore "$f" > "$OUT" 2>&1; then echo "ok   $f"; else echo "BAD  $f"; tail -6 "$OUT"; bad=1; fi
done
if [ -d link/node_modules ]; then
  for f in link/test_*.mjs; do if node --no-warnings "$f" > "$OUT" 2>&1; then echo "ok   $f"; else echo "BAD  $f"; tail -6 "$OUT"; bad=1; fi; done
else echo "skip link tests (run npm ci --ignore-scripts --omit=optional in app/link)"; fi
exit $bad
