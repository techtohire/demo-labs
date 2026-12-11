#!/usr/bin/env bash
# Automated end-to-end verification suite for the PacketFence NAC lab.
# Executes real hands-on checks against the live Docker Compose stack and emits
# structured, parseable output with exact commands and observed outputs.
#
# Usage:
#   ./tests/run_tests.sh [--output-dir <dir>]
#
# Exit status:
#   0  All required assertions passed
#   1  One or more required assertions failed

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
FIXTURES_FILE="${PROJECT_DIR}/testdata/fixtures.json"
OUTPUT_DIR="${TEST_OUTPUT_DIR:-}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --output-dir)
      OUTPUT_DIR="${2:-}"
      shift 2
      ;;
    --output-dir=*)
      OUTPUT_DIR="${1#*=}"
      shift
      ;;
    -h|--help)
      cat <<EOF
Usage: $0 [--output-dir <dir>]

Options:
  --output-dir <dir>   Optional directory to save per-test raw outputs and summary.txt
  -h, --help           Show this help message
EOF
      exit 0
      ;;
    *)
      echo "ERROR: Unknown argument: $1" >&2
      exit 2
      ;;
  esac
done

if [[ -n "${OUTPUT_DIR}" ]]; then
  mkdir -p "${OUTPUT_DIR}"
fi

# ---------------------------------------------------------------------------
# Test bookkeeping & structured output helpers
# ---------------------------------------------------------------------------
PASS_COUNT=0
FAIL_COUNT=0
RESULTS=()

log_section() {
  local title="$1"
  echo ""
  echo "================================================================================"
  echo "SECTION: ${title}"
  echo "================================================================================"
}

record_pass() {
  local id="$1"
  local detail="$2"
  PASS_COUNT=$((PASS_COUNT + 1))
  RESULTS+=("PASS | ${id} | ${detail}")
  echo "[PASS] ${id}: ${detail}"
}

record_fail() {
  local id="$1"
  local detail="$2"
  FAIL_COUNT=$((FAIL_COUNT + 1))
  RESULTS+=("FAIL | ${id} | ${detail}")
  echo "[FAIL] ${id}: ${detail}"
}

save_artifact() {
  local filename="$1"
  local content="$2"
  if [[ -n "${OUTPUT_DIR}" ]]; then
    printf '%s\n' "${content}" > "${OUTPUT_DIR}/${filename}"
  fi
}

# ---------------------------------------------------------------------------
# Fixture loading (canonical source: testdata/fixtures.json)
# ---------------------------------------------------------------------------
jq_or_default() {
  local expr="$1"
  local fallback="$2"
  if [[ -f "${FIXTURES_FILE}" ]]; then
    local val
    val="$(jq -r "${expr} // empty" "${FIXTURES_FILE}" 2>/dev/null || true)"
    if [[ -n "${val}" && "${val}" != "null" ]]; then
      printf '%s' "${val}"
      return 0
    fi
  fi
  printf '%s' "${fallback}"
}

ADMIN_URL="${PF_ADMIN_URL:-$(jq_or_default '.endpoints.admin_ui' 'https://127.0.0.1:1443')}"
ADMIN_API_URL="${PF_ADMIN_API_URL:-$(jq_or_default '.endpoints.admin_api' "${ADMIN_URL}/api/v1")}"
PORTAL_HTTP_URL="${PF_PORTAL_HTTP_URL:-$(jq_or_default '.endpoints.portal_http' 'http://127.0.0.1:8080')}"
PORTAL_HTTPS_URL="${PF_PORTAL_HTTPS_URL:-$(jq_or_default '.endpoints.portal_https' 'https://127.0.0.1:8443')}"
ALLOWED_BIND_ADDR="${PF_ALLOWED_BIND_ADDR:-$(jq_or_default '.endpoints.allowed_host_bind_address' '127.0.0.1')}"

ADMIN_USER="${PF_ADMIN_USER:-$(jq_or_default '.admin.username' 'admin')}"
ADMIN_PASS="${PF_ADMIN_PASS:-$(jq_or_default '.admin.password' 'LabAdminPass2026!')}"

TEST_USER="${PF_TEST_USER:-$(jq_or_default '.users[0].username' 'labuser1')}"
TEST_PASS="${PF_TEST_PASS:-$(jq_or_default '.users[0].password' 'LabUserPass2026!')}"
WRONG_PASS="${PF_WRONG_PASS:-$(jq_or_default '.users[0].wrong_password' 'WrongLabPass2026!')}"
TEST_USER_VLAN="${PF_TEST_USER_VLAN:-$(jq_or_default '.users[0].expected_vlan' '100')}"

RADIUS_SECRET="${PF_RADIUS_SECRET:-$(jq_or_default '.switch.radius_secret' 'LabRadiusSecret2026')}"
NAS_IP="${PF_NAS_IP:-$(jq_or_default '.switch.ip' '192.0.2.10')}"
RADIUS_PORT="${PF_RADIUS_PORT:-$(jq_or_default '.endpoints.radius_auth_port' '1812')}"

REG_NODE_MAC="${PF_REG_NODE_MAC:-$(jq_or_default '.nodes[] | select(.status=="reg") | .mac' '02:00:00:10:00:01')}"
REG_NODE_ROLE="${PF_REG_NODE_ROLE:-$(jq_or_default '.nodes[] | select(.status=="reg") | .role' 'corp-staff')}"
REG_NODE_VLAN="${PF_REG_NODE_VLAN:-$(jq_or_default '.nodes[] | select(.status=="reg") | .expected_vlan' '100')}"

UNREG_NODE_MAC="${PF_UNREG_NODE_MAC:-$(jq_or_default '.nodes[] | select(.status=="unreg") | .mac' '02:00:00:10:00:02')}"
UNREG_NODE_VLAN="${PF_UNREG_NODE_VLAN:-$(jq_or_default '.nodes[] | select(.status=="unreg") | .expected_vlan' '20')}"

