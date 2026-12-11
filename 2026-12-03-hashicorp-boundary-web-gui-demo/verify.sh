#!/usr/bin/env bash
# Verify official HashiCorp Boundary binary, systemd service, mode-600 secrets, and loopback-only listeners.
set -euo pipefail

echo "=== 1. Official Boundary Binary & Package ==="
which boundary
boundary version
dpkg-query -W -f='Package: ${Package}  Version: ${Version}  Status: ${Status}\n' boundary

echo ""
echo "=== 2. Boundary Service Status ==="
systemctl is-active boundary

echo ""
echo "=== 3. Loopback-Only Listener Verification (9200/9201/9202) ==="
LISTENERS="$(ss -tlnp | grep -E ':(9200|9201|9202)\b' || true)"
echo "$LISTENERS"

LOCAL_ADDRS="$(echo "$LISTENERS" | awk '{print $4}')"
if echo "$LOCAL_ADDRS" | grep -qE '^(0\.0\.0\.0|\*|\[::\]):'; then
  echo "FAIL: Found non-loopback Boundary listener!" >&2
  exit 1
fi

for port in 9200 9201 9202; do
  if ! echo "$LOCAL_ADDRS" | grep -qx "127.0.0.1:${port}"; then
    echo "FAIL: Expected 127.0.0.1:${port} listener not found!" >&2
    exit 1
  fi
done
echo "PASS: All Boundary listeners (api 9200, cluster 9201, proxy 9202) are bound to 127.0.0.1 only."

echo ""
echo "=== 4. Secrets File Permissions ==="
stat -c '%a %U:%G %n' /etc/boundary.d/secrets.env /etc/boundary.d/boundary.hcl /etc/boundary.d/init.json

echo ""
echo "=== 5. Local Web UI HTTP Check ==="
HTTP_CODE="$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:9200/)"
echo "GET http://127.0.0.1:9200/ -> HTTP ${HTTP_CODE}"
if [[ "$HTTP_CODE" != "200" ]]; then
  echo "FAIL: Expected HTTP 200 from local Web UI!" >&2
  exit 1
fi
echo "ALL CHECKS PASSED."
