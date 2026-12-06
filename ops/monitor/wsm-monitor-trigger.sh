#!/bin/sh
# Lanza el workflow «Monitor producción» con workflow_dispatch. Lo ejecuta el timer
# wsm-monitor.timer cada 5 minutos, porque el cron de GitHub no se dispara en el fork.
# El token es de grano fino, limitado a este repositorio y al permiso Actions: read and write,
# y se lee de un fichero que solo puede leer el usuario del servicio.
set -eu
REPO="${WSM_REPO:-irigoyen161817/WorkSpaceManager}"
TOKEN=$(cat "${WSM_TOKEN_FILE:-/etc/wsm-monitor/token}")
code=$(curl -s -o /dev/null -w '%{http_code}' -X POST \
  -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.github+json" \
  "https://api.github.com/repos/$REPO/actions/workflows/monitor.yml/dispatches" \
  -d '{"ref":"master"}')
echo "workflow_dispatch de monitor.yml: HTTP $code"
[ "$code" = "204" ]
