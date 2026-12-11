#!/usr/bin/env bash
# Safe lab cleanup script: stops Graylog stack services inside the VM.
# Does NOT delete packages, configuration, or any Hyper-V VM disks (.vhdx).
set -euo pipefail

echo "=== Safe Graylog Lab Cleanup ==="
echo "Stopping Graylog server, Graylog Data Node, and MongoDB services..."

for svc in graylog-server graylog-datanode mongod; do
  if systemctl is-active --quiet "$svc"; then
    sudo systemctl stop "$svc"
    echo "  Stopped $svc"
  else
    echo "  Already stopped: $svc"
  fi
done

echo ""
echo "Services stopped cleanly. VM disks and data files were NOT deleted."
echo "On the Windows host, stop the SSH tunnel and shut down the VM safely with:"
echo "  Stop-VM -Name graylog-web-gui-demo-vm"
