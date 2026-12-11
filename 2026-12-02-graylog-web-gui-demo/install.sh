#!/usr/bin/env bash
# Official Graylog 7.2 Open single-node installation on Ubuntu 24.04 LTS
# Strictly binds Graylog HTTP and MongoDB to loopback (127.0.0.1) — never 0.0.0.0.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

ENV_FILE="${ENV_FILE:-$HOME/.graylog-lab.env}"

echo "=== 1. Set timezone to UTC and install prerequisites ==="
sudo timedatectl set-timezone UTC
sudo apt-get update -y
sudo apt-get install -y gnupg curl wget ca-certificates netcat-openbsd jq

echo "=== 2. Install MongoDB 8.0 from official MongoDB repository ==="
if [ ! -f /usr/share/keyrings/mongodb-server-8.0.gpg ]; then
  curl -fsSL https://www.mongodb.org/static/pgp/server-8.0.asc \
    | sudo gpg -o /usr/share/keyrings/mongodb-server-8.0.gpg --dearmor
fi
echo "deb [ arch=amd64,arm64 signed-by=/usr/share/keyrings/mongodb-server-8.0.gpg ] https://repo.mongodb.org/apt/ubuntu noble/mongodb-org/8.0 multiverse" \
  | sudo tee /etc/apt/sources.list.d/mongodb-org-8.0.list >/dev/null
sudo apt-get update -y
sudo apt-get install -y mongodb-org
sudo apt-mark hold mongodb-org
# Keep MongoDB strictly on loopback (127.0.0.1:27017 is the default in /etc/mongod.conf)
sudo systemctl daemon-reload
sudo systemctl enable --now mongod.service

echo "=== 3. Install Graylog 7.2 repository and Graylog Data Node ==="
cd /tmp
if [ ! -f graylog-7.2-repository_latest.deb ]; then
  wget -q https://packages.graylog2.org/repo/packages/graylog-7.2-repository_latest.deb
fi
sudo dpkg -i graylog-7.2-repository_latest.deb
sudo apt-get update -y
sudo apt-get install -y graylog-datanode

echo 'vm.max_map_count=262144' | sudo tee /etc/sysctl.d/99-graylog-datanode.conf >/dev/null
sudo sysctl --system >/dev/null

echo "=== 4. Load or generate mode-600 lab credentials file ($ENV_FILE) ==="
if [ ! -f "$ENV_FILE" ]; then
  PW_SECRET="$(openssl rand -hex 32)"
  read -r -s -p "Enter a strong Graylog admin password for this lab: " ADMIN_PASS
  echo ""
  ADMIN_SHA2="$(printf '%s' "$ADMIN_PASS" | sha256sum | cut -d' ' -f1)"
  umask 077
  cat > "$ENV_FILE" <<EOF
GRAYLOG_PASSWORD_SECRET=${PW_SECRET}
GRAYLOG_ADMIN_USER=admin
GRAYLOG_ADMIN_PASSWORD=${ADMIN_PASS}
GRAYLOG_ROOT_PASSWORD_SHA2=${ADMIN_SHA2}
GRAYLOG_HTTP_BIND_ADDRESS=127.0.0.1:9000
GRAYLOG_HTTP_EXTERNAL_URI=http://127.0.0.1:19000/
GRAYLOG_MONGODB_URI=mongodb://127.0.0.1:27017/graylog
GRAYLOG_DATANODE_HEAP=2g
GRAYLOG_SERVER_HEAP=2g
EOF
  chmod 600 "$ENV_FILE"
fi
chmod 600 "$ENV_FILE"
# shellcheck disable=SC1090
source "$ENV_FILE"

if [ -z "${GRAYLOG_ROOT_PASSWORD_SHA2:-}" ] && [ -n "${GRAYLOG_ADMIN_PASSWORD:-}" ]; then
  GRAYLOG_ROOT_PASSWORD_SHA2="$(printf '%s' "$GRAYLOG_ADMIN_PASSWORD" | sha256sum | cut -d' ' -f1)"
fi

# Safety guard: refuse any non-loopback HTTP bind address
case "${GRAYLOG_HTTP_BIND_ADDRESS:-127.0.0.1:9000}" in
  127.0.0.1:*|\[::1\]:*) ;;
  *)
    echo "ERROR: GRAYLOG_HTTP_BIND_ADDRESS must be loopback-only (e.g. 127.0.0.1:9000)." >&2
    exit 1
    ;;
