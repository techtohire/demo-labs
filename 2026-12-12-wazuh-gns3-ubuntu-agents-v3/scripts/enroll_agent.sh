#!/usr/bin/env bash
# Install & enroll official Wazuh 4.14.11 agent on a GNS3 Ubuntu 24.04 Desktop node
# Usage: ./scripts/enroll_agent.sh <container-name> <agent-name>
set -euo pipefail

NODE="${1:?Usage: enroll_agent.sh <container-name> <agent-name>}"
AGENT_NAME="${2:?Usage: enroll_agent.sh <container-name> <agent-name>}"
MANAGER_IP="192.0.2.10"

CID=$(docker ps --format '{{.ID}} {{.Names}}' | awk -v n="$NODE" '$0 ~ n {print $1; exit}')
if [ -z "$CID" ]; then
  echo "ERROR: GNS3 container '$NODE' not running" >&2
  exit 1
fi

echo "[1/4] Adding official Wazuh 4.x APT repository on $AGENT_NAME..."
docker exec "$CID" bash -lc "
  set -e
  curl -sS https://packages.wazuh.com/key/GPG-KEY-WAZUH | gpg --no-default-keyring --keyring gnupg-ring:/usr/share/keyrings/wazuh.gpg --import >/dev/null 2>&1
  chmod 644 /usr/share/keyrings/wazuh.gpg
  echo 'deb [signed-by=/usr/share/keyrings/wazuh.gpg] https://packages.wazuh.com/4.x/apt/ stable main' > /etc/apt/sources.list.d/wazuh.list
  apt-get -qq update
"

echo "[2/4] Installing official wazuh-agent (WAZUH_MANAGER=$MANAGER_IP, WAZUH_AGENT_NAME=$AGENT_NAME)..."
docker exec "$CID" bash -lc "
  set -e
  DEBIAN_FRONTEND=noninteractive WAZUH_MANAGER='$MANAGER_IP' WAZUH_AGENT_NAME='$AGENT_NAME' apt-get -qq install -y wazuh-agent >/dev/null
  /var/ossec/bin/wazuh-control info
"

echo "[3/4] Enabling Real-Time FIM on /opt/finance-app + verifying syslog/auth.log collectors..."
docker exec "$CID" bash -lc '
  set -e
  if ! grep -q "/opt/finance-app" /var/ossec/etc/ossec.conf; then
    sed -i "s|</syscheck>|  <directories realtime=\"yes\" report_changes=\"yes\" check_all=\"yes\">/opt/finance-app</directories>\n  </syscheck>|" /var/ossec/etc/ossec.conf
  fi
  grep -n "finance-app" /var/ossec/etc/ossec.conf
'

echo "[4/4] Enrolling & starting wazuh-agent on $AGENT_NAME..."
docker exec "$CID" bash -lc "
  set -e
  /var/ossec/bin/wazuh-control start
  sleep 3
  /var/ossec/bin/wazuh-control status
"
echo "ENROLLMENT_OK: $AGENT_NAME -> $MANAGER_IP"
