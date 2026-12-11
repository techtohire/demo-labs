#!/usr/bin/env bash
# Official ISC Stork 2.6 + ISC Kea 3.0 isolated loopback lab installer for Ubuntu 24.04 LTS.
# Run INSIDE an isolated Ubuntu 24.04 VM. Never binds DHCP to eth0; binds Stork UI to 127.0.0.1:8080 only.
set -euo pipefail

export DEBIAN_FRONTEND=noninteractive
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "=== 1. Installing base dependencies and PostgreSQL ==="
sudo apt-get update -qq
sudo apt-get install -y -qq curl gnupg ca-certificates postgresql postgresql-contrib jq iproute2 isc-dhcp-client openssl

echo "=== 2. Adding official ISC Cloudsmith repositories (kea-3-0 and stork) ==="
curl -1sLf 'https://dl.cloudsmith.io/public/isc/kea-3-0/setup.deb.sh' | sudo -E bash
curl -1sLf 'https://dl.cloudsmith.io/public/isc/stork/setup.deb.sh' | sudo -E bash

echo "=== 3. Installing official ISC Kea 3.0 and ISC Stork packages ==="
sudo apt-get install -y -qq isc-kea-dhcp4 isc-kea-ctrl-agent isc-kea-hooks isc-stork-server isc-stork-agent

echo "=== 4. Creating isolated veth pair and labclient namespace (RFC 5737 subnets) ==="
sudo ip netns del labclient 2>/dev/null || true
sudo ip link del veth-srv 2>/dev/null || true
sudo ip netns add labclient
sudo ip link add veth-srv type veth peer name veth-cli
sudo ip link set veth-cli netns labclient
sudo ip addr add 192.0.2.1/24 dev veth-srv
sudo ip addr add 198.51.100.1/24 dev veth-srv
sudo ip link set veth-srv up
sudo ip netns exec labclient ip link set lo up
sudo ip netns exec labclient ip link set veth-cli up
for i in 1 2 3 4; do
  sudo ip netns exec labclient ip link add link veth-cli name cli0${i} address 02:00:5e:10:00:0${i} type macvlan mode bridge
  sudo ip netns exec labclient ip link set cli0${i} up
done

echo "=== 5. Installing Kea configs (isolated to veth-srv and 127.0.0.1:8000) ==="
sudo cp "$SCRIPT_DIR/kea-dhcp4.conf" /etc/kea/kea-dhcp4.conf
sudo cp "$SCRIPT_DIR/kea-ctrl-agent.conf" /etc/kea/kea-ctrl-agent.conf
sudo chown _kea:_kea /etc/kea/kea-dhcp4.conf /etc/kea/kea-ctrl-agent.conf
sudo chmod 640 /etc/kea/kea-dhcp4.conf /etc/kea/kea-ctrl-agent.conf
sudo systemctl enable --now isc-kea-dhcp4-server isc-kea-ctrl-agent
sleep 2

echo "=== 6. Requesting 4 isolated DHCPv4 test leases (without touching /etc/resolv.conf) ==="
for i in 1 2 3 4; do
  sudo ip netns exec labclient dhclient -1 -sf /bin/true -lf "/tmp/dhclient-cli0${i}.leases" -pf "/tmp/dhclient-cli0${i}.pid" "cli0${i}" || true
done

echo "=== 7. Initializing Stork PostgreSQL database with random local password ==="
sudo su - postgres -c "stork-tool db-create --db-name stork --db-user stork" >/dev/null 2>&1 || true
DB_PASS="$(openssl rand -base64 24 | tr -dc 'A-Za-z0-9' | head -c 24)"
sudo -u postgres psql -q -c "ALTER USER stork WITH PASSWORD '${DB_PASS}';"

sudo tee /etc/stork/server.env > /dev/null <<EOF
STORK_DATABASE_NAME=stork
STORK_DATABASE_USER_NAME=stork
STORK_DATABASE_PASSWORD=${DB_PASS}
STORK_DATABASE_HOST=127.0.0.1
STORK_DATABASE_PORT=5432
STORK_REST_HOST=127.0.0.1
STORK_REST_PORT=8080
STORK_REST_STATIC_FILES_DIR=/usr/share/stork/www
EOF
unset DB_PASS
sudo chown stork-server:stork-server /etc/stork/server.env
sudo chmod 600 /etc/stork/server.env

sudo systemctl enable --now isc-stork-server
for _ in $(seq 1 20); do
  curl -sI http://127.0.0.1:8080/ >/dev/null 2>&1 && break
  sleep 1
done

echo "=== 8. Configuring and registering Stork Agent on 127.0.0.1:8081 ==="
sudo sed -i '/^STORK_AGENT_HOST=/d; /^STORK_AGENT_PORT=/d' /etc/stork/agent.env
echo "STORK_AGENT_HOST=127.0.0.1" | sudo tee -a /etc/stork/agent.env > /dev/null
echo "STORK_AGENT_PORT=8081" | sudo tee -a /etc/stork/agent.env > /dev/null
sudo usermod -aG _kea stork-agent || true
sudo su stork-agent -s /bin/sh -c 'stork-agent register -u http://127.0.0.1:8080 -a 127.0.0.1 -p 8081 --non-interactive'
sudo systemctl enable --now isc-stork-agent

echo "Done. Open http://127.0.0.1:8080 inside the VM, change the default admin password on first login, and authorize the agent."
