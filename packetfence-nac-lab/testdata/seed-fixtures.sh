#!/usr/bin/env bash
# =============================================================================
# testdata/seed-fixtures.sh
# =============================================================================
# Idempotent helper to validate, export, render SQL for, or API-seed the
# synthetic PacketFence NAC lab fixtures defined in testdata/fixtures.json.
#
# Usage:
#   # 1. Source directly in tests or compose helper scripts to load PF_LAB_* vars:
#   source testdata/seed-fixtures.sh
#
#   # 2. Print shell exports:
#   ./testdata/seed-fixtures.sh --mode print-env
#
#   # 3. Validate fixture hygiene (RFC 5737 IPs, 02:00:00:* MACs, .lab.example):
#   ./testdata/seed-fixtures.sh --mode validate
#
#   # 4. Emit idempotent MariaDB SQL (INSERT ... ON DUPLICATE KEY UPDATE) to stdout:
#   ./testdata/seed-fixtures.sh --mode sql
#
#   # 5. Idempotently seed fixtures via PacketFence Admin REST API (/api/v1):
#   PF_API_URL=https://127.0.0.1:1443/api/v1 ./testdata/seed-fixtures.sh --mode api
# =============================================================================

_PF_SEED_IS_SOURCED=0
if [[ "${BASH_SOURCE[0]}" != "${0}" ]]; then
  _PF_SEED_IS_SOURCED=1
fi

if [[ "${_PF_SEED_IS_SOURCED}" -eq 0 ]]; then
  set -euo pipefail
fi

_PF_SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PF_FIXTURES_JSON="${PF_FIXTURES_JSON:-${_PF_SCRIPT_DIR}/fixtures.json}"
PF_ROLE_VLAN_CONF="${PF_ROLE_VLAN_CONF:-${_PF_SCRIPT_DIR}/role-vlan-map.conf}"

