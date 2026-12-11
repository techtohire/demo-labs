#!/usr/bin/env bash
set -euo pipefail

# Non-destructive cleanup script:
# Stops demo jobs and stops the Nomad service inside the VM.
# Does NOT delete the VM, its VHDX disks, or lab configuration files.

SECRETS_FILE="${HOME}/.nomad-lab.env"

if [ -f "${SECRETS_FILE}" ]; then
  set -a
  # shellcheck disable=SC1090
  source "${SECRETS_FILE}"
  set +a
else
  export NOMAD_ADDR="http://127.0.0.1:4646"
fi

echo "[1/3] Stopping demo Nomad jobs (if running)..."
if systemctl is-active --quiet nomad; then
  for job in net-probe-service config-audit-batch; do
    if nomad job status "${job}" >/dev/null 2>&1; then
      nomad job stop -purge "${job}" || true
    fi
  done
fi

echo "[2/3] Stopping nomad.service..."
sudo systemctl stop nomad || true

echo "[3/3] Verifying port 4646 is no longer listening..."
if ss -tlnp | grep -E ':4646\b'; then
  echo "WARNING: Port 4646 is still listening."
else
  echo "Confirmed: nomad.service stopped and port 4646 is closed."
fi

echo "Cleanup complete. VM and disks remain intact."
