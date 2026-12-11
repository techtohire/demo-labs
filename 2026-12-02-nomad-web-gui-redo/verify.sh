#!/usr/bin/env bash
# Non-destructive verification of the isolated loopback Nomad lab.
set -euo pipefail

echo "=== 1. Nomad Version ==="
nomad version

echo "=== 2. Systemd Service Status ==="
systemctl is-active nomad

echo "=== 3. Loopback-Only Listener Check (127.0.0.1:4646/4647/4648) ==="
sudo ss -tlnp | grep -E ":(4646|4647|4648)\b"
if sudo ss -tlnp | grep -E ":(4646|4647|4648)\b" | grep -v "127\.0\.0\.1"; then
  echo "ERROR: Nomad is listening on a non-loopback address!"
  exit 1
fi
echo "OK: All Nomad listeners are strictly bound to 127.0.0.1."

echo "=== 4. Cluster Members & Client Pool ==="
nomad server members
nomad node status

echo "=== 5. Web UI HTTP Check (127.0.0.1:4646/ui/) ==="
HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:4646/ui/)
echo "GET http://127.0.0.1:4646/ui/ -> HTTP ${HTTP_CODE}"
test "${HTTP_CODE}" = "200"

echo "=== 6. Job Status Summary ==="
nomad job status || true
echo "VERIFICATION PASSED."
