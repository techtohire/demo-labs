#!/usr/bin/env bash
set -euo pipefail

# Non-destructive cleanup: stops the Keycloak lab service and verifies port 8080 is closed.
# Leaves /opt/keycloak, lab data, and the VM + VHDX disks completely intact.

KC_HTTP_PORT="${KC_HTTP_PORT:-8080}"

echo "=== Stopping keycloak-lab.service (non-destructive) ==="
sudo systemctl stop keycloak-lab.service
sudo systemctl disable keycloak-lab.service >/dev/null 2>&1 || true

sleep 2
STATE="$(systemctl is-active keycloak-lab.service || true)"
echo "Service state: ${STATE}"

echo "=== Confirming port ${KC_HTTP_PORT} is closed ==="
if ss -tlnp | grep -q ":${KC_HTTP_PORT} "; then
  echo "WARN: Port ${KC_HTTP_PORT} is still listening." >&2
  exit 1
else
  echo "PASS: No process listening on port ${KC_HTTP_PORT}."
fi

echo "=== Cleanup complete (VM and disks left intact) ==="