_pf_load_env() {
  if ! command -v jq >/dev/null 2>&1; then
    echo "ERROR: jq is required to parse ${PF_FIXTURES_JSON}" >&2
    return 1
  fi
  if [[ ! -f "${PF_FIXTURES_JSON}" ]]; then
    echo "ERROR: fixtures file not found: ${PF_FIXTURES_JSON}" >&2
    return 1
  fi

  export PF_LAB_ADMIN_UI_URL="$(jq -r '.endpoints.admin_ui' "${PF_FIXTURES_JSON}")"
  export PF_LAB_ADMIN_API_URL="$(jq -r '.endpoints.admin_api' "${PF_FIXTURES_JSON}")"
  export PF_LAB_PORTAL_HTTP_URL="$(jq -r '.endpoints.portal_http' "${PF_FIXTURES_JSON}")"
  export PF_LAB_PORTAL_HTTPS_URL="$(jq -r '.endpoints.portal_https' "${PF_FIXTURES_JSON}")"
  export PF_LAB_RADIUS_AUTH_PORT="$(jq -r '.endpoints.radius_auth_port' "${PF_FIXTURES_JSON}")"
  export PF_LAB_RADIUS_ACCT_PORT="$(jq -r '.endpoints.radius_acct_port' "${PF_FIXTURES_JSON}")"

  export PF_LAB_ADMIN_USER="$(jq -r '.admin.username' "${PF_FIXTURES_JSON}")"
  export PF_LAB_ADMIN_PASS="$(jq -r '.admin.password' "${PF_FIXTURES_JSON}")"
  export PF_LAB_ADMIN_EMAIL="$(jq -r '.admin.email' "${PF_FIXTURES_JSON}")"

  export PF_LAB_SWITCH_HOST="$(jq -r '.switch.hostname' "${PF_FIXTURES_JSON}")"
  export PF_LAB_SWITCH_IP="$(jq -r '.switch.ip' "${PF_FIXTURES_JSON}")"
  export PF_LAB_RADIUS_SECRET="$(jq -r '.switch.radius_secret' "${PF_FIXTURES_JSON}")"

  export PF_LAB_TEST_USER="$(jq -r '.users[0].username' "${PF_FIXTURES_JSON}")"
  export PF_LAB_TEST_PASS="$(jq -r '.users[0].password' "${PF_FIXTURES_JSON}")"
  export PF_LAB_TEST_WRONG_PASS="$(jq -r '.users[0].wrong_password' "${PF_FIXTURES_JSON}")"
  export PF_LAB_TEST_EMAIL="$(jq -r '.users[0].email' "${PF_FIXTURES_JSON}")"
  export PF_LAB_TEST_ROLE="$(jq -r '.users[0].role' "${PF_FIXTURES_JSON}")"
  export PF_LAB_TEST_DEPT="$(jq -r '.users[0].department' "${PF_FIXTURES_JSON}")"

  export PF_LAB_REG_MAC="$(jq -r '.nodes[] | select(.id=="registered_corp") | .mac' "${PF_FIXTURES_JSON}")"
  export PF_LAB_REG_HOST="$(jq -r '.nodes[] | select(.id=="registered_corp") | .hostname' "${PF_FIXTURES_JSON}")"
  export PF_LAB_REG_IP="$(jq -r '.nodes[] | select(.id=="registered_corp") | .ip' "${PF_FIXTURES_JSON}")"
  export PF_LAB_REG_OWNER="$(jq -r '.nodes[] | select(.id=="registered_corp") | .owner' "${PF_FIXTURES_JSON}")"
  export PF_LAB_REG_STATUS="$(jq -r '.nodes[] | select(.id=="registered_corp") | .status' "${PF_FIXTURES_JSON}")"
  export PF_LAB_REG_ROLE="$(jq -r '.nodes[] | select(.id=="registered_corp") | .role' "${PF_FIXTURES_JSON}")"
  export PF_LAB_REG_VLAN="$(jq -r '.nodes[] | select(.id=="registered_corp") | .expected_vlan' "${PF_FIXTURES_JSON}")"

  export PF_LAB_UNREG_MAC="$(jq -r '.nodes[] | select(.id=="unregistered_guest") | .mac' "${PF_FIXTURES_JSON}")"
  export PF_LAB_UNREG_HOST="$(jq -r '.nodes[] | select(.id=="unregistered_guest") | .hostname' "${PF_FIXTURES_JSON}")"
  export PF_LAB_UNREG_IP="$(jq -r '.nodes[] | select(.id=="unregistered_guest") | .ip' "${PF_FIXTURES_JSON}")"
  export PF_LAB_UNREG_STATUS="$(jq -r '.nodes[] | select(.id=="unregistered_guest") | .status' "${PF_FIXTURES_JSON}")"
  export PF_LAB_UNREG_EXPECTED_ROLE="$(jq -r '.nodes[] | select(.id=="unregistered_guest") | .expected_role' "${PF_FIXTURES_JSON}")"
  export PF_LAB_UNREG_VLAN="$(jq -r '.nodes[] | select(.id=="unregistered_guest") | .expected_vlan' "${PF_FIXTURES_JSON}")"

  export PF_LAB_VLAN_DEFAULT="$(jq -r '.role_vlan_map["default"]' "${PF_FIXTURES_JSON}")"
  export PF_LAB_VLAN_REGISTRATION="$(jq -r '.role_vlan_map["registration"]' "${PF_FIXTURES_JSON}")"
  export PF_LAB_VLAN_ISOLATION="$(jq -r '.role_vlan_map["isolation"]' "${PF_FIXTURES_JSON}")"
  export PF_LAB_VLAN_CORP_STAFF="$(jq -r '.role_vlan_map["corp-staff"]' "${PF_FIXTURES_JSON}")"
  export PF_LAB_VLAN_GUEST="$(jq -r '.role_vlan_map["guest"]' "${PF_FIXTURES_JSON}")"
}