esac

echo "=== 5. Configure and start Graylog Data Node ==="
sudo sed -i "s|^#* *password_secret *=.*|password_secret = ${GRAYLOG_PASSWORD_SECRET}|" /etc/graylog/datanode/datanode.conf
if grep -q '^#* *opensearch_heap' /etc/graylog/datanode/datanode.conf; then
  sudo sed -i "s|^#* *opensearch_heap *=.*|opensearch_heap = ${GRAYLOG_DATANODE_HEAP:-2g}|" /etc/graylog/datanode/datanode.conf
else
  echo "opensearch_heap = ${GRAYLOG_DATANODE_HEAP:-2g}" | sudo tee -a /etc/graylog/datanode/datanode.conf >/dev/null
fi
if grep -q '^#* *mongodb_uri' /etc/graylog/datanode/datanode.conf; then
  sudo sed -i "s|^#* *mongodb_uri *=.*|mongodb_uri = ${GRAYLOG_MONGODB_URI:-mongodb://127.0.0.1:27017/graylog}|" /etc/graylog/datanode/datanode.conf
else
  echo "mongodb_uri = ${GRAYLOG_MONGODB_URI:-mongodb://127.0.0.1:27017/graylog}" | sudo tee -a /etc/graylog/datanode/datanode.conf >/dev/null
fi
sudo systemctl daemon-reload
sudo systemctl enable --now graylog-datanode.service

echo "=== 6. Install and configure Graylog Open (graylog-server) ==="
sudo apt-get install -y graylog-server
sudo sed -i "s|^#* *password_secret *=.*|password_secret = ${GRAYLOG_PASSWORD_SECRET}|" /etc/graylog/server/server.conf
sudo sed -i "s|^#* *root_password_sha2 *=.*|root_password_sha2 = ${GRAYLOG_ROOT_PASSWORD_SHA2}|" /etc/graylog/server/server.conf
sudo sed -i "s|^#* *http_bind_address *=.*|http_bind_address = ${GRAYLOG_HTTP_BIND_ADDRESS:-127.0.0.1:9000}|" /etc/graylog/server/server.conf
if grep -q '^#* *http_external_uri' /etc/graylog/server/server.conf; then
  sudo sed -i "s|^#* *http_external_uri *=.*|http_external_uri = ${GRAYLOG_HTTP_EXTERNAL_URI:-http://127.0.0.1:19000/}|" /etc/graylog/server/server.conf
else
  echo "http_external_uri = ${GRAYLOG_HTTP_EXTERNAL_URI:-http://127.0.0.1:19000/}" | sudo tee -a /etc/graylog/server/server.conf >/dev/null
fi
sudo sed -i "s|^#* *mongodb_uri *=.*|mongodb_uri = ${GRAYLOG_MONGODB_URI:-mongodb://127.0.0.1:27017/graylog}|" /etc/graylog/server/server.conf
sudo sed -i 's|^#* *message_journal_max_age *=.*|message_journal_max_age = 72h|' /etc/graylog/server/server.conf
sudo sed -i 's|^#* *message_journal_max_size *=.*|message_journal_max_size = 5gb|' /etc/graylog/server/server.conf
sudo sed -i "s|^GRAYLOG_SERVER_JAVA_OPTS=.*|GRAYLOG_SERVER_JAVA_OPTS=\"-Xms${GRAYLOG_SERVER_HEAP:-2g} -Xmx${GRAYLOG_SERVER_HEAP:-2g} -server -XX:+UseG1GC -XX:-OmitStackTraceInFastThrow\"|" /etc/default/graylog-server

sudo systemctl daemon-reload
sudo systemctl enable --now graylog-server.service

echo "=== 7. Done ==="
echo "Graylog Open is configured on ${GRAYLOG_HTTP_BIND_ADDRESS:-127.0.0.1:9000}."
echo "Open a loopback SSH tunnel from your host:"
echo "  ssh -N -L 127.0.0.1:19000:127.0.0.1:9000 labadmin@<vm-ip>"
echo "Check /var/log/graylog-server/server.log for the initial preflight password on first boot."
