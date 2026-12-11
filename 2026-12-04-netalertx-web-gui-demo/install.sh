#!/usr/bin/env bash
# Official NetAlertX Safe-Lab Installer for Ubuntu 24.04 LTS VM
# Docs: https://docs.netalertx.com/DOCKER_INSTALLATION/
#       https://docs.netalertx.com/DOCKER_COMPOSE/
#       https://docs.netalertx.com/SUBNETS/
set -euo pipefail

LAB_DIR="${HOME}/netalertx-lab"
mkdir -p "${LAB_DIR}/.secrets"
chmod 700 "${LAB_DIR}/.secrets"

echo "[1/6] Installing Docker Engine, Compose v2, arp-scan, nftables, and jq..."
export DEBIAN_FRONTEND=noninteractive
sudo apt-get update -qq
sudo apt-get install -y -qq docker.io docker-compose-v2 arp-scan nftables jq curl ca-certificates
sudo systemctl enable --now docker
sudo usermod -aG docker "${USER}" || true

echo "[2/6] Applying host-level ARP flux mitigation (per official Docker Compose docs)..."
sudo sysctl -w net.ipv4.conf.all.arp_ignore=1 net.ipv4.conf.all.arp_announce=2

echo "[3/6] Creating isolated lab-only bridge br-lab (10.77.0.1/24) and 3 lab device namespaces..."
sudo ip link del br-lab 2>/dev/null || true
sudo ip link add name br-lab type bridge
sudo ip addr add 10.77.0.1/24 dev br-lab
sudo ip link set br-lab up

create_ns() {
  local ns="$1" ip_addr="$2" mac="$3" veth_host="$4" veth_ns="$5"
  sudo ip netns del "$ns" 2>/dev/null || true
  sudo ip link del "$veth_host" 2>/dev/null || true
  sudo ip netns add "$ns"
  sudo ip link add "$veth_host" type veth peer name "$veth_ns"
  sudo ip link set "$veth_host" master br-lab
  sudo ip link set "$veth_host" up
  sudo ip link set "$veth_ns" netns "$ns"
  sudo ip netns exec "$ns" ip link set lo up
  sudo ip netns exec "$ns" ip link set "$veth_ns" address "$mac"
  sudo ip netns exec "$ns" ip addr add "${ip_addr}/24" dev "$veth_ns"
  sudo ip netns exec "$ns" ip link set "$veth_ns" up
  sudo ip netns exec "$ns" ip route add default via 10.77.0.1
}

create_ns ns-printer 10.77.0.10 02:77:00:00:00:10 veth-prt-h veth-prt-n
create_ns ns-camera  10.77.0.11 02:77:00:00:00:11 veth-cam-h veth-cam-n
create_ns ns-laptop  10.77.0.12 02:77:00:00:00:12 veth-lap-h veth-lap-n

echo "[4/6] Generating mode-600 lab-only Web UI secret (never printed)..."
if [ ! -f "${LAB_DIR}/.secrets/ui_password" ]; then
  openssl rand -base64 18 | tr -d '\n' > "${LAB_DIR}/.secrets/ui_password"
  chmod 600 "${LAB_DIR}/.secrets/ui_password"
fi

echo "[5/6] Enforcing nftables loopback-only guard for ports 20211 and 20212..."
sudo nft -f - <<'NFT'
table inet netalertx_guard
delete table inet netalertx_guard
table inet netalertx_guard {
    chain input {
        type filter hook input priority 0; policy accept;
        iifname != "lo" tcp dport { 20211, 20212 } drop
    }
}
NFT

echo "[6/6] Writing official Baseline Docker Compose (loopback UI + br-lab scan scope) and starting NetAlertX..."
cp "$(dirname "$0")/docker-compose.sample.yml" "${LAB_DIR}/docker-compose.yml"
cd "${LAB_DIR}"
sudo docker compose pull
sudo docker compose up -d
echo "Done. Run ./verify.sh after ~20 seconds to confirm isolation and loopback listeners."