_pf_print_env() {
  _pf_load_env
  for var in \
    PF_LAB_ADMIN_UI_URL PF_LAB_ADMIN_API_URL PF_LAB_PORTAL_HTTP_URL PF_LAB_PORTAL_HTTPS_URL \
    PF_LAB_RADIUS_AUTH_PORT PF_LAB_RADIUS_ACCT_PORT \
    PF_LAB_ADMIN_USER PF_LAB_ADMIN_PASS PF_LAB_ADMIN_EMAIL \
    PF_LAB_SWITCH_HOST PF_LAB_SWITCH_IP PF_LAB_RADIUS_SECRET \
    PF_LAB_TEST_USER PF_LAB_TEST_PASS PF_LAB_TEST_WRONG_PASS PF_LAB_TEST_EMAIL PF_LAB_TEST_ROLE PF_LAB_TEST_DEPT \
    PF_LAB_REG_MAC PF_LAB_REG_HOST PF_LAB_REG_IP PF_LAB_REG_OWNER PF_LAB_REG_STATUS PF_LAB_REG_ROLE PF_LAB_REG_VLAN \
    PF_LAB_UNREG_MAC PF_LAB_UNREG_HOST PF_LAB_UNREG_IP PF_LAB_UNREG_STATUS PF_LAB_UNREG_EXPECTED_ROLE PF_LAB_UNREG_VLAN \
    PF_LAB_VLAN_DEFAULT PF_LAB_VLAN_REGISTRATION PF_LAB_VLAN_ISOLATION PF_LAB_VLAN_CORP_STAFF PF_LAB_VLAN_GUEST
  do
    printf 'export %s=%q\n' "${var}" "${!var}"
  done
}

_pf_validate_fixtures() {
  python3 - "${PF_FIXTURES_JSON}" "${PF_ROLE_VLAN_CONF}" <<'PY'
import ipaddress
import json
import re
import sys

fixtures_path, conf_path = sys.argv[1], sys.argv[2]

with open(fixtures_path, "r", encoding="utf-8") as fh:
    data = json.load(fh)

with open(conf_path, "r", encoding="utf-8") as fh:
    conf_text = fh.read()

rfc5737 = [
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
]

errors = []

def check_ip(label, ip_str):
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError:
        errors.append(f"{label}: invalid IP {ip_str!r}")
        return
    if not any(addr in net for net in rfc5737):
        errors.append(f"{label}: IP {ip_str} is NOT in RFC 5737 documentation ranges")

def check_mac(label, mac_str):
    if not re.fullmatch(r"02:00:00(:[0-9a-f]{2}){3}", mac_str):
        errors.append(f"{label}: MAC {mac_str!r} must use locally-administered 02:00:00:xx:xx:xx format")

def check_domain(label, value):
    if not value.endswith(".lab.example") and not value.endswith("@lab.example"):
        errors.append(f"{label}: {value!r} must use .lab.example or @lab.example")

# Switch checks
sw = data["switch"]
check_ip("switch.ip", sw["ip"])
check_domain("switch.hostname", sw["hostname"])

# Users checks
for u in data["users"]:
    check_domain(f"user.{u['username']}.email", u["email"])
    if u["role"] not in data["role_vlan_map"]:
        errors.append(f"user.{u['username']}.role {u['role']!r} missing from role_vlan_map")

# Nodes checks
for n in data["nodes"]:
    check_ip(f"node.{n['id']}.ip", n["ip"])
    check_mac(f"node.{n['id']}.mac", n["mac"])
    check_domain(f"node.{n['id']}.hostname", n["hostname"])
    exp_role = n["expected_role"]
    if data["role_vlan_map"].get(exp_role) != n["expected_vlan"]:
        errors.append(
            f"node.{n['id']}: expected_vlan {n['expected_vlan']} != role_vlan_map[{exp_role!r}]"
        )

# Endpoints forbidden port check
forbidden = set(data["endpoints"]["forbidden_host_ports"])
for key in ("admin_ui", "admin_api", "portal_http", "portal_https"):
    url = data["endpoints"][key]
    m = re.search(r":(\d+)", url)
    if m and int(m.group(1)) in forbidden:
        errors.append(f"endpoints.{key} uses forbidden port {m.group(1)}")
    if "127.0.0.1" not in url:
        errors.append(f"endpoints.{key} must bind to 127.0.0.1")

# Cross-check role-vlan-map.conf consistency
for role, vlan in data["role_vlan_map"].items():
    expected_line = f"{role}Vlan={vlan}"
    if expected_line not in conf_text:
        errors.append(f"role-vlan-map.conf missing {expected_line!r}")

if f"[{sw['ip']}]" not in conf_text:
    errors.append(f"role-vlan-map.conf missing switch stanza [{sw['ip']}]")
if f"radiusSecret={sw['radius_secret']}" not in conf_text:
    errors.append("role-vlan-map.conf radiusSecret mismatch")
if "RoleMap=Y" not in conf_text or "VlanMap=Y" not in conf_text:
    errors.append("role-vlan-map.conf must enable both RoleMap=Y and VlanMap=Y")

if errors:
    for err in errors:
        print(f"FAIL: {err}", file=sys.stderr)
    sys.exit(1)

print("OK: fixtures.json and role-vlan-map.conf passed all RFC 5737, MAC, domain, and consistency checks.")
PY
}

