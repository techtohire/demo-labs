#!/usr/bin/env bash
# Verify official OpenWISP packages, running services, and loopback-only listeners
set -euo pipefail

echo "=== 1. Official OpenWISP Python packages ==="
sudo /opt/openwisp2/env/bin/pip list | grep -iE "^(openwisp|django|netjson)"

echo ""
echo "=== 2. Supervisor managed services ==="
sudo supervisorctl status

echo ""
echo "=== 3. Active TCP listeners (checking loopback isolation) ==="
LISTENERS="$(sudo ss -tlpn)"
echo "${LISTENERS}"

echo ""
echo "=== 4. Loopback-only check (nginx, influxd, redis-server) ==="
NON_LOOPBACK="$(echo "${LISTENERS}" | grep -E 'nginx|influxd|redis-server' | grep -vE '127\.0\.0\.1:|\[::1\]:' || true)"
if [[ -n "${NON_LOOPBACK}" ]]; then
  echo "FAIL: Found non-loopback OpenWISP listener:"
  echo "${NON_LOOPBACK}"
  exit 1
else
  echo "PASS: All OpenWISP services (nginx, influxd, redis-server) are bound strictly to loopback."
fi

echo ""
echo "=== 5. Local HTTPS health check on 127.0.0.1:443 ==="
HTTP_CODE="$(curl -sk -o /dev/null -w '%{http_code}' https://127.0.0.1/admin/login/)"
echo "GET https://127.0.0.1/admin/login/ -> HTTP ${HTTP_CODE}"
if [[ "${HTTP_CODE}" != "200" ]]; then
  echo "FAIL: Expected HTTP 200 from https://127.0.0.1/admin/login/"
  exit 1
fi
echo "PASS: OpenWISP admin console is healthy on loopback."
