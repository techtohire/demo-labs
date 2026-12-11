#!/usr/bin/env bash
# Official phpIPAM loopback-only installation script for Ubuntu 24.04 LTS
# Official sources:
#   https://phpipam.net/
#   https://phpipam.net/documents/installation/
#   https://github.com/phpipam/phpipam
set -euo pipefail

SECRETS_FILE="${HOME}/.phpipam-lab-secrets"
PHPIPAM_DIR="/var/www/phpipam"
PHPIPAM_REPO="https://github.com/phpipam/phpipam.git"

echo "[1/7] Generating lab-only credentials into mode-600 file (${SECRETS_FILE})..."
umask 077
if [[ ! -f "${SECRETS_FILE}" ]]; then
  DB_PASS="$(openssl rand -base64 24 | tr -dc 'A-Za-z0-9' | head -c 24)"
  ADMIN_PASS="$(openssl rand -base64 24 | tr -dc 'A-Za-z0-9' | head -c 20)"
  cat > "${SECRETS_FILE}" <<EOF
DB_NAME=phpipam
DB_USER=phpipam
DB_PASS=${DB_PASS}
ADMIN_USER=Admin
ADMIN_PASS=${ADMIN_PASS}
EOF
  chmod 600 "${SECRETS_FILE}"
fi
# shellcheck disable=SC1090
source "${SECRETS_FILE}"
echo "      Credentials stored in ${SECRETS_FILE} (mode 600, not printed)."

echo "[2/7] Updating APT and installing Apache, MariaDB, PHP, Git, Composer..."
export DEBIAN_FRONTEND=noninteractive
sudo apt-get update -y
sudo apt-get install -y \
  apache2 mariadb-server mariadb-client \
  php libapache2-mod-php php-cli php-mysql php-gmp php-mbstring \
  php-gd php-curl php-dom php-xml php-ldap php-pear \
  git composer unzip curl openssl

echo "[3/7] Configuring MariaDB for loopback-only (127.0.0.1:3306)..."
sudo tee /etc/mysql/mariadb.conf.d/99-loopback-only.cnf > /dev/null <<'EOF'
[mysqld]
bind-address = 127.0.0.1
port = 3306
EOF
sudo systemctl enable --now mariadb
sudo systemctl restart mariadb

echo "[4/7] Creating phpIPAM database and loopback-only database user..."
sudo mariadb <<SQL
CREATE DATABASE IF NOT EXISTS \`${DB_NAME}\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS '${DB_USER}'@'127.0.0.1' IDENTIFIED BY '${DB_PASS}';
CREATE USER IF NOT EXISTS '${DB_USER}'@'localhost' IDENTIFIED BY '${DB_PASS}';
ALTER USER '${DB_USER}'@'127.0.0.1' IDENTIFIED BY '${DB_PASS}';
ALTER USER '${DB_USER}'@'localhost' IDENTIFIED BY '${DB_PASS}';
GRANT ALL PRIVILEGES ON \`${DB_NAME}\`.* TO '${DB_USER}'@'127.0.0.1';
GRANT ALL PRIVILEGES ON \`${DB_USER}\`.* TO '${DB_USER}'@'localhost';
FLUSH PRIVILEGES;
SQL

echo "[5/7] Cloning official phpIPAM repository (latest official GitHub release)..."
LATEST_TAG="$(curl -fsSL https://api.github.com/repos/phpipam/phpipam/releases/latest | grep -m1 '"tag_name"' | sed -E 's/.*"tag_name": *"([^"]+)".*/\1/' || true)"
if [[ -z "${LATEST_TAG}" ]]; then
  LATEST_TAG="v1.9.2"
fi
echo "      Resolved official tag: ${LATEST_TAG}"

if [[ ! -d "${PHPIPAM_DIR}/.git" ]]; then
  sudo mkdir -p "${PHPIPAM_DIR}"
  sudo git clone --branch "${LATEST_TAG}" --depth 1 --recursive "${PHPIPAM_REPO}" "${PHPIPAM_DIR}"
fi

if [[ -f "${PHPIPAM_DIR}/composer.json" ]]; then
  echo "      Installing PHP dependencies with Composer..."
  sudo COMPOSER_ALLOW_SUPERUSER=1 composer --working-dir="${PHPIPAM_DIR}" install --no-dev --optimize-autoloader --no-interaction
fi

echo "[6/7] Writing phpIPAM config.php pointing to 127.0.0.1..."
if [[ -f "${PHPIPAM_DIR}/config.php.dist" ]]; then
  sudo cp "${PHPIPAM_DIR}/config.php.dist" "${PHPIPAM_DIR}/config.php"
elif [[ -f "${PHPIPAM_DIR}/config.dist.php" ]]; then
  sudo cp "${PHPIPAM_DIR}/config.dist.php" "${PHPIPAM_DIR}/config.php"
fi

sudo php -r '
$f = $argv[1]; $pass = $argv[2];
$c = file_get_contents($f);
$c = preg_replace("/\\\$db\[\x27host\x27\]\s*=\s*\x27[^\x27]*\x27;/", "\$db[\x27host\x27] = \x27127.0.0.1\x27;", $c);
$c = preg_replace("/\\\$db\[\x27user\x27\]\s*=\s*\x27[^\x27]*\x27;/", "\$db[\x27user\x27] = \x27phpipam\x27;", $c);
$c = preg_replace("/\\\$db\[\x27pass\x27\]\s*=\s*\x27[^\x27]*\x27;/", "\$db[\x27pass\x27] = \x27" . addslashes($pass) . "\x27;", $c);
$c = preg_replace("/\\\$db\[\x27name\x27\]\s*=\s*\x27[^\x27]*\x27;/", "\$db[\x27name\x27] = \x27phpipam\x27;", $c);
file_put_contents($f, $c);
' "${PHPIPAM_DIR}/config.php" "${DB_PASS}"

sudo chown -R www-data:www-data "${PHPIPAM_DIR}"
sudo chmod 640 "${PHPIPAM_DIR}/config.php"

echo "[7/7] Configuring Apache2 to listen on 127.0.0.1:80 ONLY..."
DOC_ROOT="${PHPIPAM_DIR}"
if [[ -d "${PHPIPAM_DIR}/public" ]]; then
  DOC_ROOT="${PHPIPAM_DIR}/public"
fi
echo "      DocumentRoot: ${DOC_ROOT}"

sudo tee /etc/apache2/ports.conf > /dev/null <<'EOF'
# Loopback-only listener for isolated phpIPAM lab
Listen 127.0.0.1:80
EOF

sudo tee /etc/apache2/sites-available/phpipam.conf > /dev/null <<EOF
<VirtualHost 127.0.0.1:80>
    ServerName localhost
    DocumentRoot "${DOC_ROOT}"

    <Directory "${DOC_ROOT}">
        Options FollowSymLinks
        AllowOverride All
        Require local
    </Directory>

    ErrorLog \${APACHE_LOG_DIR}/phpipam-error.log
    CustomLog \${APACHE_LOG_DIR}/phpipam-access.log combined
</VirtualHost>
EOF

sudo a2enmod rewrite
sudo a2dissite 000-default.conf || true
sudo a2ensite phpipam.conf
sudo apache2ctl configtest
sudo systemctl enable --now apache2
sudo systemctl restart apache2

echo "=== Install complete ==="
echo "Open http://127.0.0.1/ inside this VM to complete the phpIPAM web setup."
