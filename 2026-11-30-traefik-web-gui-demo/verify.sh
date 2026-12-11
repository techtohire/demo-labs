#!/usr/bin/env bash
set -euo pipefail

# Verify loopback-only listeners, official Traefik version, dashboard auth, and sample routes
LAB_DIR="${LAB_DIR:-$HOME/traefik-lab}"
CREDS_FILE="$LAB_DIR/auth/lab-dashboard.env"

echo "=== 1. Official Traefik Binary Version ==="
sudo docker exec traefik traefik version

echo ""
echo "=== 2. Container Status ==="
cd "$LAB_DIR"
sudo docker compose ps --format "table {{.Name}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}"

echo ""
echo "=== 3. Loopback-Only Listener Check (must be 127.0.0.1 only) ==="
LISTENERS="$(ss -tlnH | grep -E ':(80|8080)\s' || true)"
echo "$LISTENERS"
if echo "$LISTENERS" | grep -qE '(0\.0\.0\.0|\[::\]|\*):(80|8080)\s'; then
  echo "FAIL: Non-loopback listener detected on port 80 or 8080!" >&2
  exit 1
fi
echo "PASS: Ports 80 and 8080 are bound exclusively to 127.0.0.1."

echo ""
echo "=== 4. Dashboard Auth Gate Check ==="
UNAUTH_CODE="$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/dashboard/)"
echo "Unauthenticated GET /dashboard/ -> HTTP $UNAUTH_CODE (expected 401)"
if [[ "$UNAUTH_CODE" != "401" ]]; then
  echo "FAIL: Dashboard did not require authentication!" >&2
  exit 1
fi

if [[ -f "$CREDS_FILE" ]]; then
  # shellcheck disable=SC1090
  source "$CREDS_FILE"
  AUTH_CODE="$(curl -s -o /dev/null -w '%{http_code}' -u "${TRAEFIK_DASH_USER}:${TRAEFIK_DASH_PASS}" http://127.0.0.1:8080/dashboard/)"
  echo "Authenticated GET /dashboard/ -> HTTP $AUTH_CODE (expected 200)"
  API_OVERVIEW="$(curl -s -u "${TRAEFIK_DASH_USER}:${TRAEFIK_DASH_PASS}" http://127.0.0.1:8080/api/overview)"
  echo "API Overview HTTP counts: $(echo "$API_OVERVIEW" | jq -c '.http')"
fi

echo ""
echo "=== 5. Live Loopback Route Check (whoami.lab.internal -> 2 replicas) ==="
for i in 1 2 3 4; do
  RESP="$(curl -s -i -H 'Host: whoami.lab.internal' http://127.0.0.1:80/)"
  HOST_LINE="$(echo "$RESP" | grep -E '^Hostname:' | tr -d '\r')"
  HDR_LINE="$(echo "$RESP" | grep -iE '^X-Lab-Proxy:' | tr -d '\r')"
  echo "  Request $i -> $HOST_LINE | $HDR_LINE"
done

echo ""
echo "=== 6. PathPrefix + StripPrefix Route Check (api.lab.internal/v1/status) ==="
curl -s -H 'Host: api.lab.internal' http://127.0.0.1:80/v1/status | grep -E '^(Hostname:|GET |X-Forwarded-Prefix:)'
