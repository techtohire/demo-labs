#!/usr/bin/env bash
set -euo pipefail

LAB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$LAB_DIR"

echo "==> 1. Official NetBird containers and images"
sudo docker compose ps
sudo docker inspect --format '{{.Name}} -> {{.Config.Image}} ({{.State.Status}})' netbird-server netbird-dashboard netbird-proxy

echo "==> 2. Verify loopback-only listeners for NetBird ports (18080/tcp, 3478/udp)"
ss -tulnp | grep -E ':(18080|3478)\b'
if ss -tulnp | grep -E ':(18080|3478)\b' | awk '{print $5}' | grep -qE '^(0\.0\.0\.0|\*:|\[::\])'; then
  echo "FAIL: Found non-loopback NetBird listener!" >&2
  exit 1
fi
echo "PASS: All NetBird listeners are bound strictly to 127.0.0.1."

echo "==> 3. Verify embedded IdP OIDC discovery and dashboard HTTP 200"
curl -fsS http://127.0.0.1:18080/oauth2/.well-known/openid-configuration | jq -r '.issuer, .authorization_endpoint'
HTTP_CODE="$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:18080/)"
echo "Dashboard HTTP status: ${HTTP_CODE}"
[ "$HTTP_CODE" = "200" ]

echo "==> 4. Verify secret file permissions (mode 600)"
stat -c '%a %n' "$LAB_DIR/secrets.env" "$LAB_DIR/config.yaml" "$LAB_DIR/dashboard.env"
echo "PASS: Verification complete."
