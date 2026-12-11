#!/usr/bin/env bash
# Official Observium Community Edition installer for isolated Ubuntu 24.04 LTS VM.
# Follows https://docs.observium.org/install_debian/ with strict loopback-only binding.
set -euo pipefail

ENV_FILE="${1:-$HOME/.observium-lab.env}"
if [ ! -f "$ENV_FILE" ]; then
    echo "ERROR: Lab secrets file not found: $ENV_FILE" >&2
    echo "Copy sample.env to ~/.observium-lab.env, chmod 600, and set lab-only passwords." >&2
    exit 1
fi

PERM=$(stat -c "%a" "$ENV_FILE")
if [ "$PERM" != "600" ]; then
    echo "ERROR: $ENV_FILE must have mode 600 (found $PERM)." >&2
    exit 1
fi

# shellcheck disable=SC1090
source "$ENV_FILE"

export DEBIAN_FRONTEND=noninteractive

echo "[1/7] Installing official Ubuntu 24.04 LTS dependencies (PHP 8.3, MySQL, Apache, RRDtool, SNMP)..."
sudo apt-get update -qq
sudo apt-get install -y -qq \
    php8.3-cli php8.3-mysql php8.3-gd php8.3-bcmath php8.3-mbstring php8.3-opcache \
    php8.3-curl php-apcu php-pear snmp snmpd fping mysql-client rrdtool subversion \
    whois mtr-tiny ipmitool libvirt-clients python3-mysqldb python3-pymysql \
    python-is-python3 libapache2-mod-php8.3 graphviz imagemagick mysql-server apache2 wget curl

echo "[2/7] Downloading official Observium Community Edition..."
sudo mkdir -p /opt/observium
cd /opt
sudo wget -q -O observium-community-latest.tar.gz http://www.observium.org/observium-community-latest.tar.gz
sudo tar zxf observium-community-latest.tar.gz
sudo rm -f observium-community-latest.tar.gz
cd /opt/observium

echo "[3/7] Creating MySQL database and user (credentials loaded from mode-600 env file)..."
sudo mysql -u root <<SQL
CREATE DATABASE IF NOT EXISTS \`${OBS_DB_NAME}\` DEFAULT CHARACTER SET utf8 COLLATE utf8_general_ci;
CREATE USER IF NOT EXISTS '${OBS_DB_USER}'@'localhost' IDENTIFIED BY '${OBS_DB_PASS}';
ALTER USER '${OBS_DB_USER}'@'localhost' IDENTIFIED BY '${OBS_DB_PASS}';
GRANT ALL PRIVILEGES ON \`${OBS_DB_NAME}\`.* TO '${OBS_DB_USER}'@'localhost';
FLUSH PRIVILEGES;
SQL

echo "[4/7] Configuring /opt/observium/config.php and initializing schema..."
sudo cp -n config.php.default config.php
sudo python3 - "$OBS_DB_USER" "$OBS_DB_PASS" "$OBS_DB_NAME" <<'PY'
import sys, re, pathlib
user, pw, db = sys.argv[1], sys.argv[2], sys.argv[3]
p = pathlib.Path("/opt/observium/config.php")
txt = p.read_text(encoding="utf-8")
txt = re.sub(r"\$config\['db_user'\]\s*=\s*'[^']*';", f"$config['db_user'] = '{user}';", txt)
txt = re.sub(r"\$config\['db_pass'\]\s*=\s*'[^']*';", f"$config['db_pass'] = '{pw}';", txt)
txt = re.sub(r"\$config\['db_name'\]\s*=\s*'[^']*';", f"$config['db_name'] = '{db}';", txt)
p.write_text(txt, encoding="utf-8")
PY
sudo chmod 640 /opt/observium/config.php
sudo chown root:www-data /opt/observium/config.php

sudo ./discovery.php -u
sudo mkdir -p /opt/observium/logs /opt/observium/rrd
sudo chown www-data:www-data /opt/observium/rrd /opt/observium/logs

echo "[5/7] Binding Apache strictly to loopback (127.0.0.1:${OBS_HTTP_PORT:-80})..."
sudo tee /etc/apache2/ports.conf >/dev/null <<EOF
# Loopback-only listener for isolated lab safety
Listen ${OBS_BIND_ADDR:-127.0.0.1}:${OBS_HTTP_PORT:-80}
EOF

sudo tee /etc/apache2/sites-available/000-default.conf >/dev/null <<EOF
<VirtualHost ${OBS_BIND_ADDR:-127.0.0.1}:${OBS_HTTP_PORT:-80}>
    ServerAdmin webmaster@localhost
    DocumentRoot /opt/observium/html
    <FilesMatch \.php$>
        SetHandler application/x-httpd-php
    </FilesMatch>
    <Directory />
        Options FollowSymLinks
        AllowOverride None
    </Directory>
    <Directory /opt/observium/html/>
        DirectoryIndex index.php
        Options Indexes FollowSymLinks MultiViews
        AllowOverride All
        Require all granted
    </Directory>
    ErrorLog \${APACHE_LOG_DIR}/error.log
    LogLevel warn
    CustomLog \${APACHE_LOG_DIR}/access.log combined
    ServerSignature Off
</VirtualHost>
EOF

sudo a2dismod -q mpm_event || true
sudo a2enmod -q mpm_prefork
sudo a2enmod -q php8.3
sudo a2enmod -q rewrite
sudo systemctl enable --now apache2
sudo systemctl restart apache2

echo "[6/7] Configuring loopback-only SNMPd and adding initial admin user + localhost device..."
sudo tee /etc/snmp/snmpd.conf >/dev/null <<EOF
agentAddress udp:127.0.0.1:161
rocommunity ${OBS_SNMP_COMMUNITY} 127.0.0.1
sysLocation Isolated Lab VM
sysContact labadmin@observium-lab.local
EOF
sudo systemctl enable --now snmpd
sudo systemctl restart snmpd

sudo ./adduser.php "${OBS_ADMIN_USER}" "${OBS_ADMIN_PASS}" 10 || true
sudo ./add_device.php localhost "${OBS_SNMP_COMMUNITY}" v2c || true
sudo ./discovery.php -h all
sudo ./poller.php -h all

echo "[7/7] Installing official Observium cron schedule (/etc/cron.d/observium)..."
sudo tee /etc/cron.d/observium >/dev/null <<'EOF'
33  */6   * * *   root    /opt/observium/observium-wrapper discovery >> /dev/null 2>&1
*/5 *     * * *   root    /opt/observium/observium-wrapper discovery --host new >> /dev/null 2>&1
*/5 *     * * *   root    /opt/observium/observium-wrapper poller >> /dev/null 2>&1
13  5     * * *   root    /opt/observium/housekeeping.php -ysel >> /dev/null 2>&1
47  4     * * *   root    /opt/observium/housekeeping.php -yrptb >> /dev/null 2>&1
EOF

echo "Observium installation complete on http://${OBS_BIND_ADDR:-127.0.0.1}:${OBS_HTTP_PORT:-80}/"
