#!/usr/bin/env bash
set -euo pipefail

# Safe CLI walkthrough for the isolated Webmin Ubuntu 24.04 LTS lab.
# Every optional create-resource step defaults to EXECUTE=0 (read-only dry run).

EXECUTE="${EXECUTE:-0}"
WEBMIN_PORT="${WEBMIN_PORT:-10000}"

echo "=== Read-Only Host & Webmin Inspection ==="
lsb_release -ds
dpkg-query -W -f='Webmin package: ${Package} ${Version}\n' webmin
echo ""
echo "--- /etc/webmin/miniserv.conf (bind, port, allow, ipv6, ssl) ---"
sudo grep -E '^(port|bind|ipv6|allow|ssl|preroot)=' /etc/webmin/miniserv.conf || true

echo ""
echo "--- Listening sockets on port ${WEBMIN_PORT} ---"
sudo ss -tulnp | grep ":${WEBMIN_PORT} " || true

echo ""
echo "--- Network interfaces (ip -4 -br addr) ---"
ip -4 -br addr

echo ""
echo "--- nftables ruleset summary ---"
sudo nft list tables || true

echo ""
echo "--- OpenSSH forwarding settings ---"
sudo sshd -T | grep -E '^(port|allowtcpforwarding|gatewayports|passwordauthentication) ' || true

echo ""
echo "--- Recent Webmin journal entries ---"
sudo journalctl -n 10 --no-pager -g webmin || true

echo ""
echo "=== Optional Create-Resource Step (EXECUTE=${EXECUTE}) ==="
if [ "${EXECUTE}" = "1" ]; then
  echo "Creating optional demo Linux group 'webmin-audit-demo'..."
  sudo groupadd -f webmin-audit-demo
  getent group webmin-audit-demo
else
  echo "Dry run (EXECUTE=0): skipping optional group creation."
  echo "To run the optional step: EXECUTE=1 ./cli-walkthrough.sh"
fi
