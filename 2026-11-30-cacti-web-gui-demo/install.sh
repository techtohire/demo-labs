#!/usr/bin/env bash
# Official Cacti 1.2.31 installation on Ubuntu 24.04 LTS with loopback-only Apache and snmpd.
# Official references:
#   https://www.cacti.net/
#   https://docs.cacti.net/Installing-Under-Ubuntu-Debian.md
#   https://docs.cacti.net/General-Installing-Instructions.md
set -euo pipefail

CACTI_TAG="release/1.2.31"
CACTI_DIR="/var/www/html/cacti"
SECRET_FILE="/root/.cacti-lab.secret"

if [[ $EUID -ne 0 ]]; then
  echo "Run as root (sudo bash install.sh)." >&2
  exit 1
fi

echo "=== 1. Generate lab-only secrets (mode 600, never printed) ==="
if [[ ! -f "$SECRET_FILE" ]]; then
  umask 077
  DB_PASS="$(openssl rand -base64 24 | tr -dc 'A-Za-z0-9' | head -c 24)"
  ADMIN_PASS="$(openssl rand -base64 24 | tr -dc 'A-Za-z0-9' | head -c 20)!aA1"
  SNMP_COMM="labro$(openssl rand -hex 6)"
  cat > "$SECRET_FILE" <<EOF
CACTI_DB_USER=cactiuser
CACTI_DB_NAME=cacti
CACTI_DB_PASS=${DB_PASS}
CACTI_ADMIN_PASS=${ADMIN_PASS}
SNMP_RO_COMMUNITY=${SNMP_COMM}
EOF
  chmod 600 "$SECRET_FILE"
fi
# shellcheck source=/dev/null
source "$SECRET_FILE"
echo "Secrets stored in ${SECRET_FILE} (mode 600)."

echo "=== 2. Install official Ubuntu 24.04 packages for Cacti 1.2.31 ==="
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y \
  apache2 libapache2-mod-php mariadb-server rrdtool snmp snmpd git cron \
  php-cli php-mysql php-snmp php-xml php-mbstring php-gd php-gmp php-zip php-ldap php-intl

PHP_VER="$(php -r 'echo PHP_MAJOR_VERSION.".".PHP_MINOR_VERSION;')"
echo "Detected official Ubuntu PHP version: ${PHP_VER}"

echo "=== 3. Tune PHP and MariaDB per official Cacti 1.2.x requirements ==="
cat > "/etc/php/${PHP_VER}/apache2/conf.d/99-cacti.ini" <<'EOF'
memory_limit = 512M
max_execution_time = 60
date.timezone = UTC
EOF
cp "/etc/php/${PHP_VER}/apache2/conf.d/99-cacti.ini" "/etc/php/${PHP_VER}/cli/conf.d/99-cacti.ini"

cat > /etc/mysql/mariadb.conf.d/99-cacti.cnf <<'EOF'
[mysqld]
bind-address = 127.0.0.1
character-set-server = utf8mb4
collation-server = utf8mb4_unicode_ci
max_heap_table_size = 128M
tmp_table_size = 128M
join_buffer_size = 128M
innodb_buffer_pool_size = 512M
innodb_doublewrite = OFF
innodb_flush_log_at_timeout = 3
innodb_read_io_threads = 32
innodb_write_io_threads = 16
innodb_buffer_pool_instances = 1
innodb_io_capacity = 5000
innodb_io_capacity_max = 10000
EOF

echo "=== 4. Bind Apache strictly to 127.0.0.1:80 ==="
cat > /etc/apache2/ports.conf <<'EOF'
Listen 127.0.0.1:80
EOF

cat > /etc/apache2/sites-available/000-default.conf <<'EOF'
<VirtualHost 127.0.0.1:80>
    ServerAdmin webmaster@localhost
    DocumentRoot /var/www/html

    <Directory /var/www/html/cacti>
        Options +FollowSymLinks
        AllowOverride None
        Require local
    </Directory>

    ErrorLog ${APACHE_LOG_DIR}/error.log
    CustomLog ${APACHE_LOG_DIR}/access.log combined
