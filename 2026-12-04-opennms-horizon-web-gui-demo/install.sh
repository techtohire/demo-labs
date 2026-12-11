#!/usr/bin/env bash
# Official OpenNMS Horizon Core install on Ubuntu 24.04 LTS
# - Creates isolated lab-only bridge br-lab (10.77.0.1/24) + 4 lab namespaces
# - Installs official OpenNMS Horizon packages + jrrd2 + rrdtool + PostgreSQL + OpenJDK 21
# - Binds web UI strictly to loopback (127.0.0.1:8980) with UFW defense-in-depth
# - Limits discovery strictly to 10.77.0.11 - 10.77.0.14 (never scans external LANs)
set -euo pipefail

echo "[1/6] Installing prerequisite packages..."
sudo DEBIAN_FRONTEND=noninteractive apt-get update
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y \
  curl gnupg ca-certificates snmpd snmp ufw postgresql openjdk-21-jdk-headless
sudo systemctl disable --now snmpd || true

echo "[2/6] Creating isolated lab bridge br-lab (10.77.0.1/24) and 4 lab namespaces..."
sudo ip link del br-lab 2>/dev/null || true
sudo ip link add name br-lab type bridge
sudo ip addr add 10.77.0.1/24 dev br-lab
sudo ip link set br-lab up
sudo sysctl -w net.ipv4.ip_forward=0 >/dev/null

declare -A DEVICES=(
  [lab-core-01]="10.77.0.11"
  [lab-dist-01]="10.77.0.12"
  [lab-edge-01]="10.77.0.13"
  [lab-app-01]="10.77.0.14"
)

sudo mkdir -p /var/lib/lab-devices /run/lab-devices

for dev in lab-core-01 lab-dist-01 lab-edge-01 lab-app-01; do
  ip_addr="${DEVICES[$dev]}"
  short="${dev#lab-}"
  veth_host="vh-${short}"
  veth_ns="vn-${short}"

  sudo systemctl stop "lab-http-${dev}.service" 2>/dev/null || true
  sudo systemctl reset-failed "lab-http-${dev}.service" 2>/dev/null || true
  if [ -f "/run/lab-devices/${dev}.snmpd.pid" ]; then
    sudo kill "$(cat /run/lab-devices/${dev}.snmpd.pid)" 2>/dev/null || true
  fi
  sudo ip netns del "$dev" 2>/dev/null || true
  sudo ip link del "$veth_host" 2>/dev/null || true

  sudo ip netns add "$dev"
  sudo ip link add "$veth_host" type veth peer name "$veth_ns"
  sudo ip link set "$veth_host" master br-lab
  sudo ip link set "$veth_host" up
  sudo ip link set "$veth_ns" netns "$dev"

  sudo ip netns exec "$dev" ip link set lo up
  sudo ip netns exec "$dev" ip addr add "${ip_addr}/24" dev "$veth_ns"
  sudo ip netns exec "$dev" ip link set "$veth_ns" up
  sudo ip netns exec "$dev" ip route add default via 10.77.0.1

  cat << SNMPEOF | sudo tee "/var/lib/lab-devices/${dev}.snmpd.conf" >/dev/null
agentAddress udp:${ip_addr}:161
rocommunity lab-ro 10.77.0.0/24
sysName ${dev}.lab.local
sysLocation Isolated-Lab-Bridge-10.77.0.0/24
sysContact netops@lab.local
SNMPEOF

  sudo ip netns exec "$dev" /usr/sbin/snmpd -C -c "/var/lib/lab-devices/${dev}.snmpd.conf" -p "/run/lab-devices/${dev}.snmpd.pid" </dev/null >/dev/null 2>&1

  sudo mkdir -p "/var/lib/lab-devices/www-${dev}"
  cat << HTMLEOF | sudo tee "/var/lib/lab-devices/www-${dev}/index.html" >/dev/null
<!doctype html><html><body><h1>${dev}</h1><p>IP: ${ip_addr} (Isolated Lab Bridge)</p></body></html>
HTMLEOF
  sudo systemd-run --quiet --unit="lab-http-${dev}" --working-directory="/var/lib/lab-devices/www-${dev}" \
    /usr/sbin/ip netns exec "$dev" /usr/bin/python3 -m http.server 80 --bind "${ip_addr}"
done

echo "[3/6] Adding official OpenNMS GPG key and apt repository..."
curl -fsSL https://debian.opennms.org/OPENNMS-GPG-KEY | sudo gpg --yes --dearmor -o /usr/share/keyrings/opennms.gpg
echo "deb [signed-by=/usr/share/keyrings/opennms.gpg] https://debian.opennms.org stable main" | sudo tee /etc/apt/sources.list.d/opennms.list >/dev/null
sudo apt-get update

