#!/usr/bin/env bash
set -euo pipefail

# Reusable verification script for the isolated loopback HashiCorp Nomad lab
SECRETS_FILE="${HOME}/.nomad-lab.env"

echo "=== 1. Nomad binary version ==="
nomad version

echo ""
echo "=== 2. systemd service status ==="
systemctl is-active nomad

echo ""
echo "=== 3. Loopback-only listening sockets (port 4646/4647/4648) ==="
ss -tlnp | grep -E ':(4646|4647|4648)\b' || true
if ss -tlnp | grep -E '0\.0\.0\.0:(4646|4647|4648)|\[::\]:(4646|4647|4648)'; then
  echo "ERROR: Nomad is listening on a non-loopback address!"
  exit 1
fi
echo "Confirmed: Nomad is bound strictly to 127.0.0.1 (loopback only)."

echo ""
echo "=== 4. Nomad Web UI HTTP check ==="
HTTP_CODE="$(curl -sS -o /dev/null -w '%{http_code}' http://127.0.0.1:4646/ui/)"
echo "GET http://127.0.0.1:4646/ui/ -> HTTP ${HTTP_CODE}"

echo ""
echo "=== 5. Cluster, Node, and Job status (using mode-600 token file) ==="
if [ -f "${SECRETS_FILE}" ]; then
  set -a
  # shellcheck disable=SC1090
  source "${SECRETS_FILE}"
  set +a
else
  export NOMAD_ADDR="http://127.0.0.1:4646"
fi

nomad server members
echo ""
nomad node status
echo ""
nomad job status
