#!/usr/bin/env bash
set -euo pipefail

echo "=== [pf-init] Bootstrapping PacketFence v15.2.0 shared volumes and MariaDB schema ==="

PF_DIR="/usr/local/pf"
SEED_DIR="/opt/pf-seed"
LAB_CFG="/opt/lab-config"

mkdir -p \
  "${PF_DIR}/conf/ssl" \
  "${PF_DIR}/conf/caddy-services/api.conf.d" \
  "${PF_DIR}/conf/httpd.conf.d" \
  "${PF_DIR}/conf/log.conf.d" \
  "${PF_DIR}/conf/radiusd" \
  "${PF_DIR}/raddb/certs" \
  "${PF_DIR}/var/conf/httpd.conf.d" \
  "${PF_DIR}/var/run" \
  "${PF_DIR}/var/control" \
  "${PF_DIR}/var/pfperl-api" \
  "${PF_DIR}/var/ssl_mutex" \
  "${PF_DIR}/var/tt_compile_cache" \
  "${PF_DIR}/logs" \
  "/usr/local/fingerbank/conf" \
  "/usr/local/fingerbank/db"

# 1. Seed base conf/ and raddb/ from official v15.2.0 archive (non-destructive for existing custom files,
#    always syncing defaults and templates so upgrades/restarts stay clean).
cp -a "${SEED_DIR}/conf/." "${PF_DIR}/conf/"
cp -a "${SEED_DIR}/raddb/." "${PF_DIR}/raddb/"

# Materialize .example files that PacketFence services expect at non-.example paths
while IFS= read -r -d '' exfile; do
  target="${exfile%.example}"
  if [ ! -e "${target}" ]; then
    cp -a "${exfile}" "${target}"
  fi
done < <(find "${PF_DIR}/conf" -type f -name '*.example' -print0)

# Ensure version markers exist
echo "15.2.0" > "${PF_DIR}/conf/currently-at"
if [ ! -f "${PF_DIR}/conf/pf-release" ]; then
  echo "PacketFence 15.2.0" > "${PF_DIR}/conf/pf-release"
fi

# 2. Overlay synthetic lab configs from /opt/lab-config
for f in pf.conf pfconfig.conf chi.conf pfqueue.conf roles.conf switches.conf authentication.conf profiles.conf; do
  if [ -f "${LAB_CFG}/${f}" ]; then
    cp -f "${LAB_CFG}/${f}" "${PF_DIR}/conf/${f}"
  fi
done

# Ensure networks.conf exists (empty is valid for VLAN-only lab without host inline interfaces)
touch "${PF_DIR}/conf/networks.conf"
touch "${PF_DIR}/conf/cluster.conf"
touch "${PF_DIR}/conf/floating_network_device.conf"
touch "${PF_DIR}/conf/realm.conf"
touch "${PF_DIR}/conf/adminroles.conf"

# 3. Generate Admin htpasswd file (admin / LabAdminPass2026!)
htpasswd -nbm "admin" "LabAdminPass2026!" > "${PF_DIR}/conf/admin.conf"

# 4. Generate system_init_key, unified_api_system_pass, and local_secret if absent
if [ ! -s "${PF_DIR}/conf/system_init_key" ]; then
  openssl rand -hex 32 > "${PF_DIR}/conf/system_init_key"
fi
if [ ! -s "${PF_DIR}/conf/unified_api_system_pass" ]; then
  openssl rand -hex 32 | tr -d '\n' > "${PF_DIR}/conf/unified_api_system_pass"
fi
if [ ! -s "${PF_DIR}/conf/local_secret" ]; then
  openssl rand -hex 32 | tr -d '\n' > "${PF_DIR}/conf/local_secret"
fi

# 5. Generate self-signed TLS certs for Admin UI, API frontend, and Captive Portal
if [ ! -f "${PF_DIR}/conf/ssl/server.pem" ]; then
  openssl req -x509 -nodes -newkey rsa:2048 \
    -keyout "${PF_DIR}/conf/ssl/server.key" \
    -out "${PF_DIR}/conf/ssl/server.crt" \
    -days 825 \
    -subj "/CN=packetfence.lab.example/O=PacketFence NAC Lab/C=US" \
    -addext "subjectAltName=DNS:packetfence.lab.example,DNS:localhost,DNS:api-frontend,DNS:haproxy-admin,DNS:haproxy-portal,IP:127.0.0.1" \
    2>/dev/null
  cat "${PF_DIR}/conf/ssl/server.crt" "${PF_DIR}/conf/ssl/server.key" > "${PF_DIR}/conf/ssl/server.pem"
  chmod 640 "${PF_DIR}/conf/ssl/server.key" "${PF_DIR}/conf/ssl/server.pem"
