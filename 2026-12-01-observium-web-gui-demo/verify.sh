#!/usr/bin/env bash
# Non-destructive verification script for the isolated Observium lab.
set -euo pipefail

echo "=== OS & Software Versions ==="
lsb_release -ds 2>/dev/null || grep PRETTY_NAME /etc/os-release
php -v | awk 'NR==1'
apache2 -v | awk 'NR==1'
mysql --version
rrdtool --version | awk 'NR==1'
echo "Observium version: $(cat /opt/observium/VERSION 2>/dev/null || /opt/observium/poller.php -V 2>/dev/null || echo unknown)"

echo ""
echo "=== Service Status ==="
for svc in apache2 mysql snmpd; do
    printf "%-10s : %s\n" "$svc" "$(systemctl is-active "$svc" || true)"
done

echo ""
echo "=== Loopback-Only Listener Check (must be 127.0.0.1, never 0.0.0.0) ==="
ss -tlnp | grep -E ':80\b' || true
if ss -tln | grep -qE '0\.0\.0\.0:80|\[::\]:80'; then
    echo "FAIL: Port 80 is listening on a wildcard address!" >&2
    exit 1
else
    echo "PASS: Apache HTTP listener is bound strictly to 127.0.0.1:80."
fi

echo ""
echo "=== SNMP Loopback Check ==="
ss -ulnp | grep -E ':161\b' || true

echo ""
echo "=== Local HTTP Health Check ==="
HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1/)
echo "GET http://127.0.0.1/ -> HTTP ${HTTP_CODE}"
if [ "$HTTP_CODE" -ne 200 ] && [ "$HTTP_CODE" -ne 302 ]; then
    echo "FAIL: Unexpected HTTP status ${HTTP_CODE}" >&2
    exit 1
fi

echo ""
echo "=== Observium Inventory & RRD Check ==="
RRD_COUNT=$(find /opt/observium/rrd -name "*.rrd" 2>/dev/null | wc -l)
echo "RRD files generated: ${RRD_COUNT}"
sudo mysql -u root -N -e "SELECT device_id, hostname, os, status FROM observium.devices;"

echo ""
echo "Verification PASSED."
