#!/usr/bin/env bash
# Verify ISC Stork + ISC Kea loopback-only isolation and active leases.
set -euo pipefail

echo "=== 1. Resolved package versions ==="
dpkg-query -W -f='${Package} ${Version}\n' isc-stork-server isc-stork-agent isc-kea-dhcp4 isc-kea-ctrl-agent isc-kea-hooks postgresql

echo "=== 2. Service status ==="
for svc in isc-stork-server isc-stork-agent isc-kea-dhcp4-server isc-kea-ctrl-agent postgresql; do
  printf "%-24s %s\n" "$svc" "$(systemctl is-active "$svc")"
done

echo "=== 3. Management TCP sockets (must be 127.0.0.1 / ::1 only) ==="
sudo ss -tlnp | grep -E "8080|8081|8000|5432"

echo "=== 4. DHCPv4 UDP/67 sockets (must be isolated veth-srv RFC 5737 IPs only) ==="
sudo ss -ulnp | grep -E ":67 "

echo "=== 5. Stork web UI HTTP check on 127.0.0.1:8080 ==="
curl -sI http://127.0.0.1:8080/ | head -n 5

echo "=== 6. Active Kea DHCPv4 leases via loopback Control Agent ==="
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"command":"lease4-get-all","service":["dhcp4"]}' \
  http://127.0.0.1:8000/ | jq '.[0].arguments.leases | map({ip: ."ip-address", hw: ."hw-address", subnet: ."subnet-id"})'
