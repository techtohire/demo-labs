#!/usr/bin/env bash
# Stop HashiCorp Boundary and PostgreSQL services cleanly without deleting VM files or data.
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Run as root (sudo ./cleanup.sh)." >&2
  exit 1
fi

echo "Stopping HashiCorp Boundary service..."
systemctl stop boundary || true
systemctl disable boundary >/dev/null 2>&1 || true

echo "Stopping PostgreSQL service..."
systemctl stop postgresql || true

echo "Service states after cleanup:"
echo "  boundary   : $(systemctl is-active boundary || true)"
echo "  postgresql : $(systemctl is-active postgresql || true)"
echo "Cleanup complete. Lab VM and configuration files were preserved."
