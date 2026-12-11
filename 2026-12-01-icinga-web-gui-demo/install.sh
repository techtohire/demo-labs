#!/usr/bin/env bash
# Official Icinga 2, Icinga DB, Redis, MariaDB, and Icinga Web installer
# for an isolated Ubuntu 24.04 LTS VM bound strictly to 127.0.0.1 loopback.
# Reference:
#   https://icinga.com/docs/icinga-2/latest/doc/02-installation/02-Ubuntu/
#   https://icinga.com/docs/icinga-web/latest/doc/02-Installation/
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  echo "Run as root (e.g. sudo bash install.sh)." >&2
  exit 1
fi

echo "[1/7] Adding official Icinga Ubuntu package repository..."
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq apt-transport-https wget gnupg lsb-release
# shellcheck disable=SC1091
. /etc/os-release
wget -qO /tmp/icinga-archive-keyring.deb "https://packages.icinga.com/icinga-archive-keyring_latest+ubuntu${VERSION_ID}.deb"
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq /tmp/icinga-archive-keyring.deb
DIST="${UBUNTU_CODENAME}"
cat >/etc/apt/sources.list.d/"${DIST}"-icinga.list <<EOF
deb [signed-by=/usr/share/keyrings/icinga-archive-keyring.gpg] https://packages.icinga.com/ubuntu icinga-${DIST} main
deb-src [signed-by=/usr/share/keyrings/icinga-archive-keyring.gpg] https://packages.icinga.com/ubuntu icinga-${DIST} main
EOF
apt-get update -qq

echo "[2/7] Installing Icinga 2, Monitoring Plugins, Icinga DB, Redis, MariaDB, Apache, and Icinga Web..."
DEBIAN_FRONTEND=noninteractive apt-get install -y \
  icinga2 monitoring-plugins icingadb-redis icingadb \
  mariadb-server apache2 libapache2-mod-php \
  icingaweb2 icingacli icingadb-web \
  php-mysql php-intl php-curl php-mbstring php-xml php-gd php-imagick

echo "[3/7] Configuring Icinga 2 API (loopback-only) and Icinga DB feature..."
icinga2 api setup
if ! grep -q 'bind_host = "127.0.0.1"' /etc/icinga2/features-enabled/api.conf; then
  sed -i 's/object ApiListener "api" {/object ApiListener "api" {\n  bind_host = "127.0.0.1"\n  enforce_filter_expression_permission = true/' /etc/icinga2/features-enabled/api.conf
fi
systemctl enable --now icingadb-redis
icinga2 feature enable icingadb
icinga2 daemon -C
systemctl restart icinga2

echo "[4/7] Generating mode-600 lab secrets in /etc/icinga-lab/secrets.env..."
mkdir -p /etc/icinga-lab
chmod 700 /etc/icinga-lab
ICINGADB_PASS=$(openssl rand -hex 16)
ICINGAWEB_PASS=$(openssl rand -hex 16)
ADMIN_PASS=$(openssl rand -hex 16)
API_PASS=$(awk -F'"' '/password/ {print $2; exit}' /etc/icinga2/conf.d/api-users.conf)

cat >/etc/icinga-lab/secrets.env <<EOF
ICINGADB_DB=icingadb
ICINGADB_USER=icingadb
ICINGADB_PASS=${ICINGADB_PASS}
ICINGAWEB_DB=icingaweb
ICINGAWEB_USER=icingaweb
ICINGAWEB_PASS=${ICINGAWEB_PASS}
ICINGAWEB_ADMIN_USER=icingaadmin
ICINGAWEB_ADMIN_PASS=${ADMIN_PASS}
ICINGA2_API_USER=root
ICINGA2_API_PASS=${API_PASS}
EOF
chmod 600 /etc/icinga-lab/secrets.env

