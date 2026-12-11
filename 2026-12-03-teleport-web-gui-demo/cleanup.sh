#!/usr/bin/env bash
set -euo pipefail

# Cleanly stop Teleport services on the isolated lab VM without deleting the VM or lab files.

echo "=== Stopping teleport.service ==="
if systemctl is-active --quiet teleport; then
  sudo systemctl stop teleport
  echo "teleport.service stopped."
else
  echo "teleport.service is already stopped."
fi

echo "=== Verifying no Teleport listeners remain ==="
if sudo ss -tlnp | grep -q teleport; then
  echo "WARNING: Teleport sockets are still listening."
  sudo ss -tlnp | grep teleport
  exit 1
else
  echo "PASS: Zero active Teleport listeners."
fi

echo "=== Service cleanup complete (VM and lab files preserved). ==="
