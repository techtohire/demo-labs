#!/usr/bin/env bash
# Non-destructive cleanup: stops Observium lab services without deleting the VM, disks, or data.
set -euo pipefail

echo "Stopping Observium lab services (non-destructive; VM and disks remain intact)..."

if [ -f /etc/cron.d/observium ]; then
    sudo mv /etc/cron.d/observium /etc/cron.d/observium.disabled
    echo "Disabled /etc/cron.d/observium -> /etc/cron.d/observium.disabled"
fi

for svc in apache2 snmpd mysql; do
    if systemctl is-active --quiet "$svc"; then
        sudo systemctl stop "$svc"
        echo "Stopped $svc"
    else
        echo "$svc is already stopped"
    fi
done

echo ""
echo "=== Post-Cleanup Service Status ==="
for svc in apache2 snmpd mysql; do
    printf "%-10s : %s\n" "$svc" "$(systemctl is-active "$svc" || true)"
done

echo ""
echo "=== Port 80 Listener Check ==="
if ss -tln | grep -qE ':80\b'; then
    echo "WARNING: Port 80 still listening"
else
    echo "PASS: No listener on port 80."
fi

echo "Cleanup complete. Stop the Hyper-V VM from the host with: Stop-VM -Name observium-web-gui-demo-vm"
