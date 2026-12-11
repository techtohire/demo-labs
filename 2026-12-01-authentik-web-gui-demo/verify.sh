#!/usr/bin/env bash
# Verify official authentik containers, images, health, and loopback-only listeners.
set -euo pipefail

INSTALL_DIR="${INSTALL_DIR:-/opt/authentik}"
cd "${INSTALL_DIR}"

echo "=== 1. Container Status & Official Images ==="
docker compose ps --format "table {{.Name}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}"

echo ""
echo "=== 2. Official Image Registry Check ==="
IMAGES=$(docker compose ps --format "{{.Image}}")
echo "${IMAGES}" | grep -q "ghcr.io/goauthentik/server" && echo "PASS: Official ghcr.io/goauthentik/server image verified" || { echo "FAIL: Official authentik image missing"; exit 1; }
echo "${IMAGES}" | grep -q "postgres:16-alpine" && echo "PASS: Official postgres:16-alpine image verified" || { echo "FAIL: Official postgres image missing"; exit 1; }

echo ""
echo "=== 3. Loopback-Only Listener Check (Ports 9000 / 9443) ==="
LISTENERS=$(ss -tlnp | grep -E ':(9000|9443)\b' || true)
echo "${LISTENERS}"
if echo "${LISTENERS}" | grep -qE '(0\.0\.0\.0|\*|\[::\]):(9000|9443)'; then
  echo "FAIL: authentik is listening on a non-loopback address!"
  exit 1
fi
if echo "${LISTENERS}" | grep -q "127.0.0.1:9000"; then
  echo "PASS: HTTP bound exclusively to 127.0.0.1:9000"
else
  echo "FAIL: 127.0.0.1:9000 not listening"
  exit 1
fi
if echo "${LISTENERS}" | grep -q "127.0.0.1:9443"; then
  echo "PASS: HTTPS bound exclusively to 127.0.0.1:9443"
else
  echo "FAIL: 127.0.0.1:9443 not listening"
  exit 1
fi

echo ""
echo "=== 4. Readiness & Health Endpoint Check ==="
READY_CODE=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:9000/-/health/ready/)
echo "GET http://127.0.0.1:9000/-/health/ready/ -> HTTP ${READY_CODE}"
if [ "${READY_CODE}" = "200" ] || [ "${READY_CODE}" = "204" ]; then
  echo "PASS: authentik readiness endpoint healthy"
else
  echo "FAIL: unexpected HTTP status ${READY_CODE}"
  exit 1
fi

echo ""
echo "ALL CHECKS PASSED."
