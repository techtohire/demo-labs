#!/usr/bin/env bash
set -euo pipefail

NTOPNG_BIND_ADDR="${NTOPNG_BIND_ADDR:-127.0.0.1}"
NTOPNG_HTTP_PORT="${NTOPNG_HTTP_PORT:-3000}"
NTOPNG_INTERFACE="${NTOPNG_INTERFACE:-veth-lab0}"

PASS=0
FAIL=0

check() {
  local label="$1"
  shift
  if "$@" >/dev/null 2>&1; then
    echo "[PASS] ${label}"
    PASS=$((PASS + 1))
  else
    echo "[FAIL] ${label}"
    FAIL=$((FAIL + 1))
  fi
}

echo "=== ntopng Loopback Lab Verification ==="
check "redis-server service is active" systemctl is-active --quiet redis-server
check "ntopng service is active" systemctl is-active --quiet ntopng
check "ntopng config enforces --community=" grep -q "^--community=" /etc/ntopng/ntopng.conf
check "ntopng config binds loopback ${NTOPNG_BIND_ADDR}:${NTOPNG_HTTP_PORT}" grep -q "^--http-port=${NTOPNG_BIND_ADDR}:${NTOPNG_HTTP_PORT}" /etc/ntopng/ntopng.conf
check "TCP socket listening on ${NTOPNG_BIND_ADDR}:${NTOPNG_HTTP_PORT}" bash -c "ss -tln | grep -q '${NTOPNG_BIND_ADDR}:${NTOPNG_HTTP_PORT}'"
check "No wildcard 0.0.0.0:${NTOPNG_HTTP_PORT} listener" bash -c "! ss -tln | grep -q '0\.0\.0\.0:${NTOPNG_HTTP_PORT}'"
check "No wildcard 0.0.0.0:3001 HTTPS listener" bash -c "! ss -tln | grep -q '0\.0\.0\.0:3001'"
check "HTTP endpoint responds on http://${NTOPNG_BIND_ADDR}:${NTOPNG_HTTP_PORT}/" bash -c "curl -sS -o /dev/null -w '%{http_code}' http://${NTOPNG_BIND_ADDR}:${NTOPNG_HTTP_PORT}/ | grep -qE '^(200|302)$'"
check "Isolated lab interface ${NTOPNG_INTERFACE} is UP" bash -c "ip link show ${NTOPNG_INTERFACE} | grep -q 'UP'"

echo ""
echo "Listening sockets for ntopng:"
ss -tlnp | grep -E "ntopng|:${NTOPNG_HTTP_PORT}|:3001" || true
echo ""
echo "Summary: ${PASS} passed, ${FAIL} failed"
[[ "${FAIL}" -eq 0 ]]
