#!/usr/bin/env bash
set -euo pipefail

# Official ntopng Community Edition install on Ubuntu 24.04 LTS
# Binds web GUI strictly to 127.0.0.1:3000 and monitors an isolated RFC 5737 lab interface.

NTOPNG_BIND_ADDR="${NTOPNG_BIND_ADDR:-127.0.0.1}"
NTOPNG_HTTP_PORT="${NTOPNG_HTTP_PORT:-3000}"
NTOPNG_INTERFACE="${NTOPNG_INTERFACE:-veth-lab0}"
NTOPNG_LOCAL_NETWORKS="${NTOPNG_LOCAL_NETWORKS:-198.51.100.0/24}"

if [[ "${EUID}" -ne 0 ]]; then
  echo "Please run as root (for example: sudo bash install.sh)"
  exit 1
fi

export DEBIAN_FRONTEND=noninteractive

echo "[1/5] Installing prerequisite packages..."
apt-get update -qq
apt-get install -y -qq software-properties-common wget curl lsb-release iproute2 iputils-ping dnsutils python3 redis-server

echo "[2/5] Adding official ntop stable APT repository for Ubuntu 24.04..."
TMP_DEB="/tmp/apt-ntop-stable.deb"
wget -qO "${TMP_DEB}" "https://packages.ntop.org/apt-stable/24.04/all/apt-ntop-stable.deb"
apt-get install -y -qq "${TMP_DEB}"
rm -f "${TMP_DEB}"

echo "[3/5] Installing official ntopng package..."
apt-get update -qq
apt-get install -y -qq ntopng

echo "[4/5] Creating isolated RFC 5737 lab interface (${NTOPNG_INTERFACE})..."
ip netns del labns 2>/dev/null || true
ip link del "${NTOPNG_INTERFACE}" 2>/dev/null || true

ip netns add labns
ip link add "${NTOPNG_INTERFACE}" type veth peer name veth-lab1
ip link set veth-lab1 netns labns

# Local RFC 5737 subnet (198.51.100.0/24) on host side
ip addr add 198.51.100.1/24 dev "${NTOPNG_INTERFACE}"
ip addr add 198.51.100.10/24 dev "${NTOPNG_INTERFACE}"
ip addr add 198.51.100.20/24 dev "${NTOPNG_INTERFACE}"
ip addr add 198.51.100.30/24 dev "${NTOPNG_INTERFACE}"
ip link set "${NTOPNG_INTERFACE}" up

# Peer side in labns with RFC 5737 remote addresses (203.0.113.0/24 and 192.0.2.0/24)
ip netns exec labns ip link set lo up
ip netns exec labns ip addr add 198.51.100.254/24 dev veth-lab1
ip netns exec labns ip addr add 203.0.113.10/32 dev lo
ip netns exec labns ip addr add 203.0.113.20/32 dev lo
ip netns exec labns ip addr add 192.0.2.53/32 dev lo
ip netns exec labns ip link set veth-lab1 up

# Route remote RFC 5737 subnets via veth-lab1
ip route replace 203.0.113.0/24 via 198.51.100.254 dev "${NTOPNG_INTERFACE}"
ip route replace 192.0.2.0/24 via 198.51.100.254 dev "${NTOPNG_INTERFACE}"

echo "[5/5] Writing /etc/ntopng/ntopng.conf (Community mode, loopback bind)..."
mkdir -p /etc/ntopng
cat > /etc/ntopng/ntopng.conf <<EOF
# Managed by ntopng Web GUI Hands-On Lab
--community=
--interface=${NTOPNG_INTERFACE}
--http-port=${NTOPNG_BIND_ADDR}:${NTOPNG_HTTP_PORT}
--https-port=0
--local-networks=${NTOPNG_LOCAL_NETWORKS}
--dns-mode=3
EOF

systemctl enable --now redis-server
systemctl enable ntopng
systemctl restart ntopng

echo "Install complete. Access ntopng via SSH loopback tunnel:"
echo "  ssh -L ${NTOPNG_HTTP_PORT}:${NTOPNG_BIND_ADDR}:${NTOPNG_HTTP_PORT} <user>@<vm-ip>"
echo "Then open http://127.0.0.1:${NTOPNG_HTTP_PORT}"
