#!/usr/bin/env bash
# Non-destructive cleanup: stop Icinga 2, Icinga DB, Redis, MariaDB, and Apache
# services cleanly without deleting any data, configuration, or VM disks.
set -euo pipefail

echo "Stopping Icinga Web and monitoring services (non-destructive)..."
for svc in apache2 icingadb icinga2 icingadb-redis mariadb; do
  if systemctl is-active --quiet "${svc}"; then
    sudo systemctl stop "${svc}"
    echo "  Stopped ${svc}"
  else
    echo "  Already stopped: ${svc}"
  fi
done

echo ""
echo "=== Service States After Non-Destructive Cleanup ==="
for svc in apache2 icingadb icinga2 icingadb-redis mariadb; do
  printf "  %-16s : %s\n" "${svc}" "$(systemctl is-active "${svc}" || true)"
done

echo ""
echo "=== Active Listening Sockets Check (ports 80, 3306, 5665, 6380) ==="
if sudo ss -tlnp | grep -E ':(80|3306|5665|6380)\b'; then
  echo "Warning: one or more ports still listening."
else
  echo "Confirmed: no Icinga or web listeners active. Configuration and databases preserved."
fi