ALLOWED_PORTS=("1443" "8080" "8443")
FORBIDDEN_PORTS=()
if [[ -f "${FIXTURES_FILE}" ]]; then
  mapfile -t FORBIDDEN_PORTS < <(jq -r '.endpoints.forbidden_host_ports[]' "${FIXTURES_FILE}" 2>/dev/null || true)
fi
if [[ "${#FORBIDDEN_PORTS[@]}" -eq 0 ]]; then
  FORBIDDEN_PORTS=("3000" "3001" "5514" "5678" "8085" "8088" "8090" "8099" "9095")
fi

BACKEND_PRIVATE_SERVICES=(
  "mariadb"
  "redis-cache"
  "redis-queue"
  "pfconfig"
  "pfperl-api"
  "api-frontend"
  "httpd.admin_dispatcher"
  "httpd.aaa"
  "radiusd-auth"
  "httpd.portal"
)

cd "${PROJECT_DIR}"

echo "PacketFence NAC Lab Verification Suite"
echo "Project Directory : ${PROJECT_DIR}"
echo "Fixtures File     : ${FIXTURES_FILE} ($( [[ -f "${FIXTURES_FILE}" ]] && echo 'loaded' || echo 'fallback defaults' ))"
echo "Timestamp (UTC)   : $(date -u +%Y-%m-%dT%H:%M:%SZ)"

# ---------------------------------------------------------------------------
# 1. Services Healthy & Port Binding Verification
# ---------------------------------------------------------------------------
log_section "1. Services Health & Port Binding Verification"

CMD_PS="docker compose ps -a"
echo "\$ ${CMD_PS}"
PS_OUT="$(docker compose ps -a 2>&1 || true)"
echo "${PS_OUT}"
save_artifact "01-docker-compose-ps.txt" "\$ ${CMD_PS}"$'\n'"${PS_OUT}"

PS_JSON="$(docker compose ps -a --format json 2>/dev/null || true)"
if [[ -z "${PS_JSON}" ]]; then
  record_fail "1.1-compose-services" "No Docker Compose containers found (is the stack up?)"
  record_fail "1.2-port-bindings" "Cannot inspect port bindings without running containers"
