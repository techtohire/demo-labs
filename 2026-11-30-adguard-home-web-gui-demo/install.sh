#!/usr/bin/env bash
set -euo pipefail

# Official AdGuard Home v1.0.0 installer for an isolated Ubuntu 24.04 LTS VM.
# Official sources:
#   https://github.com/AdguardTeam/AdGuardHome
#   https://github.com/AdguardTeam/AdGuardHome/wiki/Getting-Started

AGH_VERSION="v1.0.0"
BASE_URL="https://github.com/AdguardTeam/AdGuardHome/releases/download/${AGH_VERSION}"
ARCHIVE="AdGuardHome_linux_amd64.tar.gz"
INSTALL_WORK="${HOME}/adguard-install"
SECRET_FILE="${HOME}/.adguard-lab-secret"

echo "=== 1. Checking OS and baseline sockets ==="
lsb_release -ds || true
uname -r
sudo ss -tulnp

echo ""
echo "=== 2. Downloading official AdGuard Home ${AGH_VERSION} and checksums ==="
mkdir -p "${INSTALL_WORK}"
cd "${INSTALL_WORK}"
curl -fSL -o "${ARCHIVE}" "${BASE_URL}/${ARCHIVE}"
curl -fSL -o checksums.txt "${BASE_URL}/checksums.txt"

echo ""
echo "=== 3. Verifying SHA-256 checksum ==="
grep "${ARCHIVE}" checksums.txt | sha256sum -c -

echo ""
echo "=== 4. Extracting to /opt/AdGuardHome ==="
tar -xzf "${ARCHIVE}"
if [ -d /opt/AdGuardHome ]; then
  echo "/opt/AdGuardHome already exists; skipping move."
else
  sudo mv AdGuardHome /opt/AdGuardHome
fi
/opt/AdGuardHome/AdGuardHome --version

echo ""
echo "=== 5. Generating mode-600 lab-only admin password (never echoed) ==="
if [ ! -f "${SECRET_FILE}" ]; then
  umask 077
  openssl rand -base64 18 | tr -d '/+=' | head -c 20 > "${SECRET_FILE}"
  chmod 600 "${SECRET_FILE}"
fi
ls -l "${SECRET_FILE}"

echo ""
echo "=== 6. Installing official AdGuard Home systemd service ==="
sudo /opt/AdGuardHome/AdGuardHome -s install
sudo /opt/AdGuardHome/AdGuardHome -s status

echo ""
echo "=== Next Step (Loopback First-Run Wizard) ==="
echo "Open http://127.0.0.1:3000 inside the VM browser and complete the wizard:"
echo "  - Admin username : labadmin (use password stored in ~/.adguard-lab-secret)"
echo "  - Web UI         : lo - 127.0.0.1, Port 8080 (port 3000 is held by the wizard during pre-flight)"
echo "  - DNS Server     : lo - 127.0.0.1, Port 53 (coexists with systemd-resolved on 127.0.0.53:53)"
echo "Then run ./verify.sh to confirm strictly loopback-only listeners."
