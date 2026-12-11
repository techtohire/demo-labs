#!/usr/bin/env bash
# Verify HashiCorp Vault service, loopback-only bind, UI reachability, and seal status.
set -euo pipefail

export VAULT_ADDR="${VAULT_ADDR:-http://127.0.0.1:8200}"

echo "=== 1. Vault Version ==="
vault version

echo ""
echo "=== 2. Systemd Service Status ==="
systemctl is-active vault.service

echo ""
echo "=== 3. Loopback-Only Listener Check (ss -tlnp) ==="
ss -tlnp | grep -E ':8200|:8201' || true

echo ""
echo "=== 4. Vault Seal & Initialization Status ==="
vault status || true

echo ""
echo "=== 5. Vault Web UI HTTP Reachability (Loopback) ==="
HTTP_CODE="$(curl -sI -o /dev/null -w '%{http_code}' "${VAULT_ADDR}/ui/")"
echo "HEAD ${VAULT_ADDR}/ui/ -> HTTP ${HTTP_CODE}"

echo ""
echo "=== 6. Lab Secret File Permissions Check ==="
INIT_FILE="${VAULT_INIT_FILE:-$HOME/.vault-lab/vault-init.json}"
if [[ -f "${INIT_FILE}" ]]; then
  stat -c '%a %U:%G %n' "${INIT_FILE}"
else
  echo "Init file not present at ${INIT_FILE}"
fi