else
  SVC_CHECK="$(printf '%s\n' "${PS_JSON}" | jq -s -r '
    def rows: if (length == 1 and (.[0] | type) == "array") then .[0] else . end;
    rows | map({
      name: .Name,
      service: .Service,
      state: .State,
      health: (.Health // ""),
      exit_code: (.ExitCode // 0),
      publishers: (.Publishers // [])
    })
  ' 2>/dev/null || true)"

  RUNNING_COUNT="$(printf '%s\n' "${SVC_CHECK}" | jq '[.[] | select(.state == "running")] | length')"
  HEALTHY_COUNT="$(printf '%s\n' "${SVC_CHECK}" | jq '[.[] | select(.state == "running" and .health == "healthy")] | length')"
  UNHEALTHY_LIST="$(printf '%s\n' "${SVC_CHECK}" | jq -r '[.[] | select(.state == "running" and .health != "" and .health != "healthy") | "\(.service)(\(.health))"] | join(", ")')"
  FAILED_EXITED="$(printf '%s\n' "${SVC_CHECK}" | jq -r '[.[] | select(.state != "running" and (.exit_code != 0 or ((.service | test("init|seed|bootstrap|configgen"; "i")) | not))) | "\(.service)(\(.state),exit=\(.exit_code))"] | join(", ")')"

  if [[ "${RUNNING_COUNT}" -gt 0 && -z "${UNHEALTHY_LIST}" && -z "${FAILED_EXITED}" ]]; then
    record_pass "1.1-compose-services" "${RUNNING_COUNT} running service(s) (${HEALTHY_COUNT} healthy), one-shot init/configgen exited 0, zero unhealthy/failed containers"
  else
    record_fail "1.1-compose-services" "running=${RUNNING_COUNT}, healthy=${HEALTHY_COUNT}, unhealthy=[${UNHEALTHY_LIST}], bad_exited=[${FAILED_EXITED}]"
  fi

  # Port binding verification
  PORT_BINDINGS="$(printf '%s\n' "${SVC_CHECK}" | jq -r '
    .[] | .service as $svc | (.publishers // [])[] |
    select(.PublishedPort != null and .PublishedPort != 0) |
    "\($svc)\t\(.URL // "")\t\(.PublishedPort)\t\(.TargetPort)\t\(.Protocol // "tcp")"
  ' | sort -u)"

  echo ""
  echo "Observed published host port bindings:"
  if [[ -n "${PORT_BINDINGS}" ]]; then
    printf 'SERVICE\tHOST_IP\tHOST_PORT\tTARGET_PORT\tPROTO\n'
    echo "${PORT_BINDINGS}"
  else
    echo "(none)"
  fi
  save_artifact "01-port-bindings.txt" "${PORT_BINDINGS}"

  BAD_BIND_ADDR=""
  BAD_PORT=""
  FORBIDDEN_HIT=""
  EXPOSED_BACKEND=""
  HAS_ADMIN_PORT="false"
  HAS_PORTAL_PORT="false"

  while IFS=$'\t' read -r svc host_ip host_port target_port proto; do
    [[ -z "${svc}" ]] && continue
    if [[ "${host_ip}" != "${ALLOWED_BIND_ADDR}" ]]; then
      BAD_BIND_ADDR+="${svc}:${host_ip}:${host_port} "
    fi

    allowed="false"
    for ap in "${ALLOWED_PORTS[@]}"; do
      if [[ "${host_port}" == "${ap}" ]]; then
        allowed="true"
        break
      fi
    done
    if [[ "${allowed}" != "true" ]]; then
      BAD_PORT+="${svc}:${host_port} "
    fi

    for fp in "${FORBIDDEN_PORTS[@]}"; do
      if [[ "${host_port}" == "${fp}" ]]; then
        FORBIDDEN_HIT+="${svc}:${host_port} "
      fi
    done

    for bsvc in "${BACKEND_PRIVATE_SERVICES[@]}"; do
      if [[ "${svc}" == "${bsvc}" ]]; then
        EXPOSED_BACKEND+="${svc}:${host_port} "
      fi
    done

    [[ "${host_port}" == "1443" ]] && HAS_ADMIN_PORT="true"
    [[ "${host_port}" == "8080" || "${host_port}" == "8443" ]] && HAS_PORTAL_PORT="true"
  done <<< "${PORT_BINDINGS}"

  if [[ -z "${BAD_BIND_ADDR}" && -z "${BAD_PORT}" && -z "${FORBIDDEN_HIT}" && -z "${EXPOSED_BACKEND}" && "${HAS_ADMIN_PORT}" == "true" && "${HAS_PORTAL_PORT}" == "true" ]]; then
    record_pass "1.2-port-bindings" "Only ${ALLOWED_BIND_ADDR} admin (1443) and portal (8080, 8443) ports published; zero forbidden ports; all backend services strictly on private compose network"
  else
    record_fail "1.2-port-bindings" "bad_addr=[${BAD_BIND_ADDR}] unexpected_ports=[${BAD_PORT}] forbidden=[${FORBIDDEN_HIT}] exposed_backend=[${EXPOSED_BACKEND}] admin=${HAS_ADMIN_PORT} portal=${HAS_PORTAL_PORT}"
  fi
fi

# ---------------------------------------------------------------------------
# 2. Admin Web UI & Admin API Authentication
# ---------------------------------------------------------------------------
log_section "2. Admin Web UI & Admin API Authentication"

CMD_ADMIN_UI="curl -skL -w '\nHTTP_STATUS:%{http_code}\nFINAL_URL:%{url_effective}\n' ${ADMIN_URL}/"
echo "\$ ${CMD_ADMIN_UI}"
ADMIN_UI_RESP="$(curl -skL --max-time 15 -w '\nHTTP_STATUS:%{http_code}\nFINAL_URL:%{url_effective}\n' "${ADMIN_URL}/" 2>&1 || true)"
ADMIN_UI_STATUS="$(printf '%s\n' "${ADMIN_UI_RESP}" | awk -F: '/^HTTP_STATUS:/{print $2}' | tail -n1)"
ADMIN_UI_FINAL_URL="$(printf '%s\n' "${ADMIN_UI_RESP}" | sed -n 's/^FINAL_URL://p' | tail -n1)"
ADMIN_UI_TITLE="$(printf '%s\n' "${ADMIN_UI_RESP}" | grep -iEo '<title[^>]*>[^<]*</title>' | head -n1 || true)"
echo "HTTP status : ${ADMIN_UI_STATUS:-none}"
echo "Final URL   : ${ADMIN_UI_FINAL_URL:-none}"
echo "HTML title  : ${ADMIN_UI_TITLE:-none}"
save_artifact "02a-admin-ui.txt" "\$ ${CMD_ADMIN_UI}"$'\n'"${ADMIN_UI_RESP}"

if [[ "${ADMIN_UI_STATUS}" == "200" ]] && printf '%s\n' "${ADMIN_UI_RESP}" | grep -qiE '<title[^>]*>.*PacketFence.*</title>|id="app"'; then
  record_pass "2.1-admin-ui" "Admin UI reachable on ${ADMIN_URL}/ -> ${ADMIN_UI_FINAL_URL} (HTTP ${ADMIN_UI_STATUS}, ${ADMIN_UI_TITLE:-matched})"
else
  record_fail "2.1-admin-ui" "Admin UI check failed on ${ADMIN_URL}/ (HTTP ${ADMIN_UI_STATUS:-none}, title=${ADMIN_UI_TITLE:-none})"
fi

CMD_API_LOGIN="curl -sk -X POST ${ADMIN_API_URL}/login -H 'Content-Type: application/json' -d '{\"username\":\"${ADMIN_USER}\",\"password\":\"***\"}'"
echo ""
echo "\$ ${CMD_API_LOGIN}"
API_LOGIN_RAW="$(curl -sk --max-time 15 -w '\nHTTP_STATUS:%{http_code}\n' \
  -X POST "${ADMIN_API_URL}/login" \
  -H 'Content-Type: application/json' \
  -d "{\"username\":\"${ADMIN_USER}\",\"password\":\"${ADMIN_PASS}\"}" 2>&1 || true)"
API_LOGIN_STATUS="$(printf '%s\n' "${API_LOGIN_RAW}" | awk -F: '/^HTTP_STATUS:/{print $2}' | tail -n1)"
API_LOGIN_BODY="$(printf '%s\n' "${API_LOGIN_RAW}" | sed '/^HTTP_STATUS:/d')"
API_TOKEN="$(printf '%s\n' "${API_LOGIN_BODY}" | jq -r '.token // empty' 2>/dev/null || true)"
echo "HTTP status : ${API_LOGIN_STATUS:-none}"
if [[ -n "${API_TOKEN}" ]]; then
  echo "Bearer token: <received ${#API_TOKEN} chars>"
else
  echo "Response    : ${API_LOGIN_BODY}"
fi
REDACTED_LOGIN="$(printf '%s\n' "${API_LOGIN_BODY}" | jq 'if .token then .token="<REDACTED_TOKEN>" else . end' 2>/dev/null || echo "${API_LOGIN_BODY}")"
save_artifact "02b-admin-api-login.txt" "\$ ${CMD_API_LOGIN}"$'\n'"HTTP_STATUS:${API_LOGIN_STATUS}"$'\n'"${REDACTED_LOGIN}"

if [[ "${API_LOGIN_STATUS}" == "200" && -n "${API_TOKEN}" ]]; then
  record_pass "2.2-admin-api-login" "POST ${ADMIN_API_URL}/login returned HTTP 200 with ${#API_TOKEN}-char bearer token"
else
  record_fail "2.2-admin-api-login" "POST ${ADMIN_API_URL}/login failed (HTTP ${API_LOGIN_STATUS:-none})"
fi

if [[ -n "${API_TOKEN}" ]]; then
  CMD_API_SWITCH="curl -sk -H 'Authorization: Bearer <TOKEN>' ${ADMIN_API_URL}/config/switch/${NAS_IP}"
  echo ""
  echo "\$ ${CMD_API_SWITCH}"
  SWITCH_RAW="$(curl -sk --max-time 15 -w '\nHTTP_STATUS:%{http_code}\n' \
    -H "Authorization: Bearer ${API_TOKEN}" \
    "${ADMIN_API_URL}/config/switch/${NAS_IP}" 2>&1 || true)"
  SWITCH_STATUS="$(printf '%s\n' "${SWITCH_RAW}" | awk -F: '/^HTTP_STATUS:/{print $2}' | tail -n1)"
  SWITCH_BODY="$(printf '%s\n' "${SWITCH_RAW}" | sed '/^HTTP_STATUS:/d')"
  SWITCH_SUMMARY="$(printf '%s\n' "${SWITCH_BODY}" | jq '{id: .item.id, description: .item.description, VlanMap: .item.VlanMap, RoleMap: .item.RoleMap, defaultVlan: .item.defaultVlan, registrationVlan: .item.registrationVlan, isolationVlan: .item.isolationVlan, corp_staffVlan: .item["corp-staffVlan"], guestVlan: .item.guestVlan}' 2>/dev/null || echo "${SWITCH_BODY}")"
  echo "HTTP status : ${SWITCH_STATUS:-none}"
  echo "${SWITCH_SUMMARY}"
  save_artifact "02c-admin-api-switch-config.json" "${SWITCH_BODY}"

  SW_VLAN_MAP="$(printf '%s\n' "${SWITCH_BODY}" | jq -r '.item.VlanMap // empty' 2>/dev/null || true)"
  SW_CORP_VLAN="$(printf '%s\n' "${SWITCH_BODY}" | jq -r '.item["corp-staffVlan"] // empty' 2>/dev/null || true)"
  SW_REG_VLAN="$(printf '%s\n' "${SWITCH_BODY}" | jq -r '.item.registrationVlan // empty' 2>/dev/null || true)"
  if [[ "${SWITCH_STATUS}" == "200" && "${SW_VLAN_MAP}" == "Y" && "${SW_CORP_VLAN}" == "${REG_NODE_VLAN}" && "${SW_REG_VLAN}" == "${UNREG_NODE_VLAN}" ]]; then
    record_pass "2.3-admin-api-switch-config" "Switch ${NAS_IP} config verified via API (VlanMap=${SW_VLAN_MAP}, corp-staffVlan=${SW_CORP_VLAN}, registrationVlan=${SW_REG_VLAN})"
  else
    record_fail "2.3-admin-api-switch-config" "Switch ${NAS_IP} API config check failed (HTTP ${SWITCH_STATUS:-none}, VlanMap=${SW_VLAN_MAP:-none}, corp-staffVlan=${SW_CORP_VLAN:-none}, registrationVlan=${SW_REG_VLAN:-none})"
  fi
else
  record_fail "2.3-admin-api-switch-config" "Skipped because Admin API login failed"
fi

# ---------------------------------------------------------------------------
# 3. RADIUS Authentication & MAB VLAN Placement (Local Authenticator Substitute)
# ---------------------------------------------------------------------------
log_section "3. RADIUS Authentication & MAB VLAN Placement (Local Authenticator Substitute)"

RADIUS_SERVICE="${PF_RADIUS_SERVICE:-}"
if [[ -z "${RADIUS_SERVICE}" ]]; then
  RADIUS_SERVICE="$(docker compose ps --services 2>/dev/null | grep -E '^(radiusd-auth|radiusd|freeradius)$' | head -n1 || true)"
fi
if [[ -z "${RADIUS_SERVICE}" ]]; then
  RADIUS_SERVICE="$(docker compose ps --services 2>/dev/null | grep -i 'radius' | head -n1 || true)"
fi

RADIUS_HOST="${PF_RADIUS_HOST:-127.0.0.1}"

if [[ -z "${RADIUS_SERVICE}" ]]; then
  record_fail "3.0-radius-service" "Could not find RADIUS compose service"
else
  echo "Local authenticator substitute: radclient inside '${RADIUS_SERVICE}' -> ${RADIUS_HOST}:${RADIUS_PORT} (NAS-IP-Address=${NAS_IP})"
  echo "Note: radclient is used instead of bare radtest so Calling-Station-Id and NAS-IP-Address are sent as required by PacketFence NAC authorization."

  # 3a. Valid test user auth (labuser1 / LabUserPass2026!)
  CMD_RAD_OK="printf 'User-Name = \"${TEST_USER}\"\\nUser-Password = \"***\"\\nCalling-Station-Id = \"${REG_NODE_MAC}\"\\nCalled-Station-Id = \"02-00-00-00-00-10\"\\nNAS-IP-Address = ${NAS_IP}\\nNAS-Port = 1\\nNAS-Port-Type = Ethernet\\n' | docker compose exec -T ${RADIUS_SERVICE} radclient -x ${RADIUS_HOST}:${RADIUS_PORT} auth ${RADIUS_SECRET}"
  echo ""
  echo "\$ ${CMD_RAD_OK}"
  RAD_OK_OUT="$(printf 'User-Name = "%s"\nUser-Password = "%s"\nCalling-Station-Id = "%s"\nCalled-Station-Id = "02-00-00-00-00-10"\nNAS-IP-Address = %s\nNAS-Port = 1\nNAS-Port-Type = Ethernet\n' \
    "${TEST_USER}" "${TEST_PASS}" "${REG_NODE_MAC}" "${NAS_IP}" | \
    docker compose exec -T "${RADIUS_SERVICE}" radclient -x "${RADIUS_HOST}:${RADIUS_PORT}" auth "${RADIUS_SECRET}" 2>&1 || true)"
  echo "${RAD_OK_OUT}"
  save_artifact "03a-radius-user-accept.txt" "\$ ${CMD_RAD_OK}"$'\n'"${RAD_OK_OUT}"

  if printf '%s\n' "${RAD_OK_OUT}" | grep -q 'Access-Accept'; then
    VLAN_ATTR="$(printf '%s\n' "${RAD_OK_OUT}" | grep -i 'Tunnel-Private-Group-Id' | head -n1 | xargs || true)"
    FILTER_ATTR="$(printf '%s\n' "${RAD_OK_OUT}" | grep -i 'Filter-Id' | head -n1 | xargs || true)"
    if printf '%s\n' "${RAD_OK_OUT}" | grep -Eq "Tunnel-Private-Group-Id(:[0-9]+)? = \"?${TEST_USER_VLAN}\"?"; then
      record_pass "3.1-radius-valid-user" "${TEST_USER} returned Access-Accept (${VLAN_ATTR}${FILTER_ATTR:+, ${FILTER_ATTR}})"
    else
      record_fail "3.1-radius-valid-user" "${TEST_USER} returned Access-Accept but missing expected Tunnel-Private-Group-Id=${TEST_USER_VLAN} (got: ${VLAN_ATTR:-none})"
    fi
  else
    record_fail "3.1-radius-valid-user" "${TEST_USER} did not return Access-Accept"
  fi

  # 3b. Wrong password for labuser1
  CMD_RAD_BAD="printf 'User-Name = \"${TEST_USER}\"\\nUser-Password = \"${WRONG_PASS}\"\\nCalling-Station-Id = \"${REG_NODE_MAC}\"\\nCalled-Station-Id = \"02-00-00-00-00-10\"\\nNAS-IP-Address = ${NAS_IP}\\nNAS-Port = 1\\nNAS-Port-Type = Ethernet\\n' | docker compose exec -T ${RADIUS_SERVICE} radclient -x ${RADIUS_HOST}:${RADIUS_PORT} auth ${RADIUS_SECRET}"
  echo ""
  echo "\$ ${CMD_RAD_BAD}"
  RAD_BAD_OUT="$(printf 'User-Name = "%s"\nUser-Password = "%s"\nCalling-Station-Id = "%s"\nCalled-Station-Id = "02-00-00-00-00-10"\nNAS-IP-Address = %s\nNAS-Port = 1\nNAS-Port-Type = Ethernet\n' \
    "${TEST_USER}" "${WRONG_PASS}" "${REG_NODE_MAC}" "${NAS_IP}" | \
    docker compose exec -T "${RADIUS_SERVICE}" radclient -x "${RADIUS_HOST}:${RADIUS_PORT}" auth "${RADIUS_SECRET}" 2>&1 || true)"
  echo "${RAD_BAD_OUT}"
  save_artifact "03b-radius-user-reject.txt" "\$ ${CMD_RAD_BAD}"$'\n'"${RAD_BAD_OUT}"

  if printf '%s\n' "${RAD_BAD_OUT}" | grep -q 'Access-Reject'; then
    record_pass "3.2-radius-wrong-password" "${TEST_USER} with wrong password (${WRONG_PASS}) returned Access-Reject"
  else
    record_fail "3.2-radius-wrong-password" "${TEST_USER} with wrong password did not return Access-Reject"
  fi

  # 3c. MAB registered node -> VLAN 100
  REG_MAC_COMPACT="$(echo "${REG_NODE_MAC}" | tr -d ':-' | tr '[:upper:]' '[:lower:]')"
  CMD_MAB_REG="printf 'User-Name = \"${REG_MAC_COMPACT}\"\\nUser-Password = \"${REG_MAC_COMPACT}\"\\nCalling-Station-Id = \"${REG_NODE_MAC}\"\\nCalled-Station-Id = \"02-00-00-00-00-10\"\\nNAS-IP-Address = ${NAS_IP}\\nNAS-Port = 1\\nNAS-Port-Type = Ethernet\\nService-Type = Call-Check\\n' | docker compose exec -T ${RADIUS_SERVICE} radclient -x ${RADIUS_HOST}:${RADIUS_PORT} auth ${RADIUS_SECRET}"
  echo ""
  echo "\$ ${CMD_MAB_REG}"
  MAB_REG_OUT="$(printf 'User-Name = "%s"\nUser-Password = "%s"\nCalling-Station-Id = "%s"\nCalled-Station-Id = "02-00-00-00-00-10"\nNAS-IP-Address = %s\nNAS-Port = 1\nNAS-Port-Type = Ethernet\nService-Type = Call-Check\n' \
    "${REG_MAC_COMPACT}" "${REG_MAC_COMPACT}" "${REG_NODE_MAC}" "${NAS_IP}" | \
    docker compose exec -T "${RADIUS_SERVICE}" radclient -x "${RADIUS_HOST}:${RADIUS_PORT}" auth "${RADIUS_SECRET}" 2>&1 || true)"
  echo "${MAB_REG_OUT}"
  save_artifact "03c-radius-mab-registered.txt" "\$ ${CMD_MAB_REG}"$'\n'"${MAB_REG_OUT}"

  if printf '%s\n' "${MAB_REG_OUT}" | grep -q 'Access-Accept' && \
     printf '%s\n' "${MAB_REG_OUT}" | grep -Eq "Tunnel-Private-Group-Id(:[0-9]+)? = \"?${REG_NODE_VLAN}\"?"; then
    MAB_REG_FILTER="$(printf '%s\n' "${MAB_REG_OUT}" | grep -i 'Filter-Id' | head -n1 | xargs || true)"
    record_pass "3.3-radius-mab-registered" "Registered node ${REG_NODE_MAC} returned Access-Accept with Tunnel-Private-Group-Id = \"${REG_NODE_VLAN}\"${MAB_REG_FILTER:+ (${MAB_REG_FILTER})}"
  else
    record_fail "3.3-radius-mab-registered" "Registered node ${REG_NODE_MAC} did not return Access-Accept with Tunnel-Private-Group-Id = \"${REG_NODE_VLAN}\""
  fi

  # 3d. MAB unregistered node -> VLAN 20
  UNREG_MAC_COMPACT="$(echo "${UNREG_NODE_MAC}" | tr -d ':-' | tr '[:upper:]' '[:lower:]')"
  CMD_MAB_UNREG="printf 'User-Name = \"${UNREG_MAC_COMPACT}\"\\nUser-Password = \"${UNREG_MAC_COMPACT}\"\\nCalling-Station-Id = \"${UNREG_NODE_MAC}\"\\nCalled-Station-Id = \"02-00-00-00-00-10\"\\nNAS-IP-Address = ${NAS_IP}\\nNAS-Port = 2\\nNAS-Port-Type = Ethernet\\nService-Type = Call-Check\\n' | docker compose exec -T ${RADIUS_SERVICE} radclient -x ${RADIUS_HOST}:${RADIUS_PORT} auth ${RADIUS_SECRET}"
  echo ""
  echo "\$ ${CMD_MAB_UNREG}"
  MAB_UNREG_OUT="$(printf 'User-Name = "%s"\nUser-Password = "%s"\nCalling-Station-Id = "%s"\nCalled-Station-Id = "02-00-00-00-00-10"\nNAS-IP-Address = %s\nNAS-Port = 2\nNAS-Port-Type = Ethernet\nService-Type = Call-Check\n' \
    "${UNREG_MAC_COMPACT}" "${UNREG_MAC_COMPACT}" "${UNREG_NODE_MAC}" "${NAS_IP}" | \
    docker compose exec -T "${RADIUS_SERVICE}" radclient -x "${RADIUS_HOST}:${RADIUS_PORT}" auth "${RADIUS_SECRET}" 2>&1 || true)"
  echo "${MAB_UNREG_OUT}"
  save_artifact "03d-radius-mab-unregistered.txt" "\$ ${CMD_MAB_UNREG}"$'\n'"${MAB_UNREG_OUT}"

  if printf '%s\n' "${MAB_UNREG_OUT}" | grep -q 'Access-Accept' && \
     printf '%s\n' "${MAB_UNREG_OUT}" | grep -Eq "Tunnel-Private-Group-Id(:[0-9]+)? = \"?${UNREG_NODE_VLAN}\"?"; then
    MAB_UNREG_FILTER="$(printf '%s\n' "${MAB_UNREG_OUT}" | grep -i 'Filter-Id' | head -n1 | xargs || true)"
    record_pass "3.4-radius-mab-unregistered" "Unregistered node ${UNREG_NODE_MAC} returned Access-Accept with Tunnel-Private-Group-Id = \"${UNREG_NODE_VLAN}\"${MAB_UNREG_FILTER:+ (${MAB_UNREG_FILTER})}"
  else
    record_fail "3.4-radius-mab-unregistered" "Unregistered node ${UNREG_NODE_MAC} did not return Access-Accept with Tunnel-Private-Group-Id = \"${UNREG_NODE_VLAN}\""
  fi
fi

# ---------------------------------------------------------------------------
# 4. Node Registration & Role Visibility (Admin API + pfcmd)
# ---------------------------------------------------------------------------
log_section "4. Node Registration & Role Visibility (Admin API + pfcmd)"

if [[ -n "${API_TOKEN}" ]]; then
  CMD_NODES_LIST="curl -sk -H 'Authorization: Bearer <TOKEN>' ${ADMIN_API_URL}/nodes"
  echo "\$ ${CMD_NODES_LIST}"
  NODES_LIST_JSON="$(curl -sk --max-time 15 -H "Authorization: Bearer ${API_TOKEN}" "${ADMIN_API_URL}/nodes" 2>&1 || true)"
  echo "${NODES_LIST_JSON}" | jq '{count: (.items | length), items: [.items[] | {mac, computername, pid, status}]}' 2>/dev/null || echo "${NODES_LIST_JSON}"
  save_artifact "04a-api-nodes-list.json" "${NODES_LIST_JSON}"

  HAS_REG_IN_LIST="$(printf '%s\n' "${NODES_LIST_JSON}" | jq -r --arg m "${REG_NODE_MAC}" '[.items[]? | select(.mac == $m)] | length' 2>/dev/null || echo "0")"
  HAS_UNREG_IN_LIST="$(printf '%s\n' "${NODES_LIST_JSON}" | jq -r --arg m "${UNREG_NODE_MAC}" '[.items[]? | select(.mac == $m)] | length' 2>/dev/null || echo "0")"
  if [[ "${HAS_REG_IN_LIST}" -ge 1 && "${HAS_UNREG_IN_LIST}" -ge 1 ]]; then
    record_pass "4.1-api-nodes-list" "GET ${ADMIN_API_URL}/nodes lists both ${REG_NODE_MAC} and ${UNREG_NODE_MAC}"
  else
    record_fail "4.1-api-nodes-list" "GET ${ADMIN_API_URL}/nodes missing expected MACs (reg=${HAS_REG_IN_LIST}, unreg=${HAS_UNREG_IN_LIST})"
  fi

  CMD_NODE_REG="curl -sk -H 'Authorization: Bearer <TOKEN>' ${ADMIN_API_URL}/node/${REG_NODE_MAC}"
  echo ""
  echo "\$ ${CMD_NODE_REG}"
  NODE_REG_JSON="$(curl -sk --max-time 15 -H "Authorization: Bearer ${API_TOKEN}" "${ADMIN_API_URL}/node/${REG_NODE_MAC}" 2>&1 || true)"
  echo "${NODE_REG_JSON}" | jq '{mac: .item.mac, computername: .item.computername, pid: .item.pid, status: .item.status, category: .item.category, last_role: .item.last_role, last_vlan: .item.last_vlan, last_switch: .item.last_switch}' 2>/dev/null || echo "${NODE_REG_JSON}"
  save_artifact "04b-api-node-registered.json" "${NODE_REG_JSON}"

  OBS_REG_STATUS="$(printf '%s\n' "${NODE_REG_JSON}" | jq -r '.item.status // empty' 2>/dev/null || true)"
  OBS_REG_ROLE="$(printf '%s\n' "${NODE_REG_JSON}" | jq -r '.item.category // .item.role // empty' 2>/dev/null || true)"
  OBS_REG_VLAN="$(printf '%s\n' "${NODE_REG_JSON}" | jq -r '.item.last_vlan // empty' 2>/dev/null || true)"

  if [[ "${OBS_REG_STATUS}" == "reg" && "${OBS_REG_ROLE}" == "${REG_NODE_ROLE}" && "${OBS_REG_VLAN}" == "${REG_NODE_VLAN}" ]]; then
    record_pass "4.2-api-registered-node" "Node ${REG_NODE_MAC} visible via Admin API: status=${OBS_REG_STATUS}, role=${OBS_REG_ROLE}, last_vlan=${OBS_REG_VLAN}"
  else
    record_fail "4.2-api-registered-node" "Node ${REG_NODE_MAC} mismatch: status=${OBS_REG_STATUS:-none} (expected reg), role=${OBS_REG_ROLE:-none} (expected ${REG_NODE_ROLE}), last_vlan=${OBS_REG_VLAN:-none} (expected ${REG_NODE_VLAN})"
  fi

  CMD_NODE_UNREG="curl -sk -H 'Authorization: Bearer <TOKEN>' ${ADMIN_API_URL}/node/${UNREG_NODE_MAC}"
  echo ""
  echo "\$ ${CMD_NODE_UNREG}"
  NODE_UNREG_JSON="$(curl -sk --max-time 15 -H "Authorization: Bearer ${API_TOKEN}" "${ADMIN_API_URL}/node/${UNREG_NODE_MAC}" 2>&1 || true)"
  echo "${NODE_UNREG_JSON}" | jq '{mac: .item.mac, computername: .item.computername, pid: .item.pid, status: .item.status, category: .item.category, last_role: .item.last_role, last_vlan: .item.last_vlan, last_switch: .item.last_switch}' 2>/dev/null || echo "${NODE_UNREG_JSON}"
  save_artifact "04c-api-node-unregistered.json" "${NODE_UNREG_JSON}"

  OBS_UNREG_STATUS="$(printf '%s\n' "${NODE_UNREG_JSON}" | jq -r '.item.status // empty' 2>/dev/null || true)"
  OBS_UNREG_VLAN="$(printf '%s\n' "${NODE_UNREG_JSON}" | jq -r '.item.last_vlan // empty' 2>/dev/null || true)"
  if [[ "${OBS_UNREG_STATUS}" == "unreg" && "${OBS_UNREG_VLAN}" == "${UNREG_NODE_VLAN}" ]]; then
    record_pass "4.3-api-unregistered-node" "Node ${UNREG_NODE_MAC} visible via Admin API: status=${OBS_UNREG_STATUS}, last_vlan=${OBS_UNREG_VLAN}"
  else
    record_fail "4.3-api-unregistered-node" "Node ${UNREG_NODE_MAC} mismatch: status=${OBS_UNREG_STATUS:-none} (expected unreg), last_vlan=${OBS_UNREG_VLAN:-none} (expected ${UNREG_NODE_VLAN})"
  fi
else
  record_fail "4.1-api-nodes-list" "Skipped because Admin API login failed"
  record_fail "4.2-api-registered-node" "Skipped because Admin API login failed"
  record_fail "4.3-api-unregistered-node" "Skipped because Admin API login failed"
fi

# pfcmd verification
PFCMD_SERVICE="${PF_PFCMD_SERVICE:-pfperl-api}"
CMD_PFCMD_REG="docker compose exec -T ${PFCMD_SERVICE} /usr/local/pf/bin/pfcmd node view ${REG_NODE_MAC}"
CMD_PFCMD_UNREG="docker compose exec -T ${PFCMD_SERVICE} /usr/local/pf/bin/pfcmd node view ${UNREG_NODE_MAC}"
echo ""
echo "\$ ${CMD_PFCMD_REG}"
PFCMD_REG_OUT="$(docker compose exec -T "${PFCMD_SERVICE}" /usr/local/pf/bin/pfcmd node view "${REG_NODE_MAC}" 2>&1 || true)"
echo "${PFCMD_REG_OUT}"
echo ""
echo "\$ ${CMD_PFCMD_UNREG}"
PFCMD_UNREG_OUT="$(docker compose exec -T "${PFCMD_SERVICE}" /usr/local/pf/bin/pfcmd node view "${UNREG_NODE_MAC}" 2>&1 || true)"
echo "${PFCMD_UNREG_OUT}"
save_artifact "04d-pfcmd-node-view.txt" "\$ ${CMD_PFCMD_REG}"$'\n'"${PFCMD_REG_OUT}"$'\n\n'"\$ ${CMD_PFCMD_UNREG}"$'\n'"${PFCMD_UNREG_OUT}"

if printf '%s\n' "${PFCMD_REG_OUT}" | grep -qE "^${REG_NODE_MAC}\|.*\|${REG_NODE_ROLE}\|reg\|.*\|${REG_NODE_VLAN}\|" && \
   printf '%s\n' "${PFCMD_UNREG_OUT}" | grep -qE "^${UNREG_NODE_MAC}\|.*\|unreg\|.*\|${UNREG_NODE_VLAN}\|"; then
  record_pass "4.4-pfcmd-node-view" "pfcmd confirms ${REG_NODE_MAC} (${REG_NODE_ROLE}, reg, VLAN ${REG_NODE_VLAN}) and ${UNREG_NODE_MAC} (unreg, VLAN ${UNREG_NODE_VLAN})"
else
  record_fail "4.4-pfcmd-node-view" "pfcmd output did not match expected status/role/VLAN for ${REG_NODE_MAC} and ${UNREG_NODE_MAC}"
fi

# ---------------------------------------------------------------------------
# 5. Captive Portal Reachability (HTTP 8080 & HTTPS 8443)
# ---------------------------------------------------------------------------
log_section "5. Captive Portal Reachability"

CMD_PORTAL_HTTP="curl -sSL -D - --max-time 15 -w '\nHTTP_STATUS:%{http_code}\n' ${PORTAL_HTTP_URL}/captive-portal"
echo "\$ ${CMD_PORTAL_HTTP}"
PORTAL_HTTP_RESP="$(curl -sSL -D - --max-time 15 -w '\nHTTP_STATUS:%{http_code}\n' "${PORTAL_HTTP_URL}/captive-portal" 2>&1 || true)"
PORTAL_HTTP_STATUS="$(printf '%s\n' "${PORTAL_HTTP_RESP}" | awk -F: '/^HTTP_STATUS:/{print $2}' | tail -n1)"
PORTAL_HTTP_TITLE="$(printf '%s\n' "${PORTAL_HTTP_RESP}" | grep -iEo '<title[^>]*>[^<]*</title>' | head -n1 || true)"
echo "HTTP status : ${PORTAL_HTTP_STATUS:-none}"
echo "HTML title  : ${PORTAL_HTTP_TITLE:-none}"
save_artifact "05a-captive-portal-http.txt" "\$ ${CMD_PORTAL_HTTP}"$'\n'"${PORTAL_HTTP_RESP}"

if [[ "${PORTAL_HTTP_STATUS}" == "200" ]] && printf '%s\n' "${PORTAL_HTTP_RESP}" | grep -qiE 'PacketFence Registration system|captive-portal|PacketFence'; then
  record_pass "5.1-captive-portal-http" "Captive portal HTTP reachable at ${PORTAL_HTTP_URL}/captive-portal (HTTP ${PORTAL_HTTP_STATUS}, ${PORTAL_HTTP_TITLE:-matched})"
else
  record_fail "5.1-captive-portal-http" "Captive portal HTTP check failed at ${PORTAL_HTTP_URL}/captive-portal (HTTP ${PORTAL_HTTP_STATUS:-none})"
fi

CMD_PORTAL_HTTPS="curl -skSL -D - --max-time 15 -w '\nHTTP_STATUS:%{http_code}\n' ${PORTAL_HTTPS_URL}/captive-portal"
echo ""
echo "\$ ${CMD_PORTAL_HTTPS}"
PORTAL_HTTPS_RESP="$(curl -skSL -D - --max-time 15 -w '\nHTTP_STATUS:%{http_code}\n' "${PORTAL_HTTPS_URL}/captive-portal" 2>&1 || true)"
PORTAL_HTTPS_STATUS="$(printf '%s\n' "${PORTAL_HTTPS_RESP}" | awk -F: '/^HTTP_STATUS:/{print $2}' | tail -n1)"
PORTAL_HTTPS_TITLE="$(printf '%s\n' "${PORTAL_HTTPS_RESP}" | grep -iEo '<title[^>]*>[^<]*</title>' | head -n1 || true)"
echo "HTTP status : ${PORTAL_HTTPS_STATUS:-none}"
echo "HTML title  : ${PORTAL_HTTPS_TITLE:-none}"
save_artifact "05b-captive-portal-https.txt" "\$ ${CMD_PORTAL_HTTPS}"$'\n'"${PORTAL_HTTPS_RESP}"

if [[ "${PORTAL_HTTPS_STATUS}" == "200" ]] && printf '%s\n' "${PORTAL_HTTPS_RESP}" | grep -qiE 'PacketFence Registration system|captive-portal|PacketFence'; then
  record_pass "5.2-captive-portal-https" "Captive portal HTTPS reachable at ${PORTAL_HTTPS_URL}/captive-portal (HTTP ${PORTAL_HTTPS_STATUS}, ${PORTAL_HTTPS_TITLE:-matched})"
else
  record_fail "5.2-captive-portal-https" "Captive portal HTTPS check failed at ${PORTAL_HTTPS_URL}/captive-portal (HTTP ${PORTAL_HTTPS_STATUS:-none})"
fi

# ---------------------------------------------------------------------------
# Final Summary
# ---------------------------------------------------------------------------
log_section "SUMMARY"
SUMMARY_TEXT=""
for line in "${RESULTS[@]}"; do
  echo "  ${line}"
  SUMMARY_TEXT+="${line}"$'\n'
done
echo ""
echo "TOTAL PASSED: ${PASS_COUNT}"
echo "TOTAL FAILED: ${FAIL_COUNT}"
SUMMARY_TEXT+=$'\n'"TOTAL PASSED: ${PASS_COUNT}"$'\n'"TOTAL FAILED: ${FAIL_COUNT}"
save_artifact "summary.txt" "${SUMMARY_TEXT}"

if [[ "${FAIL_COUNT}" -gt 0 ]]; then
  echo "RESULT: FAILED"
  exit 1
fi

echo "RESULT: PASSED"
exit 0