_pf_emit_sql() {
  _pf_load_env
  cat <<SQL
-- =============================================================================
-- Idempotent PacketFence MariaDB Fixture Seed SQL (Synthetic Lab Only)
-- Generated from: ${PF_FIXTURES_JSON}
-- Target schema: pf (PacketFence v15.2.0)
-- =============================================================================

-- 1. Node categories (roles)
INSERT INTO node_category (name, max_nodes_per_pid, notes)
VALUES
  ('default', 0, 'Default fallback VLAN role (VLAN ${PF_LAB_VLAN_DEFAULT})'),
  ('registration', 0, 'Unregistered device registration role (VLAN ${PF_LAB_VLAN_REGISTRATION})'),
  ('isolation', 0, 'Quarantine / isolation role (VLAN ${PF_LAB_VLAN_ISOLATION})'),
  ('corp-staff', 0, 'Synthetic corporate staff role (VLAN ${PF_LAB_VLAN_CORP_STAFF})'),
  ('guest', 0, 'Synthetic guest access role (VLAN ${PF_LAB_VLAN_GUEST})')
ON DUPLICATE KEY UPDATE
  notes = VALUES(notes);

-- 2. Lab test person (${PF_LAB_TEST_USER})
INSERT INTO person (pid, firstname, lastname, email, company, notes)
VALUES (
  '${PF_LAB_TEST_USER}',
  'Lab',
  'UserOne',
  '${PF_LAB_TEST_EMAIL}',
  '${PF_LAB_TEST_DEPT}',
  'Synthetic NetOps lab test user'
)
ON DUPLICATE KEY UPDATE
  firstname = VALUES(firstname),
  lastname  = VALUES(lastname),
  email     = VALUES(email),
  company   = VALUES(company),
  notes     = VALUES(notes);

-- 3. Local PacketFence password entry for ${PF_LAB_TEST_USER}
-- NOTE: PacketFence supports cleartext or hashed passwords in the password table
-- depending on authentication source / FreeRADIUS sql authorize settings.
-- For PacketFence local SQL auth with PAP/MS-CHAPv2 lab testing, cleartext
-- synthetic password storage allows FreeRADIUS + portal authentication directly.
INSERT INTO password (
  pid, password, valid_from, expiration, access_duration, access_level,
  category, sponsor, unregdate, login_remaining
)
VALUES (
  '${PF_LAB_TEST_USER}',
  '${PF_LAB_TEST_PASS}',
  '2025-01-01 00:00:00',
  '2030-01-01 00:00:00',
  '1D',
  'NONE',
  (SELECT category_id FROM node_category WHERE name = '${PF_LAB_TEST_ROLE}' LIMIT 1),
  0,
  '2030-01-01 00:00:00',
  NULL
)
ON DUPLICATE KEY UPDATE
  password   = VALUES(password),
  expiration = VALUES(expiration),
  category   = VALUES(category),
  unregdate  = VALUES(unregdate);

-- 4. Registered node (${PF_LAB_REG_MAC} -> ${PF_LAB_REG_ROLE} -> VLAN ${PF_LAB_REG_VLAN})
INSERT INTO node (
  mac, pid, category_id, detect_date, regdate, unregdate, lastskip,
  status, user_agent, computername, notes, last_arp, last_dhcp,
  voip, bypass_vlan, bypass_role_id, device_class, device_type,
  device_manufacturer, device_score, machine_account, tenant_id
)
VALUES (
  '${PF_LAB_REG_MAC}',
  '${PF_LAB_REG_OWNER}',
  (SELECT category_id FROM node_category WHERE name = '${PF_LAB_REG_ROLE}' LIMIT 1),
  NOW(),
  NOW(),
  '2030-01-01 00:00:00',
  '0000-00-00 00:00:00',
  '${PF_LAB_REG_STATUS}',
  'NetOps-Lab-Fixture',
  '${PF_LAB_REG_HOST}',
  'Registered corporate workstation fixture (VLAN ${PF_LAB_REG_VLAN})',
  '0000-00-00 00:00:00',
  '0000-00-00 00:00:00',
  'no',
  '',
  NULL,
  'Workstation',
  'Linux',
  'Lab-Synthetic',
  100,
  NULL,
  1
)
ON DUPLICATE KEY UPDATE
  pid          = VALUES(pid),
  category_id  = VALUES(category_id),
  status       = VALUES(status),
  computername = VALUES(computername),
  unregdate    = VALUES(unregdate),
  notes        = VALUES(notes);

-- 5. Unregistered node (${PF_LAB_UNREG_MAC} -> expected ${PF_LAB_UNREG_EXPECTED_ROLE} VLAN ${PF_LAB_UNREG_VLAN})
INSERT INTO node (
  mac, pid, category_id, detect_date, regdate, unregdate, lastskip,
  status, user_agent, computername, notes, last_arp, last_dhcp,
  voip, bypass_vlan, bypass_role_id, device_class, device_type,
  device_manufacturer, device_score, machine_account, tenant_id
)
VALUES (
  '${PF_LAB_UNREG_MAC}',
  'default',
  NULL,
  NOW(),
  '0000-00-00 00:00:00',
  '0000-00-00 00:00:00',
  '0000-00-00 00:00:00',
  '${PF_LAB_UNREG_STATUS}',
  'NetOps-Lab-Fixture',
  '${PF_LAB_UNREG_HOST}',
  'Unregistered guest endpoint fixture (registration VLAN ${PF_LAB_UNREG_VLAN})',
  '0000-00-00 00:00:00',
  '0000-00-00 00:00:00',
  'no',
  '',
  NULL,
  'Laptop',
  'Generic',
  'Lab-Synthetic',
  100,
  NULL,
  1
)
ON DUPLICATE KEY UPDATE
  pid          = 'default',
  category_id  = NULL,
  status       = VALUES(status),
  computername = VALUES(computername),
  notes        = VALUES(notes);

-- 6. IPv4 lease log entries (RFC 5737 TEST-NET-1 documentation IPs)
INSERT INTO ip4log (mac, ip, start_time, end_time, tenant_id)
VALUES
  ('${PF_LAB_REG_MAC}', '${PF_LAB_REG_IP}', NOW(), '2030-01-01 00:00:00', 1),
  ('${PF_LAB_UNREG_MAC}', '${PF_LAB_UNREG_IP}', NOW(), '2030-01-01 00:00:00', 1)
ON DUPLICATE KEY UPDATE
  mac        = VALUES(mac),
  start_time = VALUES(start_time),
  end_time   = VALUES(end_time);
SQL
}

