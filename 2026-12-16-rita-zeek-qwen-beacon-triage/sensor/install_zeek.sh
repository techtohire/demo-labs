#!/usr/bin/env bash
set -euo pipefail

# Install official Zeek from the official openSUSE Build Service (OBS)
# security:zeek repository for Ubuntu 24.04 (Noble).
# Optionally pass ZEEK_PKG / ZEEK_VERSION to pin an exact version.

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ZEEK_REPO_URL="https://download.opensuse.org/repositories/security:/zeek/xUbuntu_24.04"
ZEEK_PKG="${ZEEK_PKG:-zeek}"
ZEEK_VERSION="${ZEEK_VERSION:-9.0.2-0}"
ZEEK_SITE_DIR="/etc/zeek-lab"
ZEEK_LOG_ROOT="/var/log/zeek-lab"
MIRROR_IFACE="${MIRROR_IFACE:-eth2}"

echo "[install_zeek] Installing prerequisites..."
sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
    ca-certificates \
    curl \
    gnupg \
    ethtool \
    tcpdump \
    iproute2

echo "[install_zeek] Adding official Zeek OBS repository for Ubuntu 24.04..."
curl -fsSL "${ZEEK_REPO_URL}/Release.key" \
    | gpg --dearmor \
    | sudo tee /usr/share/keyrings/security-zeek.gpg >/dev/null
sudo chmod 0644 /usr/share/keyrings/security-zeek.gpg

echo "deb [signed-by=/usr/share/keyrings/security-zeek.gpg] ${ZEEK_REPO_URL}/ /" \
    | sudo tee /etc/apt/sources.list.d/security-zeek.list >/dev/null

sudo apt-get update -qq

if [[ -n "${ZEEK_VERSION}" ]]; then
    echo "[install_zeek] Installing pinned ${ZEEK_PKG}=${ZEEK_VERSION}..."
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y "${ZEEK_PKG}=${ZEEK_VERSION}"
else
    echo "[install_zeek] Installing ${ZEEK_PKG}..."
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y "${ZEEK_PKG}"
fi

# Make /opt/zeek/bin available system-wide
if [[ -d /opt/zeek/bin ]]; then
    echo 'export PATH="/opt/zeek/bin:${PATH}"' | sudo tee /etc/profile.d/zeek.sh >/dev/null
    sudo chmod 0644 /etc/profile.d/zeek.sh
    sudo ln -sf /opt/zeek/bin/zeek /usr/local/bin/zeek
    sudo ln -sf /opt/zeek/bin/zeekctl /usr/local/bin/zeekctl || true
fi

# Install custom local.zeek policy
sudo mkdir -p "${ZEEK_SITE_DIR}" "${ZEEK_LOG_ROOT}/live" "${ZEEK_LOG_ROOT}/snapshots" "${ZEEK_LOG_ROOT}/archive"
sudo install -m 0644 "${SCRIPT_DIR}/local.zeek" "${ZEEK_SITE_DIR}/local.zeek"

# Also append ignore_checksums to default site local.zeek if present
if [[ -f /opt/zeek/share/zeek/site/local.zeek ]]; then
    if ! grep -q 'redef ignore_checksums = T;' /opt/zeek/share/zeek/site/local.zeek; then
        echo 'redef ignore_checksums = T;' | sudo tee -a /opt/zeek/share/zeek/site/local.zeek >/dev/null
    fi
fi

# Validate Zeek script syntax
echo "[install_zeek] Checking Zeek version and policy syntax..."
/opt/zeek/bin/zeek --version
/opt/zeek/bin/zeek -a "${ZEEK_SITE_DIR}/local.zeek"

# Configure mirror interface (link UP, no IP, promiscuous, offloads disabled)
if ip link show "${MIRROR_IFACE}" >/dev/null 2>&1; then
    echo "[install_zeek] Preparing mirror interface ${MIRROR_IFACE}..."
    sudo ip addr flush dev "${MIRROR_IFACE}" || true
    sudo ip link set dev "${MIRROR_IFACE}" up promisc on
    sudo ethtool -K "${MIRROR_IFACE}" gro off gso off tso off lro off rx off tx off 2>/dev/null || true
    ip -br link show "${MIRROR_IFACE}"
else
    echo "[install_zeek] WARNING: interface ${MIRROR_IFACE} not found yet."
fi

echo "[install_zeek] Installed Zeek package details:"
dpkg-query -W -f='${Package}=${Version}\n' 'zeek*' | sort
echo "[install_zeek] Done."
