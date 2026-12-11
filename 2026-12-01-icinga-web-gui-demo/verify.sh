#!/usr/bin/env bash
# Verify Icinga 2, Icinga DB, Redis, MariaDB, Apache, and loopback-only bindings.
set -euo pipefail

echo "=== 1. System & Product Versions ==="
lsb_release -ds
icinga2 --version 2>/dev/null | grep -E 'icinga2 -'
icingadb --version | sed -n '1p'
dpkg-query -W -f='icingaweb2: ${Version}\n' icingaweb2
dpkg-query -W -f='icingadb-web: ${Version}\n' icingadb-web
dpkg-query -W -f='icingadb-redis: ${Version}\n' icingadb-redis
dpkg-query -W -f='apache2: ${Version}\n' apache2
dpkg-query -W -f='mariadb-server: ${Version}\n' mariadb-server
php -v | sed -n '1p'

echo ""
echo "=== 2. Service Health ==="
for svc in icinga2 icingadb icingadb-redis mariadb apache2; do
  state=$(systemctl is-active "${svc}" || true)
  printf "  %-16s : %s\n" "${svc}" "${state}"
done

echo ""
echo "=== 3. Loopback-Only Listener Check (ss -tlnp) ==="
LISTENERS=$(sudo ss -tlnp | grep -E ':(80|3306|5665|6380)\b')
echo "${LISTENERS}"
if echo "${LISTENERS}" | awk '{print $4}' | grep -qvE '^(127\.0\.0\.1|\[::1\]):'; then
  echo "ERROR: Non-loopback listener detected!" >&2
  exit 1
else
  echo "PASS: All Icinga, database, Redis, and web listeners are strictly bound to loopback."
fi

echo ""
echo "=== 4. Local HTTP Check (127.0.0.1:80/icingaweb2/authentication/login) ==="
HTTP_CODE=$(curl -sS -o /dev/null -w '%{http_code}' http://127.0.0.1/icingaweb2/authentication/login)
echo "HTTP status: ${HTTP_CODE}"
[[ "${HTTP_CODE}" == "200" || "${HTTP_CODE}" == "302" ]]

echo ""
echo "=== 5. Secrets File Permissions ==="
sudo stat -c '%a %U:%G %n' /etc/icinga-lab/secrets.env