_pf_api_request() {
  local method="$1"
  local path="$2"
  local token="$3"
  local body="${4:-}"
  local url="${PF_API_URL}${path}"

  if [[ -n "${body}" ]]; then
    curl -sSk -w '\n%{http_code}' -X "${method}" \
      -H "Authorization: Bearer ${token}" \
      -H "Content-Type: application/json" \
      -d "${body}" \
      "${url}"
  else
    curl -sSk -w '\n%{http_code}' -X "${method}" \
      -H "Authorization: Bearer ${token}" \
      "${url}"
  fi
}

_pf_api_upsert() {
  local label="$1"
  local get_path="$2"
  local post_path="$3"
  local patch_path="$4"
  local token="$5"
  local payload="$6"

  local resp code
  resp="$(_pf_api_request GET "${get_path}" "${token}")"
  code="${resp##*$'\n'}"

  if [[ "${code}" == "200" ]]; then
    resp="$(_pf_api_request PATCH "${patch_path}" "${token}" "${payload}")"
    code="${resp##*$'\n'}"
    if [[ "${code}" =~ ^2 ]]; then
      echo "[seed-api] UPDATED ${label} (HTTP ${code})"
      return 0
    fi
    echo "[seed-api] WARN: PATCH ${label} returned HTTP ${code}: ${resp%$'\n'*}" >&2
    return 1
  fi

  resp="$(_pf_api_request POST "${post_path}" "${token}" "${payload}")"
  code="${resp##*$'\n'}"
  if [[ "${code}" =~ ^2 ]]; then
    echo "[seed-api] CREATED ${label} (HTTP ${code})"
    return 0
  fi

  echo "[seed-api] ERROR: POST ${label} returned HTTP ${code}: ${resp%$'\n'*}" >&2
  return 1
}