echo "[5/7] Creating MariaDB databases and importing Icinga DB schema..."
systemctl enable --now mariadb
mariadb <<SQL
CREATE DATABASE IF NOT EXISTS icingadb;
CREATE USER IF NOT EXISTS 'icingadb'@'localhost' IDENTIFIED BY '${ICINGADB_PASS}';
ALTER USER 'icingadb'@'localhost' IDENTIFIED BY '${ICINGADB_PASS}';
GRANT ALL PRIVILEGES ON icingadb.* TO 'icingadb'@'localhost';

CREATE DATABASE IF NOT EXISTS icingaweb;
CREATE USER IF NOT EXISTS 'icingaweb'@'localhost' IDENTIFIED BY '${ICINGAWEB_PASS}';
ALTER USER 'icingaweb'@'localhost' IDENTIFIED BY '${ICINGAWEB_PASS}';
GRANT ALL PRIVILEGES ON icingaweb.* TO 'icingaweb'@'localhost';
FLUSH PRIVILEGES;
SQL

ICINGADB_SCHEMA=$(find /usr/share/icingadb -path "*mysql*schema.sql" | head -n 1)
mariadb icingadb < "${ICINGADB_SCHEMA}"

cat >/etc/icingadb/config.yml <<YAML
database:
  type: mysql
  host: 127.0.0.1
  port: 3306
  database: icingadb
  user: icingadb
  password: ${ICINGADB_PASS}
redis:
  host: 127.0.0.1
  port: 6380
YAML
chmod 640 /etc/icingadb/config.yml
chown root:icingadb /etc/icingadb/config.yml || true

echo "[6/7] Adding sample RFC 5737 network lab hosts and starting Icinga DB..."
cat >/etc/icinga2/conf.d/lab-network.conf <<'CONF'
object Host "core-router-01.lab.internal" {
  import "generic-host"
  address = "192.0.2.10"
  check_command = "dummy"
  vars.dummy_state = 0
  vars.dummy_text = "OK - Core router BGP peering healthy (RFC 5737 lab host)"
  vars.os = "Network-OS"
  vars.role = "Core Router"
}

object Service "bgp-sessions" {
  import "generic-service"
  host_name = "core-router-01.lab.internal"
  check_command = "dummy"
  vars.dummy_state = 0
  vars.dummy_text = "OK - 4 of 4 BGP peers Established | peers=4;2;1;0;4"
}

object Service "uplink-latency" {
  import "generic-service"
  host_name = "core-router-01.lab.internal"
  check_command = "dummy"
  vars.dummy_state = 1
  vars.dummy_text = "WARNING - WAN uplink RTT 68.4ms exceeds 50ms threshold | rtt=68.4ms;50;100;0"
}

object Host "edge-fw-01.lab.internal" {
  import "generic-host"
  address = "198.51.100.20"
  check_command = "dummy"
  vars.dummy_state = 0
  vars.dummy_text = "OK - Edge firewall HA active/standby synchronized"
  vars.os = "Firewall-OS"
  vars.role = "Edge Firewall"
}

object Service "vpn-tunnel-branch" {
  import "generic-service"
  host_name = "edge-fw-01.lab.internal"
  check_command = "dummy"
  vars.dummy_state = 2
  vars.dummy_text = "CRITICAL - Branch IPsec tunnel peer 203.0.113.50 down | tunnel_up=0;1;1;0;1"
}

object Service "local-icinga-http" {
  import "generic-service"
  host_name = "edge-fw-01.lab.internal"
  check_command = "http"
  vars.http_address = "127.0.0.1"
  vars.http_uri = "/icingaweb2/authentication/login"
}
CONF
icinga2 daemon -C
systemctl reload icinga2
systemctl enable --now icingadb

echo "[7/7] Binding Apache strictly to 127.0.0.1:80 and creating Icinga Web setup token..."
cat >/etc/apache2/ports.conf <<'EOF'
Listen 127.0.0.1:80
EOF
a2enmod rewrite >/dev/null
systemctl restart apache2

TOKEN=$(icingacli setup token create | awk '{print $NF}')
echo "ICINGAWEB_SETUP_TOKEN=${TOKEN}" >> /etc/icinga-lab/secrets.env
echo "Done. Open http://127.0.0.1:18080/icingaweb2/setup over an SSH loopback tunnel."
