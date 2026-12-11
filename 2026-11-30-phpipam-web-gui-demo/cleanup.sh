#!/usr/bin/env bash
# Stop phpIPAM web and database services cleanly inside the VM.
# Does NOT delete the VM, its VHDX, or any lab data.
set -euo pipefail

echo "Stopping Apache2 and MariaDB services..."
sudo systemctl stop apache2 mariadb

echo ""
echo "=== Service Status ==="
systemctl is-active apache2 || true
systemctl is-active mariadb || true

echo ""
echo "=== Remaining listeners on ports 80 / 3306 ==="
ss -tlnp | grep -E ':(80|3306)\b' || echo "None (ports 80 and 3306 closed)."

echo ""
echo "Services stopped cleanly. You may now stop the VM from the host (do not delete the VM or VHDX)."
