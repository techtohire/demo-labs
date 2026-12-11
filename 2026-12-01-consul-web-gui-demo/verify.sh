#!/usr/bin/env bash
set -euo pipefail

# Non-destructive verification script for the loopback-only Consul lab
LAB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="${LAB_DIR}/.env"

if [ -f "${ENV_FILE}" ]; then
  set -a
  # shellcheck disable=SC1090
  source "${ENV_FILE}"
  set +a
fi

echo "=== 1. Consul Binary Version ==="
consul version

echo ""
echo "=== 2. Systemd Service Status ==="
systemctl is-active consul

echo ""
echo "=== 3. Loopback-Only Listener Check (ss -tulpn) ==="
sudo ss -tulpn | grep -E 'consul|:8500|:8600|:8300|:8301|:8302' || true

echo ""
echo "=== 4. Cluster Leader & Members ==="
curl -fsS http://127.0.0.1:8500/v1/status/leader && echo ""
consul members

echo ""
echo "=== 5. Registered Services (Catalog) ==="
consul catalog services

echo ""
echo "=== 6. Consul DNS Interface on 127.0.0.1:8600 ==="
dig @127.0.0.1 -p 8600 consul.service.consul +short
dig @127.0.0.1 -p 8600 consul.service.consul SRV +short

echo ""
echo "=== 7. Consul Web UI Reachability (Loopback Only) ==="
HTTP_CODE="$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8500/ui/)"
echo "GET http://127.0.0.1:8500/ui/ -> HTTP ${HTTP_CODE}"

echo ""
echo "All verification checks completed."
