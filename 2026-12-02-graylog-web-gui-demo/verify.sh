#!/usr/bin/env bash
# Verify Graylog Open single-node installation, loopback-only bindings, and health.
set -euo pipefail

ENV_FILE="${ENV_FILE:-$HOME/.graylog-lab.env}"
PASS=0
FAIL=0

check() {
  local label="$1"
  shift
  if "$@"; then
    echo "[PASS] $label"
    PASS=$((PASS + 1))
  else
    echo "[FAIL] $label"
    FAIL=$((FAIL + 1))
  fi
}

echo "=== Graylog Web GUI Lab Verification ==="
echo "Host: $(hostname -f) | UTC: $(date -u '+%Y-%m-%d %H:%M:%S UTC')"
echo ""

echo "--- Installed Official Packages ---"
dpkg-query -W -f='  ${Package}: ${Version}\n' mongodb-org graylog-datanode graylog-server
echo ""

check "mongod service is active" systemctl is-active --quiet mongod
check "graylog-datanode service is active" systemctl is-active --quiet graylog-datanode
check "graylog-server service is active" systemctl is-active --quiet graylog-server

check "vm.max_map_count >= 262144" bash -c '[ "$(cat /proc/sys/vm/max_map_count)" -ge 262144 ]'

check "server.conf http_bind_address is strictly 127.0.0.1:9000" \
  sudo grep -Eq '^http_bind_address\s*=\s*127\.0\.0\.1:9000\s*$' /etc/graylog/server/server.conf

check "Graylog port 9000 is listening on loopback only (not 0.0.0.0)" \
  bash -c 'sudo ss -tlnp | grep -E "(127\.0\.0\.1|\[::ffff:127\.0\.0\.1\]):9000" >/dev/null && ! sudo ss -tlnp | grep -E "(0\.0\.0\.0|\*|\[::\]):9000" >/dev/null'

check "MongoDB port 27017 is listening on loopback only" \
  bash -c 'sudo ss -tlnp | grep -E "127\.0\.0\.1:27017" >/dev/null && ! sudo ss -tlnp | grep -E "0\.0\.0\.0:27017" >/dev/null'

check "Graylog HTTP /api/system/lbstatus returns ALIVE on 127.0.0.1:9000" \
  bash -c 'curl -fsS http://127.0.0.1:9000/api/system/lbstatus | grep -q "ALIVE"'

if [ -f "$ENV_FILE" ]; then
  check "Credentials env file has mode 600" \
    bash -c "[ \"\$(stat -c '%a' '$ENV_FILE')\" = '600' ]"
fi

echo ""
echo "--- Loopback Listeners ---"
sudo ss -tulpn | grep -E '127\.0\.0\.1:(9000|27017|1514)|\[::ffff:127\.0\.0\.1\]:(9000|1514)' || true
echo ""
echo "Summary: ${PASS} passed, ${FAIL} failed."
[ "$FAIL" -eq 0 ]