fi

# 6. Generate FreeRADIUS EAP TLS certs if absent
if [ ! -f "${PF_DIR}/raddb/certs/server.pem" ]; then
  openssl req -x509 -nodes -newkey rsa:2048 \
    -keyout "${PF_DIR}/raddb/certs/ca.key" \
    -out "${PF_DIR}/raddb/certs/ca.pem" \
    -days 825 \
    -subj "/CN=PacketFence Lab CA/O=PacketFence NAC Lab/C=US" \
    2>/dev/null
  openssl req -nodes -newkey rsa:2048 \
    -keyout "${PF_DIR}/raddb/certs/server.key" \
    -out "${PF_DIR}/raddb/certs/server.csr" \
    -subj "/CN=radius.lab.example/O=PacketFence NAC Lab/C=US" \
    2>/dev/null
  openssl x509 -req \
    -in "${PF_DIR}/raddb/certs/server.csr" \
    -CA "${PF_DIR}/raddb/certs/ca.pem" \
    -CAkey "${PF_DIR}/raddb/certs/ca.key" \
    -CAcreateserial \
    -out "${PF_DIR}/raddb/certs/server.crt" \
    -days 825 \
    2>/dev/null
  cat "${PF_DIR}/raddb/certs/server.crt" "${PF_DIR}/raddb/certs/server.key" > "${PF_DIR}/raddb/certs/server.pem"
  cp -f "${PF_DIR}/raddb/certs/ca.pem" "${PF_DIR}/raddb/certs/ca.crt"
  if [ ! -f "${PF_DIR}/raddb/certs/dh" ]; then
    openssl dhparam -out "${PF_DIR}/raddb/certs/dh" 1024 2>/dev/null
  fi
  rm -f "${PF_DIR}/raddb/certs/server.csr"
fi

# 7. Ensure minimal fingerbank config exists so Perl modules don't fail if fingerbank isn't registered
if [ ! -f "/usr/local/fingerbank/conf/fingerbank.conf" ]; then
  cat > "/usr/local/fingerbank/conf/fingerbank.conf" <<'EOF'
[upstream]
api_key=
host=api.fingerbank.org
port=443
use_https=enabled
EOF
fi
touch /usr/local/fingerbank/db/fingerbank_Local.db

# 8. Wait for MariaDB and initialize PacketFence v15.2.0 database schema + lab fixtures
DB_HOST="${PF_MYSQL_HOST:-mariadb}"
DB_PORT="${PF_MYSQL_PORT:-3306}"
DB_NAME="${PF_MYSQL_DB:-pf}"
DB_USER="${PF_MYSQL_USER:-pf}"
DB_PASS="${PF_MYSQL_PASS:-LabPfDbPass2026!}"
DB_ROOT_PASS="${MARIADB_ROOT_PASSWORD:-LabRootDbPass2026!}"

echo "[pf-init] Waiting for MariaDB at ${DB_HOST}:${DB_PORT}..."
for i in $(seq 1 60); do
  if mariadb --skip-ssl -h "${DB_HOST}" -P "${DB_PORT}" -u root -p"${DB_ROOT_PASS}" -e "SELECT 1" >/dev/null 2>&1; then
    break
  fi
  sleep 2
done

