#!/usr/bin/env bash
set -euo pipefail

echo "=== Stopping AdGuard Home service (keeping VM and config intact) ==="
sudo /opt/AdGuardHome/AdGuardHome -s stop

echo ""
echo "=== Confirming service is stopped ==="
sudo /opt/AdGuardHome/AdGuardHome -s status || true

echo ""
echo "=== Confirming AdGuard Home ports (8080 and 127.0.0.1:53) are closed ==="
sudo ss -tulnp | grep -E 'AdGuard|8080|:53 ' || true
echo "Cleanup complete. Stop the VM from Hyper-V without deleting the VM or its VHDX."
