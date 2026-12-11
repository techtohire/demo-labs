#!/usr/bin/env bash
# Stop OpenWISP services cleanly without deleting data or the VM
set -euo pipefail

echo "Stopping OpenWISP supervisor services..."
sudo supervisorctl stop all

echo "Stopping Nginx, InfluxDB, and Redis..."
sudo systemctl stop nginx influxdb redis-server

echo ""
echo "Supervisor status after stop:"
sudo supervisorctl status || true

echo ""
echo "All OpenWISP services stopped cleanly. VM disk and data are preserved."
echo "From the Windows host, stop the VM without deleting it:"
echo "  Stop-VM -Name openwisp-web-gui-demo-vm"