# Ensure pf user has full privileges from any container IP on pf-net
mariadb --skip-ssl -h "${DB_HOST}" -P "${DB_PORT}" -u root -p"${DB_ROOT_PASS}" <<SQL
CREATE DATABASE IF NOT EXISTS \`${DB_NAME}\` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
CREATE USER IF NOT EXISTS '${DB_USER}'@'%' IDENTIFIED BY '${DB_PASS}';
ALTER USER '${DB_USER}'@'%' IDENTIFIED BY '${DB_PASS}';
GRANT ALL PRIVILEGES ON \`${DB_NAME}\`.* TO '${DB_USER}'@'%';
GRANT SUPER, PROCESS, REPLICATION CLIENT ON *.* TO '${DB_USER}'@'%';
FLUSH PRIVILEGES;
SQL

# Load schema if 'node' table does not exist yet
TABLE_EXISTS=$(mariadb --skip-ssl -N -B -h "${DB_HOST}" -P "${DB_PORT}" -u "${DB_USER}" -p"${DB_PASS}" "${DB_NAME}" \
  -e "SHOW TABLES LIKE 'node';" 2>/dev/null || true)

if [ "${TABLE_EXISTS}" != "node" ]; then
  SCHEMA_SQL=$(ls -1 "${PF_DIR}/db"/pf-schema-*.sql | sort -V | tail -n 1)
  echo "[pf-init] Loading PacketFence schema from ${SCHEMA_SQL}..."
  mariadb --skip-ssl -h "${DB_HOST}" -P "${DB_PORT}" -u root -p"${DB_ROOT_PASS}" "${DB_NAME}" < "${SCHEMA_SQL}"
else
  echo "[pf-init] PacketFence schema already initialized in database '${DB_NAME}'."
fi

# 9. Seed canonical synthetic lab fixtures (matching testdata/fixtures.json)
echo "[pf-init] Seeding canonical lab fixtures (roles, labuser1, registered & unregistered nodes)..."
mariadb --skip-ssl -h "${DB_HOST}" -P "${DB_PORT}" -u "${DB_USER}" -p"${DB_PASS}" "${DB_NAME}" <<'SQL'
INSERT INTO node_category (name, max_nodes_per_pid, notes)
VALUES
  ('default',      0, 'Default fallback VLAN role (VLAN 10)'),
  ('registration', 0, 'Unregistered device registration role (VLAN 20)'),
  ('isolation',    0, 'Quarantine / isolation role (VLAN 30)'),
  ('corp-staff',   0, 'Synthetic corporate staff role (VLAN 100)'),
  ('guest',        0, 'Synthetic guest access role (VLAN 200)')
ON DUPLICATE KEY UPDATE
  max_nodes_per_pid = VALUES(max_nodes_per_pid),
  notes = VALUES(notes);

INSERT INTO person (pid, firstname, lastname, email, notes)
VALUES
  ('labuser1', 'Lab', 'UserOne', 'labuser1@lab.example', 'Department: NetOps-Lab (synthetic lab user)')
ON DUPLICATE KEY UPDATE
  firstname = VALUES(firstname),
  lastname  = VALUES(lastname),
  email     = VALUES(email),
  notes     = VALUES(notes);

INSERT INTO password (pid, password, valid_from, expiration, access_duration, access_level, category, unregdate)
VALUES (
  'labuser1',
  'LabUserPass2026!',
  '2020-01-01 00:00:00',
  '2035-01-01 00:00:00',
  '1D',
  'NONE',
  (SELECT category_id FROM node_category WHERE name = 'corp-staff'),
  '2030-01-01 00:00:00'
)
ON DUPLICATE KEY UPDATE
  password        = VALUES(password),
  valid_from      = VALUES(valid_from),
  expiration      = VALUES(expiration),
  access_duration = VALUES(access_duration),
  access_level    = VALUES(access_level),
  category        = VALUES(category),
  unregdate       = VALUES(unregdate);

INSERT INTO node (mac, pid, category_id, detect_date, regdate, unregdate, status, computername, notes, voip)
VALUES (
  '02:00:00:10:00:01',
  'labuser1',
  (SELECT category_id FROM node_category WHERE name = 'corp-staff'),
  NOW(),
  NOW(),
  '2030-01-01 00:00:00',
  'reg',
  'ws-corp-01.lab.example',
  'Registered corporate workstation fixture mapped to corp-staff VLAN 100',
  'no'
)
ON DUPLICATE KEY UPDATE
  pid          = VALUES(pid),
  category_id  = VALUES(category_id),
  status       = VALUES(status),
  computername = VALUES(computername),
  unregdate    = VALUES(unregdate),
  notes        = VALUES(notes);

INSERT INTO node (mac, pid, category_id, detect_date, regdate, unregdate, status, computername, notes, voip)
VALUES (
  '02:00:00:10:00:02',
  'default',
  NULL,
  NOW(),
  '0000-00-00 00:00:00',
  '0000-00-00 00:00:00',
  'unreg',
  'guest-laptop-01.lab.example',
  'Unregistered endpoint fixture routed to registration VLAN 20',
  'no'
)
ON DUPLICATE KEY UPDATE
  pid          = VALUES(pid),
  category_id  = VALUES(category_id),
  status       = VALUES(status),
  computername = VALUES(computername),
  notes        = VALUES(notes);

INSERT INTO ip4log (mac, ip, start_time, end_time)
VALUES
  ('02:00:00:10:00:01', '192.0.2.101', NOW(), '0000-00-00 00:00:00'),
  ('02:00:00:10:00:02', '192.0.2.102', NOW(), '0000-00-00 00:00:00')
ON DUPLICATE KEY UPDATE
  mac      = VALUES(mac),
  end_time = VALUES(end_time);
SQL

# 10. Normalize ownership for pf (2025:2025) and permissions
chown -R 2025:2025 "${PF_DIR}/conf" "${PF_DIR}/raddb" "${PF_DIR}/var" "${PF_DIR}/logs" /usr/local/fingerbank 2>/dev/null || true
chmod 775 "${PF_DIR}/var/run" "${PF_DIR}/var/conf" "${PF_DIR}/logs"

echo "=== [pf-init] Bootstrap complete ==="
