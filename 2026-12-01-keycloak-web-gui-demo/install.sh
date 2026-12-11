#!/usr/bin/env bash
set -euo pipefail

# Official Keycloak OpenJDK / ZIP installation for an isolated Ubuntu 24.04 LTS VM
# Bound strictly to loopback (127.0.0.1:8080). Never expose an unhardened lab listener.

KEYCLOAK_VERSION="${KEYCLOAK_VERSION:-26.8.2}"
KC_HTTP_HOST="${KC_HTTP_HOST:-127.0.0.1}"
KC_HTTP_PORT="${KC_HTTP_PORT:-8080}"
KEYCLOAK_HOME="${KEYCLOAK_HOME:-/opt/keycloak}"
ENV_DIR="${HOME}/.config/keycloak-lab"
ENV_FILE="${ENV_DIR}/keycloak.env"

if [[ "${KC_HTTP_HOST}" != "127.0.0.1" && "${KC_HTTP_HOST}" != "::1" && "${KC_HTTP_HOST}" != "localhost" ]]; then
  echo "ERROR: Refusing non-loopback KC_HTTP_HOST=${KC_HTTP_HOST}. Keep this lab bound to loopback." >&2
  exit 1
fi

echo "[1/5] Installing OpenJDK 25 and prerequisites..."
sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq openjdk-25-jdk-headless unzip curl jq

java -version

echo "[2/5] Downloading official Keycloak ${KEYCLOAK_VERSION} ZIP..."
ZIP_URL="https://github.com/keycloak/keycloak/releases/download/${KEYCLOAK_VERSION}/keycloak-${KEYCLOAK_VERSION}.zip"
TMP_ZIP="/tmp/keycloak-${KEYCLOAK_VERSION}.zip"
if [[ ! -s "${TMP_ZIP}" ]]; then
  curl -fSL -o "${TMP_ZIP}" "${ZIP_URL}"
fi
ls -lh "${TMP_ZIP}"

echo "[3/5] Extracting Keycloak to ${KEYCLOAK_HOME}..."
sudo rm -rf "/opt/keycloak-${KEYCLOAK_VERSION}"
sudo unzip -q "${TMP_ZIP}" -d /opt
sudo ln -sfn "/opt/keycloak-${KEYCLOAK_VERSION}" "${KEYCLOAK_HOME}"
sudo chown -R "${USER}:${USER}" "/opt/keycloak-${KEYCLOAK_VERSION}"

"${KEYCLOAK_HOME}/bin/kc.sh" --version

echo "[4/5] Preparing mode-600 lab-only secrets file at ${ENV_FILE}..."
mkdir -p "${ENV_DIR}"
chmod 700 "${ENV_DIR}"
if [[ ! -f "${ENV_FILE}" ]]; then
  LAB_PASS="$(openssl rand -base64 18 | tr -dc 'A-Za-z0-9' | head -c 20)"
  cat > "${ENV_FILE}" <<EOF
KEYCLOAK_VERSION=${KEYCLOAK_VERSION}
KC_HTTP_HOST=${KC_HTTP_HOST}
KC_HTTP_PORT=${KC_HTTP_PORT}
KC_BOOTSTRAP_ADMIN_USERNAME=labadmin
KC_BOOTSTRAP_ADMIN_PASSWORD=${LAB_PASS}
KEYCLOAK_HOME=${KEYCLOAK_HOME}
EOF
  chmod 600 "${ENV_FILE}"
  echo "Created mode-600 secrets file (password not printed)."
else
  chmod 600 "${ENV_FILE}"
  echo "Using existing mode-600 secrets file."
fi
ls -l "${ENV_FILE}"

echo "[5/5] Creating and starting loopback-only systemd unit keycloak-lab.service..."
sudo tee /etc/systemd/system/keycloak-lab.service >/dev/null <<EOF
[Unit]
Description=Keycloak Official ZIP Lab (Loopback Only)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=${USER}
WorkingDirectory=${KEYCLOAK_HOME}
EnvironmentFile=${ENV_FILE}
ExecStart=${KEYCLOAK_HOME}/bin/kc.sh start-dev --http-host=\${KC_HTTP_HOST} --http-port=\${KC_HTTP_PORT}
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now keycloak-lab.service

echo "Waiting for Keycloak on http://${KC_HTTP_HOST}:${KC_HTTP_PORT}/ ..."
for i in $(seq 1 60); do
  if curl -fsS "http://${KC_HTTP_HOST}:${KC_HTTP_PORT}/realms/master/.well-known/openid-configuration" >/dev/null 2>&1; then
    echo "Keycloak is ready on http://${KC_HTTP_HOST}:${KC_HTTP_PORT}/ (after ${i}s)"
    exit 0
  fi
  sleep 2
done

echo "ERROR: Keycloak did not become ready in time. Check: sudo journalctl -u keycloak-lab -n 40" >&2
exit 1
