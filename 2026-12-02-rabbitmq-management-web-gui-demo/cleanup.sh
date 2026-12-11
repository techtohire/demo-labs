#!/usr/bin/env bash
# Safe lab cleanup: stop RabbitMQ services on the VM without deleting
# the virtual machine or removing packages.

set -euo pipefail

echo "Stopping rabbitmq-server service (VM and files are preserved)..."
sudo systemctl stop rabbitmq-server || true
sudo systemctl is-active rabbitmq-server || echo "rabbitmq-server is stopped."
echo "Cleanup complete. Stop the VM from your hypervisor when finished; do not delete VM files."
