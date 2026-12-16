#!/usr/bin/env bash
# Install pinned official OPA (1.x) and Conftest release binaries with SHA-256
# verification against upstream checksums, and enable the rsyslog UDP/514
# listener on the `ci` node (10.20.0.50).
set -euo pipefail

OPA_VERSION="v1.23.2"
OPA_ASSET="opa_linux_amd64_static"
OPA_URL="https://github.com/open-policy-agent/opa/releases/download/${OPA_VERSION}/${OPA_ASSET}"
OPA_SHA256_URL="https://github.com/open-policy-agent/opa/releases/download/${OPA_VERSION}/${OPA_ASSET}.sha256"
OPA_PINNED_SHA256="287fd4055e516c612d6beaf04d29413cdea2c3bcbac57d8e0b385f83ec025c5b"

CONFTEST_TAG="v0.71.1"
CONFTEST_VERSION="0.71.1"
CONFTEST_ASSET="conftest_${CONFTEST_VERSION}_Linux_x86_64.tar.gz"
CONFTEST_URL="https://github.com/open-policy-agent/conftest/releases/download/${CONFTEST_TAG}/${CONFTEST_ASSET}"
CONFTEST_CHECKSUMS_URL="https://github.com/open-policy-agent/conftest/releases/download/${CONFTEST_TAG}/checksums.txt"
CONFTEST_PINNED_SHA256="c3f6b2a753bd56e377a1e51a95ae3e057f926f2e9139f7d5b5dfbbaf810f7985"

TMPDIR="$(mktemp -d /tmp/opa-conftest-install.XXXXXX)"
cleanup() {
    rm -rf "${TMPDIR}"
}
trap cleanup EXIT

echo "=== [1/3] Downloading and verifying OPA ${OPA_VERSION} (${OPA_ASSET}) ==="
curl -fsSL --retry 3 --retry-delay 2 -o "${TMPDIR}/${OPA_ASSET}" "${OPA_URL}"
curl -fsSL --retry 3 --retry-delay 2 -o "${TMPDIR}/${OPA_ASSET}.sha256" "${OPA_SHA256_URL}"

UPSTREAM_OPA_SHA256="$(awk '{print $1}' "${TMPDIR}/${OPA_ASSET}.sha256" | tr -d '\r\n')"
if [[ "${UPSTREAM_OPA_SHA256}" != "${OPA_PINNED_SHA256}" ]]; then
    echo "ERROR: Upstream OPA SHA-256 (${UPSTREAM_OPA_SHA256}) does not match pinned SHA-256 (${OPA_PINNED_SHA256})" >&2
    exit 1
fi
(
    cd "${TMPDIR}"
    printf '%s  %s\n' "${OPA_PINNED_SHA256}" "${OPA_ASSET}" | sha256sum -c -
)
sudo install -m 0755 "${TMPDIR}/${OPA_ASSET}" /usr/local/bin/opa

echo ""
echo "=== [2/3] Downloading and verifying Conftest ${CONFTEST_TAG} (${CONFTEST_ASSET}) ==="
curl -fsSL --retry 3 --retry-delay 2 -o "${TMPDIR}/${CONFTEST_ASSET}" "${CONFTEST_URL}"
curl -fsSL --retry 3 --retry-delay 2 -o "${TMPDIR}/checksums.txt" "${CONFTEST_CHECKSUMS_URL}"

UPSTREAM_CONFTEST_SHA256="$(awk -v f="${CONFTEST_ASSET}" '$2 == f {print $1}' "${TMPDIR}/checksums.txt" | tr -d '\r\n')"
if [[ "${UPSTREAM_CONFTEST_SHA256}" != "${CONFTEST_PINNED_SHA256}" ]]; then
    echo "ERROR: Upstream Conftest SHA-256 (${UPSTREAM_CONFTEST_SHA256}) does not match pinned SHA-256 (${CONFTEST_PINNED_SHA256})" >&2
    exit 1
fi
(
    cd "${TMPDIR}"
    printf '%s  %s\n' "${CONFTEST_PINNED_SHA256}" "${CONFTEST_ASSET}" | sha256sum -c -
    tar -xzf "${CONFTEST_ASSET}" conftest
)
sudo install -m 0755 "${TMPDIR}/conftest" /usr/local/bin/conftest

echo ""
echo "=== Installed versions and SHA-256 checksums ==="
/usr/local/bin/opa version
echo "---"
/usr/local/bin/conftest --version
echo "---"
sha256sum /usr/local/bin/opa /usr/local/bin/conftest

echo ""
echo "=== [3/3] Enabling rsyslog UDP/514 listener on ci (10.20.0.50) ==="
if ! command -v rsyslogd >/dev/null 2>&1; then
    sudo apt-get update -qq
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq rsyslog
fi

RSYSLOG_DROPIN="/etc/rsyslog.d/50-remote-routers.conf"
if grep -rEq '^\s*(module\(load="imudp"\)|\$ModLoad\s+imudp)' /etc/rsyslog.conf /etc/rsyslog.d/ 2>/dev/null; then
    echo "rsyslog imudp listener already configured; keeping existing drop-in."
else
    sudo tee "${RSYSLOG_DROPIN}" >/dev/null <<'EOF'
# Managed by ci/install_opa_conftest.sh
# Accept remote router syslog over UDP/514 on the management network (10.20.0.50).
module(load="imudp")
input(type="imudp" port="514")
if $fromhost-ip != '127.0.0.1' then /var/log/network-devices.log
& stop
EOF
fi

sudo touch /var/log/network-devices.log
if id syslog >/dev/null 2>&1; then
    sudo chown syslog:adm /var/log/network-devices.log
fi
sudo chmod 0644 /var/log/network-devices.log

sudo rsyslogd -N1
sudo systemctl enable rsyslog >/dev/null 2>&1 || true
sudo systemctl restart rsyslog
sleep 1
sudo systemctl is-active rsyslog

echo "=== Listening UDP/514 sockets ==="
ss -ulnp | grep -E ':514\b' || {
    echo "ERROR: rsyslog is not listening on UDP/514" >&2
    exit 1
}

echo ""
echo "OPA, Conftest, and rsyslog UDP/514 installation complete."
