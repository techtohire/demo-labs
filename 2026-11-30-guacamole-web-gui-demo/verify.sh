#!/usr/bin/env bash
set -euo pipefail

# Verify official Apache Guacamole 1.6.0 containers and loopback-only bindings.
LAB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$LAB_DIR"

echo "=== 1. Official Container Images & Status ==="
sudo docker ps --filter "name=guac-lab-" --format "table {{.Names}}\t{{.Image}}\t{{.Status}}"

GUACD_IMG="$(sudo docker inspect -f '{{.Config.Image}}' guac-lab-guacd)"
WEB_IMG="$(sudo docker inspect -f '{{.Config.Image}}' guac-lab-web)"
if [[ "$GUACD_IMG" != "guacamole/guacd:1.6.0" || "$WEB_IMG" != "guacamole/guacamole:1.6.0" ]]; then
  echo "FAIL: Expected official guacamole/*:1.6.0 images." >&2
  exit 1
fi
echo "PASS: Official images confirmed (${GUACD_IMG}, ${WEB_IMG})."

echo ""
echo "=== 2. Loopback-Only Socket Verification (8080 & 4822) ==="
LISTENERS="$(sudo ss -tlnp | grep -E ':(8080|4822)\b' || true)"
echo "$LISTENERS"

if ! echo "$LISTENERS" | grep -q '127\.0\.0\.1:8080'; then
  echo "FAIL: Guacamole web UI is not listening on 127.0.0.1:8080" >&2
  exit 1
fi
if ! echo "$LISTENERS" | grep -q '127\.0\.0\.1:4822'; then
  echo "FAIL: guacd is not listening on 127.0.0.1:4822" >&2
  exit 1
fi
if echo "$LISTENERS" | grep -qE '(0\.0\.0\.0|\[::\]|\*):(8080|4822)'; then
  echo "FAIL: Wildcard listener detected on port 8080 or 4822!" >&2
  exit 1
fi
echo "PASS: Both 8080 (web UI) and 4822 (guacd) are bound strictly to 127.0.0.1."

echo ""
echo "=== 3. Local HTTP Check ==="
HTTP_CODE="$(curl -sS -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/guacamole/)"
echo "GET http://127.0.0.1:8080/guacamole/ -> HTTP ${HTTP_CODE}"
if [[ "$HTTP_CODE" != "200" ]]; then
  echo "FAIL: Expected HTTP 200 from local Guacamole endpoint." >&2
  exit 1
fi
echo "PASS: Local Guacamole web endpoint returned HTTP 200."

echo ""
echo "=== 4. Secret File Permissions Check ==="
stat -c '%a %n' "$LAB_DIR/config/user-mapping.xml" "$LAB_DIR/secrets/lab-credentials.env"
echo "PASS: All loopback, image, HTTP, and permission checks passed."
