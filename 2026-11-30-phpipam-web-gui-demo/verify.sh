#!/usr/bin/env bash
# Verify loopback-only listeners, official phpIPAM source, and safe-lab posture.
set -euo pipefail

PHPIPAM_DIR="/var/www/phpipam"
PASS=0
FAIL=0

check() {
  local label="$1"
  shift
  if "$@"; then
    echo "[PASS] ${label}"
    PASS=$((PASS + 1))
  else
    echo "[FAIL] ${label}"
    FAIL=$((FAIL + 1))
  fi
}

echo "=== Listening TCP sockets (Apache2 & MariaDB) ==="
ss -tlnp | grep -E ':(80|3306)\b' || true
echo ""

check "Apache2 listens on 127.0.0.1:80" bash -c "ss -tln | grep -q '127\.0\.0\.1:80 '"
check "Apache2 does NOT listen on 0.0.0.0:80 or [::]:80" bash -c "! ss -tln | grep -qE '(0\.0\.0\.0:80 |\[::\]:80 |\*:80 )'"
check "MariaDB listens on 127.0.0.1:3306" bash -c "ss -tln | grep -q '127\.0\.0\.1:3306 '"
check "MariaDB does NOT listen on 0.0.0.0:3306 or [::]:3306" bash -c "! ss -tln | grep -qE '(0\.0\.0\.0:3306 |\[::\]:3306 |\*:3306 )'"
check "Official phpIPAM GitHub remote configured" bash -c "git -c safe.directory='${PHPIPAM_DIR}' -C '${PHPIPAM_DIR}' remote get-url origin | grep -qi 'github.com/phpipam/phpipam'"
check "HTTP loopback endpoint responds (200/302)" bash -c "curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1/ | grep -qE '^(200|301|302)$'"
check "No phpIPAM network-scanning cron jobs enabled" bash -c "! grep -Rqs 'pingCheck\|discoveryCheck' /etc/cron* /var/spool/cron/ 2>/dev/null"

echo ""
echo "=== Resolved Versions ==="
echo "phpIPAM git tag : $(git -c safe.directory="${PHPIPAM_DIR}" -C "${PHPIPAM_DIR}" describe --tags --always 2>/dev/null || echo unknown)"
echo "PHP version     : $(php -v | head -n1)"
echo "Apache version  : $(apache2 -v | head -n1)"
echo "MariaDB version : $(mariadb --version)"
echo ""
echo "Summary: ${PASS} passed, ${FAIL} failed."
exit "${FAIL}"
