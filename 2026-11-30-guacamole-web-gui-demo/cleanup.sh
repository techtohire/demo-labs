#!/usr/bin/env bash
set -euo pipefail

# Stop Apache Guacamole lab services without deleting the VM or VHDX.
LAB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$LAB_DIR"

echo "[1/2] Stopping Apache Guacamole containers..."
sudo docker compose stop

echo "[2/2] Confirming ports 8080 and 4822 are no longer listening..."
if sudo ss -tlnp | grep -qE ':(8080|4822)\b'; then
  echo "WARNING: Port 8080 or 4822 is still listening!" >&2
  sudo ss -tlnp | grep -E ':(8080|4822)\b'
  exit 1
fi

echo "PASS: Guacamole services stopped. Ports 8080 and 4822 are closed."
echo "Next (on Hyper-V host): Stop-VM -Name guacamole-gui-demo-vm"