</VirtualHost>
EOF

echo "=== 5. Bind snmpd strictly to 127.0.0.1:161 (loopback-only) ==="
cat > /etc/snmp/snmpd.conf <<EOF
sysLocation    Isolated Cacti Lab VM
sysContact     labadmin@lab.internal
sysServices    72
agentaddress   127.0.0.1:161
view           labAll included .1
rocommunity    ${SNMP_RO_COMMUNITY} 127.0.0.1 -V labAll
EOF
chmod 640 /etc/snmp/snmpd.conf

systemctl enable --now apache2 mariadb cron snmpd
systemctl restart mariadb apache2 snmpd

echo "=== 6. Clone official Cacti ${CACTI_TAG} source ==="
if [[ ! -d "$CACTI_DIR" ]]; then
  git clone --branch "${CACTI_TAG}" --depth 1 https://github.com/Cacti/cacti.git "$CACTI_DIR"
fi

echo "=== 7. Create Cacti database, timezone tables, and schema ==="
mariadb -u root <<EOF
CREATE DATABASE IF NOT EXISTS ${CACTI_DB_NAME} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS '${CACTI_DB_USER}'@'localhost' IDENTIFIED BY '${CACTI_DB_PASS}';
ALTER USER '${CACTI_DB_USER}'@'localhost' IDENTIFIED BY '${CACTI_DB_PASS}';
GRANT ALL PRIVILEGES ON ${CACTI_DB_NAME}.* TO '${CACTI_DB_USER}'@'localhost';
GRANT SELECT ON mysql.time_zone_name TO '${CACTI_DB_USER}'@'localhost';
FLUSH PRIVILEGES;
EOF

mariadb-tzinfo-to-sql /usr/share/zoneinfo 2>/dev/null | mariadb -u root mysql
if [[ "$(mariadb -u root -N -e "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='${CACTI_DB_NAME}';")" == "0" ]]; then
  mariadb -u root "${CACTI_DB_NAME}" < "${CACTI_DIR}/cacti.sql"
fi

echo "=== 8. Configure include/config.php and permissions ==="
cp "${CACTI_DIR}/include/config.php.dist" "${CACTI_DIR}/include/config.php"
python3 - <<PY
from pathlib import Path
p = Path("${CACTI_DIR}/include/config.php")
txt = p.read_text()
txt = txt.replace("\$database_password = 'cactiuser';", "\$database_password = '${CACTI_DB_PASS}';")
txt = txt.replace("//\$url_path = '/cacti/';", "\$url_path = '/cacti/';")
p.write_text(txt)
PY

chown root:www-data "${CACTI_DIR}/include/config.php"
chmod 640 "${CACTI_DIR}/include/config.php"
chown -R www-data:www-data "${CACTI_DIR}/rra" "${CACTI_DIR}/log" "${CACTI_DIR}/cache" \
  "${CACTI_DIR}/resource/snmp_queries" "${CACTI_DIR}/resource/script_server" \
  "${CACTI_DIR}/resource/script_queries" "${CACTI_DIR}/scripts"
chmod -R u+rwX,go-rwx "${CACTI_DIR}/rra" "${CACTI_DIR}/log" "${CACTI_DIR}/cache"

# Ensure CSRF secret path is writable for first-run installer
touch "${CACTI_DIR}/include/vendor/csrf/csrf-secret.php" 2>/dev/null || true
chown www-data:www-data "${CACTI_DIR}/include/vendor/csrf/csrf-secret.php" 2>/dev/null || true

echo "=== 9. Configure Cacti 5-minute poller cron ==="
cat > /etc/cron.d/cacti <<'EOF'
*/5 * * * * www-data /usr/bin/php /var/www/html/cacti/poller.php >/dev/null 2>&1
EOF
chmod 644 /etc/cron.d/cacti

echo "=== Done! Open http://127.0.0.1/cacti/ inside this VM ==="
