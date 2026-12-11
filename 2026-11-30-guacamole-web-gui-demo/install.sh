#!/usr/bin/env bash
set -euo pipefail

# Official Apache Guacamole 1.6.0 isolated loopback lab installer
# Run inside the isolated Ubuntu 24.04 LTS VM (never on the Windows host).
# Official docs: https://guacamole.apache.org/doc/gug/guacamole-docker.html

LAB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$LAB_DIR"

echo "[1/6] Checking Docker Engine and Compose..."
if ! command -v docker >/dev/null 2>&1; then
  sudo apt-get update -qq
  sudo apt-get install -y docker.io docker-compose-v2 curl openssh-server
  sudo systemctl enable --now docker ssh
fi

echo "[2/6] Pulling official Apache Guacamole 1.6.0 images..."
sudo docker pull guacamole/guacd:1.6.0
sudo docker pull guacamole/guacamole:1.6.0

echo "[3/6] Preparing loopback-only Tomcat server.xml (127.0.0.1:8080)..."
mkdir -p "$LAB_DIR/config" "$LAB_DIR/secrets"
chmod 700 "$LAB_DIR/secrets"

TMP_CID="$(sudo docker create guacamole/guacamole:1.6.0)"
sudo docker cp "${TMP_CID}:/usr/local/tomcat/conf/server.xml" "$LAB_DIR/config/server.xml"
sudo docker rm "$TMP_CID" >/dev/null
sudo chown "$(id -u):$(id -g)" "$LAB_DIR/config/server.xml"

python3 - "$LAB_DIR/config/server.xml" <<'PY'
import sys, re
p = sys.argv[1]
txt = open(p, encoding="utf-8").read()
if 'address="127.0.0.1"' not in txt:
    txt, n = re.subn(
        r'(<Connector\s+port="8080")',
        r'\1 address="127.0.0.1"',
        txt,
        count=1,
    )
    assert n == 1, "Failed to patch HTTP 8080 Connector in server.xml"
    open(p, "w", encoding="utf-8").write(txt)
PY

echo "[4/6] Creating isolated local SSH target user (guaclab) for loopback-only SSH..."
if ! id -u guaclab >/dev/null 2>&1; then
  sudo useradd -m -s /bin/bash guaclab
fi

LAB_WEB_USER="guacadmin-lab"
LAB_WEB_PASS="$(openssl rand -base64 18 | tr -dc 'A-Za-z0-9' | head -c 16)"
LAB_SSH_PASS="$(openssl rand -base64 18 | tr -dc 'A-Za-z0-9' | head -c 16)"
LAB_WEB_MD5="$(printf '%s' "$LAB_WEB_PASS" | md5sum | awk '{print $1}')"

printf 'guaclab:%s\n' "$LAB_SSH_PASS" | sudo chpasswd

sudo tee /etc/ssh/sshd_config.d/99-guaclab-loopback.conf >/dev/null <<'EOF'
# Allow password auth ONLY from 127.0.0.1 for the isolated guaclab user
Match User guaclab Address 127.0.0.1
    PasswordAuthentication yes
    KbdInteractiveAuthentication no
    AllowTcpForwarding no
    X11Forwarding no
EOF
sudo systemctl reload ssh || sudo systemctl restart ssh

echo "[5/6] Generating mode-600 lab credentials and user-mapping.xml (excluded by .gitignore)..."
umask 077
cat > "$LAB_DIR/secrets/lab-credentials.env" <<EOF
GUAC_URL=http://127.0.0.1:8080/guacamole/
GUAC_USER=${LAB_WEB_USER}
GUAC_PASS=${LAB_WEB_PASS}
GUAC_SSH_USER=guaclab
GUAC_SSH_PASS=${LAB_SSH_PASS}
EOF
chmod 600 "$LAB_DIR/secrets/lab-credentials.env"

cat > "$LAB_DIR/config/user-mapping.xml" <<EOF
<user-mapping>
    <authorize username="${LAB_WEB_USER}"
               password="${LAB_WEB_MD5}"
               encoding="md5">
        <connection name="Local Lab Shell (127.0.0.1 SSH)">
            <protocol>ssh</protocol>
            <param name="hostname">127.0.0.1</param>
            <param name="port">22</param>
            <param name="username">guaclab</param>
            <param name="password">${LAB_SSH_PASS}</param>
            <param name="color-scheme">black-white</param>
            <param name="font-size">14</param>
        </connection>
        <connection name="Local Lab Diagnostics (127.0.0.1 SSH)">
            <protocol>ssh</protocol>
            <param name="hostname">127.0.0.1</param>
            <param name="port">22</param>
            <param name="username">guaclab</param>
            <param name="password">${LAB_SSH_PASS}</param>
            <param name="color-scheme">black-white</param>
            <param name="font-size">14</param>
        </connection>
    </authorize>
</user-mapping>
EOF
chmod 600 "$LAB_DIR/config/user-mapping.xml"
# Official guacamole/guacamole:1.6.0 runs as UID 1001 (guacamole)
sudo chown 1001:1001 "$LAB_DIR/config/user-mapping.xml"

echo "[6/6] Starting Apache Guacamole 1.6.0 services on 127.0.0.1 only..."
sudo docker compose up -d

for i in $(seq 1 30); do
  if curl -fsS -o /dev/null http://127.0.0.1:8080/guacamole/; then
    echo "Apache Guacamole is ready at http://127.0.0.1:8080/guacamole/"
    echo "Lab credentials stored in mode-600 secrets/lab-credentials.env (not echoed)."
    exit 0
  fi
  sleep 2
done

echo "ERROR: Timed out waiting for http://127.0.0.1:8080/guacamole/" >&2
exit 1