_pf_seed_api() {
  _pf_load_env
  PF_API_URL="${PF_API_URL:-${PF_LAB_ADMIN_API_URL}}"
  local admin_user="${PF_ADMIN_USER:-${PF_LAB_ADMIN_USER}}"
  local admin_pass="${PF_ADMIN_PASS:-${PF_LAB_ADMIN_PASS}}"

  echo "[seed-api] Authenticating to ${PF_API_URL}/login as ${admin_user}..."
  local login_payload token_resp token_code token_body token
  login_payload="$(jq -nc --arg u "${admin_user}" --arg p "${admin_pass}" '{username:$u,password:$p}')"
  token_resp="$(curl -sSk -w '\n%{http_code}' -X POST \
    -H "Content-Type: application/json" \
    -d "${login_payload}" \
    "${PF_API_URL}/login")"
  token_code="${token_resp##*$'\n'}"
  token_body="${token_resp%$'\n'*}"

  if [[ "${token_code}" != "200" ]]; then
    echo "[seed-api] ERROR: login failed (HTTP ${token_code}): ${token_body}" >&2
    return 1
  fi

  token="$(printf '%s' "${token_body}" | jq -r '.token // empty')"
  if [[ -z "${token}" ]]; then
    echo "[seed-api] ERROR: empty JWT token in login response" >&2
    return 1
  fi

  # 1. Seed custom roles (corp-staff, guest) via /config/roles
  for role_name in corp-staff guest; do
    local role_notes role_payload
    role_notes="$(jq -r --arg r "${role_name}" '.roles[] | select(.name==$r) | .description' "${PF_FIXTURES_JSON}")"
    role_payload="$(jq -nc --arg id "${role_name}" --arg notes "${role_notes}" \
      '{id:$id, notes:$notes, max_nodes_per_pid:0}')"
    _pf_api_upsert "role:${role_name}" \
      "/config/role/${role_name}" \
      "/config/roles" \
      "/config/role/${role_name}" \
      "${token}" \
      "${role_payload}"
  done

  # 2. Seed lab user (person + password)
  local user_payload
  user_payload="$(jq -nc \
    --arg pid "${PF_LAB_TEST_USER}" \
    --arg email "${PF_LAB_TEST_EMAIL}" \
    --arg company "${PF_LAB_TEST_DEPT}" \
    '{pid:$pid, firstname:"Lab", lastname:"UserOne", email:$email, company:$company, notes:"Synthetic NetOps lab test user"}')"
  _pf_api_upsert "user:${PF_LAB_TEST_USER}" \
    "/user/${PF_LAB_TEST_USER}" \
    "/users" \
    "/user/${PF_LAB_TEST_USER}" \
    "${token}" \
    "${user_payload}"

  local pass_payload
  pass_payload="$(jq -nc \
    --arg pid "${PF_LAB_TEST_USER}" \
    --arg password "${PF_LAB_TEST_PASS}" \
    --arg role "${PF_LAB_TEST_ROLE}" \
    '{pid:$pid, password:$password, expiration:"2030-01-01 00:00:00", unregdate:"2030-01-01 00:00:00", access_duration:"1D", access_level:"NONE", category:$role}')"
  _pf_api_upsert "password:${PF_LAB_TEST_USER}" \
    "/user/${PF_LAB_TEST_USER}/password" \
    "/user/${PF_LAB_TEST_USER}/password" \
    "/user/${PF_LAB_TEST_USER}/password" \
    "${token}" \
    "${pass_payload}"

  # 3. Seed registered node (02:00:00:10:00:01 -> reg, corp-staff -> VLAN 100)
  local reg_payload
  reg_payload="$(jq -nc \
    --arg mac "${PF_LAB_REG_MAC}" \
    --arg pid "${PF_LAB_REG_OWNER}" \
    --arg status "${PF_LAB_REG_STATUS}" \
    --arg role "${PF_LAB_REG_ROLE}" \
    --arg hostname "${PF_LAB_REG_HOST}" \
    '{mac:$mac, pid:$pid, status:$status, category:$role, computername:$hostname, unregdate:"2030-01-01 00:00:00", notes:"Registered corporate workstation fixture (VLAN 100)"}')"
  _pf_api_upsert "node:${PF_LAB_REG_MAC}" \
    "/node/${PF_LAB_REG_MAC}" \
    "/nodes" \
    "/node/${PF_LAB_REG_MAC}" \
    "${token}" \
    "${reg_payload}"

  # 4. Seed unregistered node (02:00:00:10:00:02 -> unreg -> registration VLAN 20)
  local unreg_payload
  unreg_payload="$(jq -nc \
    --arg mac "${PF_LAB_UNREG_MAC}" \
    --arg status "${PF_LAB_UNREG_STATUS}" \
    --arg hostname "${PF_LAB_UNREG_HOST}" \
    '{mac:$mac, pid:"default", status:$status, computername:$hostname, notes:"Unregistered guest endpoint fixture (registration VLAN 20)"}')"
  _pf_api_upsert "node:${PF_LAB_UNREG_MAC}" \
    "/node/${PF_LAB_UNREG_MAC}" \
    "/nodes" \
    "/node/${PF_LAB_UNREG_MAC}" \
    "${token}" \
    "${unreg_payload}"

  echo "[seed-api] Completed idempotent fixture seeding."
}

