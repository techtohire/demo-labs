#!/usr/bin/env bash
# Safe CLI walkthrough for RabbitMQ Management lab.
# Read-only inspection commands run by default.
# Every optional create-resource step is gated behind EXECUTE=1 (default EXECUTE=0).

set -euo pipefail

EXECUTE="${EXECUTE:-0}"
LAB_VHOST="${RABBITMQ_LAB_VHOST:-netops-lab}"

echo "=== Read-Only Inspection (always safe) ==="
sudo rabbitmqctl status | awk 'NR<=30 {print}'
sudo rabbitmq-plugins list -e
sudo rabbitmq-diagnostics -s listeners
sudo rabbitmqctl list_vhosts
sudo rabbitmqctl list_users

echo ""
echo "=== Optional Create-Resource Steps (EXECUTE=${EXECUTE}) ==="
if [[ "${EXECUTE}" != "1" ]]; then
  echo "Dry-run mode (EXECUTE=0). To create the sample virtual host and topology, re-run with:"
  echo "  EXECUTE=1 ./cli-walkthrough.sh"
  echo "Planned commands:"
  echo "  sudo rabbitmqctl add_vhost ${LAB_VHOST}"
  echo "  sudo rabbitmqctl set_permissions -p ${LAB_VHOST} guest '.*' '.*' '.*'"
  exit 0
fi

echo "Creating sample virtual host: ${LAB_VHOST}"
sudo rabbitmqctl add_vhost "${LAB_VHOST}" || true
sudo rabbitmqctl set_permissions -p "${LAB_VHOST}" guest ".*" ".*" ".*"
sudo rabbitmqctl list_vhosts
echo "Optional create-resource steps completed."
