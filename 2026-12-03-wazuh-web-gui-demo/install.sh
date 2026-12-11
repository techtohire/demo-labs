#!/usr/bin/env bash
set -euo pipefail

# Official Wazuh 4.14 All-in-One Quickstart + Loopback Lock-Down
# Reference: https://documentation.wazuh.com/current/quickstart.html

WAZUH_MINOR="4.14"
SECRET_FILE="${HOME}/.wazuh-lab.env"

echo "[1/5] Downloading official Wazuh ${WAZUH_MINOR} installation assistant..."
curl -sO "https://packages.wazuh.com/${WAZUH_MINOR}/wazuh-install.sh"

echo "[2/5] Running official Wazuh installation assistant (-a all-in-one)..."
sudo bash ./wazuh-install.sh -a

echo "[3/5] Disabling Wazuh APT repository per official post-install guidance..."
if [ -f /etc/apt/sources.list.d/wazuh.list ]; then
  sudo sed -i 's/^deb /#deb /' /etc/apt/sources.list.d/wazuh.list
  sudo apt-get update -qq
fi

echo "[4/5] Storing lab admin password in mode-600 file (${SECRET_FILE})..."
umask 077
ADMIN_PASS="$(sudo tar -xOf wazuh-install-files.tar wazuh-install-files/wazuh-passwords.txt | awk '/indexer_username: '\''admin'\''/{f=1;next} f && /indexer_password:/{gsub(/'\''/,"",$2); print $2; exit}')"
cat > "${SECRET_FILE}" <<EOF
WAZUH_DASHBOARD_USER=admin
WAZUH_DASHBOARD_PASS=${ADMIN_PASS}
EOF
chmod 600 "${SECRET_FILE}"
unset ADMIN_PASS
echo "Saved credentials to ${SECRET_FILE} (mode 600)."

echo "[5/5] Locking Wazuh Dashboard, Indexer, and Server listeners to 127.0.0.1..."
# Dashboard: 127.0.0.1:443
sudo sed -i 's/^server\.host:.*/server.host: 127.0.0.1/' /etc/wazuh-dashboard/opensearch_dashboards.yml

# Indexer: 127.0.0.1:9200 / 9300
sudo sed -i 's/^network\.host:.*/network.host: "127.0.0.1"/' /etc/wazuh-indexer/opensearch.yml

# Manager API: 127.0.0.1:55000 (Wazuh 4.14 requires an array for host)
if [ -f /var/ossec/api/configuration/api.yaml ]; then
  if grep -q '^host:' /var/ossec/api/configuration/api.yaml; then
    sudo sed -i "s/^host:.*/host: ['127.0.0.1']/" /var/ossec/api/configuration/api.yaml
  else
    printf "\nhost: ['127.0.0.1']\n" | sudo tee -a /var/ossec/api/configuration/api.yaml >/dev/null
  fi
fi

# Manager remote (1514/tcp): bind to 127.0.0.1; authd (1515/tcp): disable for loopback-only single-host lab
sudo python3 - <<'PYEOF'
from pathlib import Path
import re

p = Path('/var/ossec/etc/ossec.conf')
txt = p.read_text(encoding='utf-8')

pat_remote = re.compile(r'(<remote>)(.*?)(</remote>)', re.S)
def repl_remote(m):
    inner = m.group(2)
    if '<local_ip>' in inner:
        inner = re.sub(r'<local_ip>.*?</local_ip>', '<local_ip>127.0.0.1</local_ip>', inner)
    else:
        inner = '\n    <local_ip>127.0.0.1</local_ip>' + inner
    return m.group(1) + inner + m.group(3)
txt = pat_remote.sub(repl_remote, txt, count=1)

pat_auth = re.compile(r'(<auth>)(.*?)(</auth>)', re.S)
def repl_auth(m):
    inner = re.sub(r'\s*<local_ip>.*?</local_ip>', '', m.group(2))
    inner = re.sub(r'<disabled>.*?</disabled>', '<disabled>yes</disabled>', inner)
    return m.group(1) + inner + m.group(3)
txt = pat_auth.sub(repl_auth, txt, count=1)

p.write_text(txt, encoding='utf-8')
PYEOF

sudo systemctl restart wazuh-indexer wazuh-manager wazuh-dashboard
echo "OK: Wazuh services restarted with loopback-only listeners."
