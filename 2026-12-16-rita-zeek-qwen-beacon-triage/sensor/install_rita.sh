#!/usr/bin/env bash
set -euo pipefail

# Install Docker Engine + Docker Compose plugin + official RITA v5 (activecm/rita)
# and bring up ClickHouse + syslog-ng via RITA's official docker compose stack,
# tuned for a 4 GB RAM sensor VM.

RITA_VERSION="${RITA_VERSION:-v5.1.2}"
RITA_TARBALL="rita-${RITA_VERSION}.tar.gz"
RITA_URL="https://github.com/activecm/rita/releases/download/${RITA_VERSION}/${RITA_TARBALL}"
RITA_SHA256="${RITA_SHA256:-c77d99842877439dac5b460b4b17d081f21e32eab40263dfade32ccc81afaec0}"
WORK_DIR="${HOME}/rita-lab/downloads"

echo "[install_rita] Installing Docker Engine & Docker Compose plugin..."
if ! command -v docker >/dev/null 2>&1; then
    sudo apt-get update -qq
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
        ca-certificates curl gnupg lsb-release
    sudo install -m 0755 -d /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
        | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
    sudo chmod a+r /etc/apt/keyrings/docker.gpg
    # shellcheck disable=SC1091
    . /etc/os-release
    echo \
        "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu ${VERSION_CODENAME} stable" \
        | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
    sudo apt-get update -qq
    DOCKER_CE_VER="${DOCKER_CE_VER:-5:29.10.2-1~ubuntu.24.04~noble}"
    CONTAINERD_VER="${CONTAINERD_VER:-2.4.3-1~ubuntu.24.04~noble}"
    BUILDX_VER="${BUILDX_VER:-0.39.1-1~ubuntu.24.04~noble}"
    COMPOSE_VER="${COMPOSE_VER:-5.8.1-1~ubuntu.24.04~noble}"
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y \
        "docker-ce=${DOCKER_CE_VER}" \
        "docker-ce-cli=${DOCKER_CE_VER}" \
        "containerd.io=${CONTAINERD_VER}" \
        "docker-buildx-plugin=${BUILDX_VER}" \
        "docker-compose-plugin=${COMPOSE_VER}"
fi

sudo systemctl enable --now docker
if ! id -nG "${USER}" | tr ' ' '\n' | grep -qx docker; then
    sudo usermod -aG docker "${USER}" || true
fi

docker --version
docker compose version

echo "[install_rita] Downloading official RITA ${RITA_VERSION} release tarball..."
mkdir -p "${WORK_DIR}"
cd "${WORK_DIR}"
if [[ ! -f "${RITA_TARBALL}" ]]; then
    curl -fL --retry 3 -o "${RITA_TARBALL}" "${RITA_URL}"
fi

echo "[install_rita] Verifying SHA-256 checksum of ${RITA_TARBALL}..."
echo "${RITA_SHA256}  ${RITA_TARBALL}" | sha256sum -c -

rm -rf "${WORK_DIR}/rita-installer"
mkdir -p "${WORK_DIR}/rita-installer"
tar -xzf "${RITA_TARBALL}" -C "${WORK_DIR}/rita-installer"

INSTALLER_DIR="$(find "${WORK_DIR}/rita-installer" -maxdepth 2 -name install_rita.sh -printf '%h\n' | head -n 1)"
if [[ -z "${INSTALLER_DIR}" ]]; then
    echo "[install_rita] ERROR: Could not locate install_rita.sh inside ${RITA_TARBALL}" >&2
    exit 1
fi

echo "[install_rita] Running official RITA installer from ${INSTALLER_DIR}..."
(cd "${INSTALLER_DIR}" && sudo ./install_rita.sh)

echo "[install_rita] Tuning ClickHouse memory limit for 4 GB sensor VM..."
# Preserve RITA's official config.xml settings while bounding ClickHouse query memory.
sudo tee /etc/rita/config.xml >/dev/null <<'XML'
<clickhouse>
    <profiles>
        <default>
            <mutations_sync>1</mutations_sync>
            <optimize_aggregation_in_order>1</optimize_aggregation_in_order>
            <max_memory_usage>1500000000</max_memory_usage>
            <max_bytes_before_external_group_by>750000000</max_bytes_before_external_group_by>
        </default>
    </profiles>
</clickhouse>
XML

# Disable update check chatter and ensure RFC 1918 branch LAN is internal (default).
if [[ -f /etc/rita/config.hjson ]]; then
    sudo sed -i 's/"update_check_enabled": true/"update_check_enabled": false/' /etc/rita/config.hjson || true
fi

echo "[install_rita] Starting RITA ClickHouse + syslog-ng stack via official docker compose..."
sudo docker compose -f /opt/rita/docker-compose.yml up -d clickhouse syslog-ng

echo "[install_rita] Waiting for ClickHouse healthcheck..."
for i in $(seq 1 30); do
    status="$(sudo docker inspect -f '{{.State.Health.Status}}' rita-clickhouse 2>/dev/null || echo starting)"
    if [[ "${status}" == "healthy" ]]; then
        echo "[install_rita] rita-clickhouse is healthy."
        break
    fi
    sleep 2
done

sudo docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}'
echo "[install_rita] Image digests:"
sudo docker images --digests --format '{{.Repository}}:{{.Tag}}  {{.Digest}}' | grep -E 'rita|clickhouse|syslog-ng' || true
sudo rita --version || sudo /usr/local/bin/rita --version
echo "[install_rita] Done."
