#!/usr/bin/env bash
set -euo pipefail

echo "=== 1. Official npm package check ==="
PKG="/opt/meshcentral/node_modules/meshcentral/package.json"
if [[ ! -f "$PKG" ]]; then
  echo "FAIL: official meshcentral npm package not found at $PKG" >&2
  exit 1
fi
MC_NAME="$(jq -r '.name' "$PKG")"
MC_VER="$(jq -r '.version' "$PKG")"
echo "PASS: package=${MC_NAME} version=${MC_VER} (Node $(node -v), npm $(npm -v))"

echo "=== 2. Systemd service check ==="
sudo systemctl is-active --quiet meshcentral.service
echo "PASS: meshcentral.service is active (running)"

echo "=== 3. Loopback-only listener verification ==="
SOCKETS="$(sudo ss -tulpn | grep -E 'users:\(\("node"' || true)"
echo "$SOCKETS"

if ! echo "$SOCKETS" | grep -q '127\.0\.0\.1:80\b'; then
  echo "FAIL: 127.0.0.1:80 HTTP redirect listener not found" >&2
  exit 1
fi
if ! echo "$SOCKETS" | grep -q '127\.0\.0\.1:443\b'; then
  echo "FAIL: 127.0.0.1:443 HTTPS listener not found" >&2
  exit 1
fi
if echo "$SOCKETS" | awk '{print $1, $5}' | grep -Eq '^udp | 0\.0\.0\.0:| \[::\]:| \*:'; then
  echo "FAIL: non-loopback or UDP multicast listener detected for node!" >&2
  exit 1
fi
echo "PASS: MeshCentral listens strictly on 127.0.0.1:80 and 127.0.0.1:443 (zero 0.0.0.0 or UDP multicast sockets)"

echo "=== 4. HTTP -> HTTPS redirect and HTTPS response check ==="
HTTP_CODE="$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1/)"
HTTPS_CODE="$(curl -sk -o /dev/null -w '%{http_code}' https://127.0.0.1/)"
echo "HTTP  http://127.0.0.1/  -> status ${HTTP_CODE} (expected 301/302 redirect)"
echo "HTTPS https://127.0.0.1/ -> status ${HTTPS_CODE} (expected 200 OK with self-signed cert)"
if [[ "$HTTP_CODE" != "301" && "$HTTP_CODE" != "302" ]]; then
  echo "FAIL: unexpected HTTP redirect status ${HTTP_CODE}" >&2
  exit 1
fi
if [[ "$HTTPS_CODE" != "200" ]]; then
  echo "FAIL: unexpected HTTPS status ${HTTPS_CODE}" >&2
  exit 1
fi
echo "ALL CHECKS PASSED."
