#!/usr/bin/env bash
# Smoke test del despliegue: espera a que /health responda 200 en cada servicio.
# Uso: scripts/smoke.sh http://localhost:5001 http://localhost:5002 ...
set -uo pipefail
TIMEOUT=${SMOKE_TIMEOUT:-180}
status=0
for url in "$@"; do
  deadline=$((SECONDS + TIMEOUT)); ok=false
  while [ $SECONDS -lt $deadline ]; do
    code=$(curl -s -o /dev/null -w '%{http_code}' "$url/health" || true)
    if [ "$code" = "200" ]; then ok=true; break; fi
    sleep 5
  done
  if $ok; then echo "OK   $url/health"; else echo "FAIL $url/health (último código: ${code:-n/a})"; status=1; fi
done
exit $status