echo "[4/6] Installing official OpenNMS Horizon packages, jrrd2, and rrdtool..."
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y opennms jrrd2 rrdtool
sudo apt-mark hold libopennms-java libopennmsdeps-java opennms-common opennms-db

echo "[5/6] Configuring PostgreSQL and initializing OpenNMS Horizon schema..."
sudo install -d -m 700 /root/.opennms-lab
if [ ! -f /root/.opennms-lab/db.env ]; then
  DB_PASS=$(openssl rand -hex 16)
  printf 'OPENNMS_DB_PASS=%s\n' "$DB_PASS" | sudo tee /root/.opennms-lab/db.env >/dev/null
  sudo chmod 600 /root/.opennms-lab/db.env
fi

sudo bash -c '
set -euo pipefail
source /root/.opennms-lab/db.env
sudo -u postgres psql -v ON_ERROR_STOP=1 >/dev/null <<SQL
ALTER USER postgres WITH PASSWORD '\''${OPENNMS_DB_PASS}'\'';
DO \$\$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '\''opennms'\'') THEN
    CREATE ROLE opennms WITH LOGIN PASSWORD '\''${OPENNMS_DB_PASS}'\'';
  ELSE
    ALTER ROLE opennms WITH PASSWORD '\''${OPENNMS_DB_PASS}'\'';
  END IF;
END
\$\$;
SQL
sudo -u postgres psql -tc "SELECT 1 FROM pg_database WHERE datname = '\''opennms'\''" | grep -q 1 || \
  sudo -u postgres createdb -E UTF8 -O opennms opennms
'

sudo python3 - <<'PY'
import pathlib, xml.etree.ElementTree as ET
env = dict(line.strip().split('=', 1) for line in pathlib.Path('/root/.opennms-lab/db.env').read_text().splitlines() if '=' in line)
pw = env['OPENNMS_DB_PASS']
p = pathlib.Path('/opt/opennms/etc/opennms-datasources.xml')
tree = ET.parse(p)
for ds in tree.getroot().findall('jdbc-data-source'):
    if ds.get('name') == 'opennms':
        ds.set('user-name', 'opennms')
        ds.set('password', pw)
    elif ds.get('name') == 'opennms-admin':
        ds.set('user-name', 'postgres')
        ds.set('password', pw)
tree.write(p, encoding='utf-8', xml_declaration=True)
PY

sudo /opt/opennms/bin/fix-permissions >/dev/null
sudo /opt/opennms/bin/runjava -s
(cd /tmp && sudo /opt/opennms/bin/install -dis)

echo "[6/6] Applying loopback-only web UI (127.0.0.1:8980), lab-only discovery, and UFW..."
sudo mkdir -p /opt/opennms/etc/opennms.properties.d
cat << 'EOF' | sudo tee /opt/opennms/etc/opennms.properties.d/01-loopback-ui.properties >/dev/null
org.opennms.netmgt.jetty.host = 127.0.0.1
org.opennms.netmgt.jetty.port = 8980
EOF

cat << 'EOF' | sudo tee /opt/opennms/etc/snmp-config.xml >/dev/null
<?xml version="1.0" encoding="UTF-8"?>
<snmp-config xmlns="http://xmlns.opennms.org/xsd/config/snmp" retry="1" timeout="1800" read-community="lab-ro" version="v2c">
    <definition version="v2c" read-community="lab-ro">
        <range begin="10.77.0.1" end="10.77.0.254"/>
    </definition>
</snmp-config>
EOF

cat << 'EOF' | sudo tee /opt/opennms/etc/discovery-configuration.xml >/dev/null
<?xml version="1.0" encoding="UTF-8"?>
<discovery-configuration xmlns="http://xmlns.opennms.org/xsd/config/discovery"
                         packets-per-second="1"
                         initial-sleep-time="5000" restart-sleep-time="60000"
                         retries="1" timeout="2000">
    <specific foreign-source="selfmonitor" retries="1" timeout="2000">127.0.0.1</specific>
    <include-range>
        <begin>10.77.0.11</begin>
        <end>10.77.0.14</end>
    </include-range>
</discovery-configuration>
EOF

sudo chown -R opennms:opennms /opt/opennms/etc/opennms.properties.d /opt/opennms/etc/snmp-config.xml /opt/opennms/etc/discovery-configuration.xml

sudo ufw --force reset >/dev/null
sudo ufw default deny incoming >/dev/null
sudo ufw default allow outgoing >/dev/null
sudo ufw allow 22/tcp >/dev/null
sudo ufw allow in on br-lab >/dev/null
sudo ufw deny in on eth0 to any port 8980 proto tcp >/dev/null
sudo ufw --force enable

sudo systemctl enable --now opennms
echo "OpenNMS Horizon installation complete. Open http://127.0.0.1:8980/opennms over an SSH loopback tunnel."
