#!/usr/bin/env bash
set -euo pipefail

# Non-destructive cleanup: stops Webmin services without deleting the VM or its configuration.

echo "Stopping Webmin service (VM is NOT deleted)..."
if systemctl is-active --quiet webmin; then
  sudo systemctl stop webmin
  echo "Webmin service stopped."
else
  echo "Webmin service is already stopped."
fi

echo "Checking port 10000 listeners after stop:"
if sudo ss -tulnp | grep -q ':10000 '; then
  echo "WARNING: a process is still listening on port 10000:"
  sudo ss -tulnp | grep ':10000 '
else
  echo "PASS: no process is listening on port 10000."
fi

echo "Cleanup complete. To re-enable later: sudo systemctl start webmin"