_pf_usage() {
  cat <<EOF
Usage: $0 [--mode <validate|print-env|sql|api>]

Modes:
  validate   Verify RFC 5737 IPs, 02:00:00:* MACs, .lab.example domains, and config consistency
  print-env  Emit export PF_LAB_*=... shell statements from testdata/fixtures.json
  sql        Emit idempotent MariaDB SQL (INSERT ... ON DUPLICATE KEY UPDATE) to stdout
  api        Idempotently seed roles, labuser1, and nodes via PacketFence Admin REST API

You can also source this script to load PF_LAB_* variables into your shell:
  source testdata/seed-fixtures.sh
EOF
}

if [[ "${_PF_SEED_IS_SOURCED}" -eq 1 ]]; then
  _pf_load_env
else
  MODE="validate"
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --mode)
        MODE="${2:-}"
        shift 2
        ;;
      -h|--help)
        _pf_usage
        exit 0
        ;;
      *)
        echo "ERROR: Unknown argument: $1" >&2
        _pf_usage >&2
        exit 2
        ;;
    esac
  done

  case "${MODE}" in
    validate)  _pf_validate_fixtures ;;
    print-env) _pf_print_env ;;
    sql)       _pf_emit_sql ;;
    api)       _pf_seed_api ;;
    *)
      echo "ERROR: Unknown mode '${MODE}'" >&2
      _pf_usage >&2
      exit 2
      ;;
  esac
fi
