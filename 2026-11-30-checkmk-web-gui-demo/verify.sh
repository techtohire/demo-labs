#!/usr/bin/env bash
set -euo pipefail

# Verify official Checkmk Community container, version, permissions, and loopback-only listeners.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== 1. Container status and official image ==="
sudo docker ps --filter "name=^/monitoring$" --format "table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}"

echo "=== 2. Checkmk version inside container ==="
sudo docker exec monitoring omd version

echo "=== 3. Verify loopback-only listeners (127.0.0.1 only, no 0.0.0.0 or [::]) ==="
LISTENERS="$(ss -tlnp | grep -E ':(8080|8000)\b' || true)"
echo "$LISTENERS"

LOCAL_ADDRS="$(echo "$LISTENERS" | awk '{print $4}')"
if echo "$LOCAL_ADDRS" | grep -qE '^0\.0\.0\.0:|^\[::\]:|^\*:'; then
  echo "FAIL: Detected non-loopback listener on port 8080 or 8000!" >&2
  exit 1
fi

if ! echo "$LOCAL_ADDRS" | grep -q '^127\.0\.0\.1:8080$'; then
  echo "FAIL: Expected 127.0.0.1:8080 listener not found!" >&2
  exit 1
fi
echo "PASS: Local listeners are bound strictly to 127.0.0.1."

echo "=== 4. Verify .env file permissions (must be 600) ==="
PERM="$(stat -c '%a' .env)"
echo ".env mode: $PERM"
if [ "$PERM" != "600" ]; then
  echo "FAIL: .env permissions are $PERM, expected 600." >&2
  exit 1
fi

echo "=== 5. Verify Checkmk login endpoint on loopback ==="
HTTP_CODE="$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/cmk/check_mk/login.py)"
echo "GET http://127.0.0.1:8080/cmk/check_mk/login.py -> HTTP $HTTP_CODE"
if [ "$HTTP_CODE" != "200" ]; then
  echo "FAIL: Expected HTTP 200 from Checkmk login page." >&2
  exit 1
fi

echo "ALL CHECKS PASSED."
