#!/usr/bin/env bash
set -euo pipefail

# Ensure clean, ANSI-free Docker Compose output for readable logs and transcripts.
export COMPOSE_PROGRESS=plain
export NO_COLOR=1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${REPO_ROOT}"

PRIMARY_NAME="kea-primary"
PRIMARY_IP="172.28.10.11"
PRIMARY_URL="http://${PRIMARY_IP}:8000/"

STANDBY_NAME="kea-standby"
STANDBY_IP="172.28.10.12"
STANDBY_URL="http://${STANDBY_IP}:8000/"

POOL_PREFIX="172.28.10."
POOL_START=100
POOL_END=120

STARTUP_WAIT_SECONDS=30
FAILOVER_WAIT_SECONDS=25
RECOVERY_WAIT_SECONDS=30

PASS_COUNT=0
LAST_LEASE_IP=""
LAST_LEASE_MAC=""

banner() {
    echo ""
    echo "========================================================================"
    echo "$*"
    echo "========================================================================"
}

info() {
    echo "[INFO] $*"
}

pass() {
    PASS_COUNT=$((PASS_COUNT + 1))
    echo "PASS: $*"
}

fail() {
    echo "FAIL: $*" >&2
    exit 1
}

assert_eq() {
    local actual="$1"
    local expected="$2"
    local msg="$3"
    if [[ "${actual}" != "${expected}" ]]; then
        fail "${msg} (expected='${expected}', actual='${actual}')"
    fi
}

assert_ne() {
    local actual="$1"
    local unexpected="$2"
    local msg="$3"
    if [[ "${actual}" == "${unexpected}" ]]; then
        fail "${msg} (value unexpectedly equal to '${unexpected}')"
    fi
}

assert_contains() {
    local haystack="$1"
    local needle="$2"
    local msg="$3"
    if ! grep -Fq -- "${needle}" <<<"${haystack}"; then
        fail "${msg} (expected to find '${needle}')"
    fi
}

assert_ip_in_pool() {
    local ip="$1"
    local msg="$2"
    if [[ ! "${ip}" =~ ^172\.28\.10\.([0-9]{1,3})$ ]]; then
        fail "${msg} (IP '${ip}' is not in 172.28.10.0/24)"
    fi
    local last_octet=$((10#${BASH_REMATCH[1]}))
    if (( last_octet < POOL_START || last_octet > POOL_END )); then
        fail "${msg} (IP '${ip}' outside pool ${POOL_PREFIX}${POOL_START}-${POOL_PREFIX}${POOL_END})"
    fi
}

jq_run() {
    if command -v jq >/dev/null 2>&1; then
        jq "$@"
    else
        docker compose exec -T lab-ctl jq "$@"
    fi
}

kea_api() {
    local url="$1"
    local payload="$2"
    docker compose exec -T lab-ctl curl -sfS --max-time 3 -X POST \
        -H "Content-Type: application/json" \
        -d "${payload}" \
        "${url}"
}

assert_container_running() {
    local name="$1"
    local running
    running="$(docker inspect -f '{{.State.Running}}' "${name}" 2>/dev/null || echo "false")"
    assert_eq "${running}" "true" "Container '${name}' must be running"
}

assert_container_stopped() {
    local name="$1"
    local running
    running="$(docker inspect -f '{{.State.Running}}' "${name}" 2>/dev/null || echo "false")"
    assert_eq "${running}" "false" "Container '${name}' must be stopped"
}

run_clean_and_up() {
    local context="$1"
    if command -v make >/dev/null 2>&1; then
        info "${context}: invoking 'make clean && make up'"
        make clean
        make up
    else
        info "${context}: 'make' is not installed on host; running exact Makefile clean and up commands"
        info "  + docker compose down -v --remove-orphans"
        docker compose down -v --remove-orphans
        info "  + rm -rf logs leases data runtime tmp *.leases *.leases.* *.csv *.csv.* *.log *.pid *.sock *.tmp"
        rm -rf logs leases data runtime tmp *.leases *.leases.* *.csv *.csv.* *.log *.pid *.sock *.tmp
        if docker image inspect kea-dhcp-ha-lab-client:bookworm >/dev/null 2>&1; then
            info "  + docker compose up -d"
            docker compose up -d
        else
            info "  + docker compose up -d --build (client image not built yet)"
            docker compose up -d --build
        fi
    fi
}

get_client_mac() {
    local client="$1"
    docker compose exec -T "${client}" cat /sys/class/net/eth0/address | tr '[:upper:]' '[:lower:]' | tr -d '\r\n'
}

get_client_eth0_ipv4() {
    local client="$1"
    docker compose exec -T "${client}" ip -4 -o addr show dev eth0 \
        | awk '{print $4}' | cut -d/ -f1 | head -n1 | tr -d '\r\n'
}

get_last_lease_field() {
    local lease_file_content="$1"
    local kind="$2"
    case "${kind}" in
        ip)
            awk '/fixed-address/ {gsub(/;/, "", $2); val=$2} END {print val}' <<<"${lease_file_content}"
            ;;
        server)
            awk '/option dhcp-server-identifier/ {gsub(/;/, "", $3); val=$3} END {print val}' <<<"${lease_file_content}"
            ;;
        *)
            fail "Unknown lease field requested: ${kind}"
            ;;
    esac
}

wait_for_pair_healthy() {
    local max_wait="$1"
    local label="$2"
    local elapsed=0
    local p_resp="" s_resp=""
    local p_state="" p_intouch="" p_scopes=""
    local s_state="" s_intouch="" s_scopes=""

    info "${label}: waiting up to ${max_wait}s for both partners to reach hot-standby (in-touch: true)..."
    while (( elapsed <= max_wait )); do
        p_resp="$(kea_api "${PRIMARY_URL}" '{"command":"status-get"}' 2>/dev/null || true)"
        s_resp="$(kea_api "${STANDBY_URL}" '{"command":"status-get"}' 2>/dev/null || true)"

        if [[ -n "${p_resp}" && -n "${s_resp}" ]]; then
            p_state="$(jq_run -r '.[0].arguments."high-availability"[0]."ha-servers".local.state // ""' <<<"${p_resp}" 2>/dev/null || true)"
            p_intouch="$(jq_run -r '.[0].arguments."high-availability"[0]."ha-servers".remote."in-touch" // false' <<<"${p_resp}" 2>/dev/null || true)"
            p_scopes="$(jq_run -c '.[0].arguments."high-availability"[0]."ha-servers".local.scopes // []' <<<"${p_resp}" 2>/dev/null || true)"

            s_state="$(jq_run -r '.[0].arguments."high-availability"[0]."ha-servers".local.state // ""' <<<"${s_resp}" 2>/dev/null || true)"
            s_intouch="$(jq_run -r '.[0].arguments."high-availability"[0]."ha-servers".remote."in-touch" // false' <<<"${s_resp}" 2>/dev/null || true)"
            s_scopes="$(jq_run -c '.[0].arguments."high-availability"[0]."ha-servers".local.scopes // []' <<<"${s_resp}" 2>/dev/null || true)"

            if [[ "${p_state}" == "hot-standby" && "${p_intouch}" == "true" && "${p_scopes}" == '["kea-primary"]' \
               && "${s_state}" == "hot-standby" && "${s_intouch}" == "true" && "${s_scopes}" == '[]' ]]; then
                info "${label}: pair converged to hot-standby in ${elapsed}s"
                break
            fi
        fi

        if (( elapsed == max_wait )); then
            echo "--- Last primary status-get ---" >&2
            echo "${p_resp:-<no response>}" >&2
            echo "--- Last standby status-get ---" >&2
            echo "${s_resp:-<no response>}" >&2
            fail "${label}: timed out after ${max_wait}s waiting for hot-standby pair (primary=${p_state}/in-touch=${p_intouch}/scopes=${p_scopes}, standby=${s_state}/in-touch=${s_intouch}/scopes=${s_scopes})"
        fi

        sleep 1
        elapsed=$((elapsed + 1))
    done

    echo "--- ${PRIMARY_NAME} (${PRIMARY_URL}) status-get high-availability ---"
    jq_run '.[0].arguments."high-availability"' <<<"${p_resp}"
    echo "--- ${STANDBY_NAME} (${STANDBY_URL}) status-get high-availability ---"
    jq_run '.[0].arguments."high-availability"' <<<"${s_resp}"

    assert_eq "$(jq_run -r '.[0].result' <<<"${p_resp}")" "0" "${label}: primary status-get result must be 0"
    assert_eq "$(jq_run -r '.[0].result' <<<"${s_resp}")" "0" "${label}: standby status-get result must be 0"
    assert_eq "${p_state}" "hot-standby" "${label}: primary state must be hot-standby"
    assert_eq "${p_intouch}" "true" "${label}: primary remote.in-touch must be true"
    assert_eq "${p_scopes}" '["kea-primary"]' "${label}: primary scopes must be [\"kea-primary\"]"
    assert_eq "${s_state}" "hot-standby" "${label}: standby state must be hot-standby"
    assert_eq "${s_intouch}" "true" "${label}: standby remote.in-touch must be true"
    assert_eq "${s_scopes}" '[]' "${label}: standby scopes must be []"

    local p_hb s_hb
    p_hb="$(kea_api "${PRIMARY_URL}" '{"command":"ha-heartbeat"}')"
    s_hb="$(kea_api "${STANDBY_URL}" '{"command":"ha-heartbeat"}')"

    echo "--- ${PRIMARY_NAME} (${PRIMARY_URL}) ha-heartbeat ---"
    jq_run '.' <<<"${p_hb}"
    echo "--- ${STANDBY_NAME} (${STANDBY_URL}) ha-heartbeat ---"
    jq_run '.' <<<"${s_hb}"

    assert_eq "$(jq_run -r '.[0].result' <<<"${p_hb}")" "0" "${label}: primary ha-heartbeat result must be 0"
    assert_eq "$(jq_run -r '.[0].arguments.state' <<<"${p_hb}")" "hot-standby" "${label}: primary ha-heartbeat state must be hot-standby"
    assert_eq "$(jq_run -c '.[0].arguments.scopes' <<<"${p_hb}")" '["kea-primary"]' "${label}: primary ha-heartbeat scopes must be [\"kea-primary\"]"

    assert_eq "$(jq_run -r '.[0].result' <<<"${s_hb}")" "0" "${label}: standby ha-heartbeat result must be 0"
    assert_eq "$(jq_run -r '.[0].arguments.state' <<<"${s_hb}")" "hot-standby" "${label}: standby ha-heartbeat state must be hot-standby"
    assert_eq "$(jq_run -c '.[0].arguments.scopes' <<<"${s_hb}")" '[]' "${label}: standby ha-heartbeat scopes must be []"
}

check_pair_healthy() {
    local label="$1"
    echo "--- docker compose ps ---"
    docker compose ps
    assert_container_running "${PRIMARY_NAME}"
    assert_container_running "${STANDBY_NAME}"
    assert_container_running "lab-ctl"
    wait_for_pair_healthy "${STARTUP_WAIT_SECONDS}" "${label}"
    pass "${label}: both ${PRIMARY_NAME} and ${STANDBY_NAME} running and in hot-standby (in-touch: true, scopes verified)"
}

acquire_and_verify_lease() {
    local client="$1"
    local expected_srv_ip="$2"
    local expected_srv_name="$3"
    local label="$4"

    local mac dhclient_out lease_file eth0_ip lease_ip lease_srv server_log_matches
    mac="$(get_client_mac "${client}")"
    [[ -n "${mac}" ]] || fail "${label}: failed to read MAC address on ${client}"
    info "${label}: ${client} eth0 MAC=${mac}; flushing eth0 and running real dhclient..."

    dhclient_out="$(docker compose exec -T "${client}" bash -c '
        pkill dhclient 2>/dev/null || true
        rm -f /var/lib/dhcp/dhclient.leases /run/dhclient.pid
        ip addr flush dev eth0
        dhclient -v -1 -pf /run/dhclient.pid -lf /var/lib/dhcp/dhclient.leases eth0
    ' 2>&1)"

    echo "--- ${client} dhclient output ---"
    echo "${dhclient_out}"

    lease_file="$(docker compose exec -T "${client}" cat /var/lib/dhcp/dhclient.leases)"
    echo "--- ${client} /var/lib/dhcp/dhclient.leases ---"
    echo "${lease_file}"

    eth0_ip="$(get_client_eth0_ipv4 "${client}")"
    lease_ip="$(get_last_lease_field "${lease_file}" ip)"
    lease_srv="$(get_last_lease_field "${lease_file}" server)"

    info "${label}: eth0 IP=${eth0_ip}, lease fixed-address=${lease_ip}, dhcp-server-identifier=${lease_srv}"

    [[ -n "${eth0_ip}" ]] || fail "${label}: ${client} eth0 has no IPv4 address after dhclient"
    assert_eq "${eth0_ip}" "${lease_ip}" "${label}: ${client} eth0 IP must match fixed-address in dhclient.leases"
    assert_ip_in_pool "${eth0_ip}" "${label}: ${client} leased IP must fall inside pool ${POOL_PREFIX}${POOL_START}-${POOL_PREFIX}${POOL_END}"
    assert_contains "${dhclient_out}" "DHCPACK of ${eth0_ip} from ${expected_srv_ip}" \
        "${label}: dhclient output must confirm DHCPACK of ${eth0_ip} from ${expected_srv_ip} (${expected_srv_name})"
    assert_eq "${lease_srv}" "${expected_srv_ip}" \
        "${label}: dhclient.leases option dhcp-server-identifier must equal ${expected_srv_ip} (${expected_srv_name})"

    server_log_matches="$(docker compose logs --no-color --tail=60 "${expected_srv_name}" \
        | grep -F "${eth0_ip}" | grep -E "DHCP4_LEASE_ALLOC|DHCPACK" | tail -n 5 || true)"
    echo "--- ${expected_srv_name} log evidence ---"
    echo "${server_log_matches}"
    [[ -n "${server_log_matches}" ]] || fail "${label}: ${expected_srv_name} logs missing DHCP4_LEASE_ALLOC/DHCPACK evidence for ${eth0_ip}"
    assert_contains "${server_log_matches}" "${mac}" \
        "${label}: ${expected_srv_name} logs must show MAC ${mac} for lease ${eth0_ip}"

    LAST_LEASE_IP="${eth0_ip}"
    LAST_LEASE_MAC="${mac}"
    pass "${label}: ${client} (${mac}) leased ${eth0_ip} in pool from ${expected_srv_name} (${expected_srv_ip})"
}

assert_lease_present_on_partner() {
    local partner_name="$1"
    local partner_url="$2"
    local expected_ip="$3"
    local expected_mac="$4"
    local label="$5"

    local get_resp all_resp
    get_resp="$(kea_api "${partner_url}" "{\"command\":\"lease4-get\",\"arguments\":{\"ip-address\":\"${expected_ip}\"}}")"
    all_resp="$(kea_api "${partner_url}" '{"command":"lease4-get-all"}')"

    echo "--- ${partner_name} (${partner_url}) lease4-get (${expected_ip}) ---"
    jq_run '.' <<<"${get_resp}"
    echo "--- ${partner_name} (${partner_url}) lease4-get-all ---"
    jq_run '.' <<<"${all_resp}"

    assert_eq "$(jq_run -r '.[0].result' <<<"${get_resp}")" "0" \
        "${label}: ${partner_name} lease4-get for ${expected_ip} must return result 0"
    assert_eq "$(jq_run -r '.[0].arguments."ip-address" // ""' <<<"${get_resp}")" "${expected_ip}" \
        "${label}: ${partner_name} lease4-get ip-address mismatch"
    assert_eq "$(jq_run -r '.[0].arguments."hw-address" // "" | ascii_downcase' <<<"${get_resp}")" "${expected_mac}" \
        "${label}: ${partner_name} lease4-get hw-address mismatch"
    assert_eq "$(jq_run -r '.[0].arguments.state // -1' <<<"${get_resp}")" "0" \
        "${label}: ${partner_name} lease4-get state must be 0 (active)"

    assert_eq "$(jq_run -r '.[0].result' <<<"${all_resp}")" "0" \
        "${label}: ${partner_name} lease4-get-all must return result 0"

    local match_count
    match_count="$(jq_run -r --arg ip "${expected_ip}" --arg mac "${expected_mac}" '
        [.[0].arguments.leases[]?
         | select(."ip-address" == $ip and ((."hw-address" | ascii_downcase) == $mac) and .state == 0)]
        | length
    ' <<<"${all_resp}")"
    assert_eq "${match_count}" "1" \
        "${label}: ${partner_name} lease4-get-all must contain exactly 1 active lease for ${expected_ip} (${expected_mac})"
}

verify_lease_sync_both_partners() {
    local ip="$1"
    local mac="$2"
    local non_answering_partner="$3"
    local label="$4"

    assert_lease_present_on_partner "${PRIMARY_NAME}" "${PRIMARY_URL}" "${ip}" "${mac}" "${label}"
    assert_lease_present_on_partner "${STANDBY_NAME}" "${STANDBY_URL}" "${ip}" "${mac}" "${label}"

    pass "${label}: lease ${ip} (MAC ${mac}) verified identically on BOTH ${PRIMARY_NAME} and ${STANDBY_NAME} (including non-answering partner ${non_answering_partner})"
}

# ==============================================================================
# Pre-flight: Ensure a clean, fresh stack so repeated runs always pass
# ==============================================================================
banner "Kea DHCPv4 HA Lab — Automated Verification Suite"
info "Repo root: ${REPO_ROOT}"
info "Topology: subnet 172.28.10.0/24 | pool ${POOL_PREFIX}${POOL_START}-${POOL_PREFIX}${POOL_END} | primary=${PRIMARY_IP} | standby=${STANDBY_IP}"
info "Configured HA timers: heartbeat-delay=2000ms, max-response-delay=6000ms, max-ack-delay=2000ms, max-unacked-clients=0, sync-timeout=10000ms"
run_clean_and_up "Pre-flight clean start"

# ==============================================================================
# Check 1 — Pair healthy
# ==============================================================================
banner "Check 1 — Pair healthy"
check_pair_healthy "Check 1 — Pair healthy"

# ==============================================================================
# Check 2 — Lease served
# ==============================================================================
banner "Check 2 — Lease served"
acquire_and_verify_lease "client1" "${PRIMARY_IP}" "${PRIMARY_NAME}" "Check 2 — Lease served"
CLIENT1_IP="${LAST_LEASE_IP}"
CLIENT1_MAC="${LAST_LEASE_MAC}"

# ==============================================================================
# Check 3 — Lease sync (part 1)
# ==============================================================================
banner "Check 3 — Lease sync (part 1)"
verify_lease_sync_both_partners "${CLIENT1_IP}" "${CLIENT1_MAC}" "${STANDBY_NAME}" "Check 3 — Lease sync (part 1)"

# ==============================================================================
# Check 4 — Failover (part 2)
# ==============================================================================
banner "Check 4 — Failover (part 2)"
info "Killing ${PRIMARY_NAME} via 'docker compose kill ${PRIMARY_NAME}'..."
docker compose kill "${PRIMARY_NAME}"
assert_container_stopped "${PRIMARY_NAME}"
info "${PRIMARY_NAME} confirmed stopped."

info "Bounded failover wait: ${FAILOVER_WAIT_SECONDS}s (sized to configured HA timers: heartbeat-delay=2000ms, max-response-delay=6000ms, max-ack-delay=2000ms, max-unacked-clients=0)"
failover_elapsed=0
standby_failover_resp=""
standby_state=""
standby_has_primary_scope="false"
while (( failover_elapsed <= FAILOVER_WAIT_SECONDS )); do
    standby_failover_resp="$(kea_api "${STANDBY_URL}" '{"command":"status-get"}' 2>/dev/null || true)"
    if [[ -n "${standby_failover_resp}" ]]; then
        standby_state="$(jq_run -r '.[0].arguments."high-availability"[0]."ha-servers".local.state // ""' <<<"${standby_failover_resp}" 2>/dev/null || true)"
        standby_has_primary_scope="$(jq_run -r '(.[0].arguments."high-availability"[0]."ha-servers".local.scopes // []) | index("kea-primary") != null' <<<"${standby_failover_resp}" 2>/dev/null || echo "false")"
        if [[ "${standby_state}" == "partner-down" && "${standby_has_primary_scope}" == "true" ]]; then
            info "${STANDBY_NAME} transitioned to partner-down (serving scope 'kea-primary') in ${failover_elapsed}s"
            break
        fi
    fi

    if (( failover_elapsed == FAILOVER_WAIT_SECONDS )); then
        echo "--- Last standby status-get ---" >&2
        echo "${standby_failover_resp:-<no response>}" >&2
        fail "Check 4 — Failover: timed out after ${FAILOVER_WAIT_SECONDS}s waiting for ${STANDBY_NAME} partner-down (state=${standby_state}, has_primary_scope=${standby_has_primary_scope})"
    fi

    sleep 1
    failover_elapsed=$((failover_elapsed + 1))
done

echo "--- ${STANDBY_NAME} (${STANDBY_URL}) status-get high-availability (failover) ---"
jq_run '.[0].arguments."high-availability"' <<<"${standby_failover_resp}"
assert_eq "${standby_state}" "partner-down" "Check 4 — Failover: standby state must be partner-down"
assert_eq "${standby_has_primary_scope}" "true" "Check 4 — Failover: standby local.scopes must include kea-primary"
pass "Check 4a — Failover state: ${STANDBY_NAME} reached partner-down with scope 'kea-primary' in ${failover_elapsed}s"

# 4b: New lease for client2 from surviving kea-standby (must not collide with client1)
acquire_and_verify_lease "client2" "${STANDBY_IP}" "${STANDBY_NAME}" "Check 4b — Failover new lease (client2)"
CLIENT2_IP="${LAST_LEASE_IP}"
CLIENT2_MAC="${LAST_LEASE_MAC}"
assert_ne "${CLIENT2_IP}" "${CLIENT1_IP}" "Check 4b — Failover: client2 IP must differ from client1 IP (no double-issue)"
pass "Check 4b — No double-issue: client2 (${CLIENT2_IP}) != client1 (${CLIENT1_IP})"

# 4c: Verify client1's existing lease is still held AND renewed by surviving kea-standby
info "Check 4c: verifying ${STANDBY_NAME} still holds client1 lease (${CLIENT1_IP} / ${CLIENT1_MAC}) via lease4-get..."
c1_standby_lease="$(kea_api "${STANDBY_URL}" "{\"command\":\"lease4-get\",\"arguments\":{\"ip-address\":\"${CLIENT1_IP}\"}}")"
echo "--- ${STANDBY_NAME} lease4-get (${CLIENT1_IP}) during failover ---"
jq_run '.' <<<"${c1_standby_lease}"
assert_eq "$(jq_run -r '.[0].result' <<<"${c1_standby_lease}")" "0" "Check 4c: standby must still hold client1 lease"
assert_eq "$(jq_run -r '.[0].arguments."ip-address" // ""' <<<"${c1_standby_lease}")" "${CLIENT1_IP}" "Check 4c: standby client1 IP mismatch"
assert_eq "$(jq_run -r '.[0].arguments."hw-address" // "" | ascii_downcase' <<<"${c1_standby_lease}")" "${CLIENT1_MAC}" "Check 4c: standby client1 MAC mismatch"
assert_eq "$(jq_run -r '.[0].arguments.state // -1' <<<"${c1_standby_lease}")" "0" "Check 4c: standby client1 lease must be active"

info "Check 4c: renewing client1 existing lease (${CLIENT1_IP}) via dhclient WITHOUT flushing eth0 or deleting dhclient.leases..."
c1_renew_out="$(docker compose exec -T client1 bash -c '
    pkill dhclient 2>/dev/null || true
    rm -f /run/dhclient.pid
    dhclient -v -1 -pf /run/dhclient.pid -lf /var/lib/dhcp/dhclient.leases eth0
' 2>&1)"
echo "--- client1 renewal dhclient output ---"
echo "${c1_renew_out}"

c1_renew_leases="$(docker compose exec -T client1 cat /var/lib/dhcp/dhclient.leases)"
echo "--- client1 /var/lib/dhcp/dhclient.leases after renewal ---"
echo "${c1_renew_leases}"

c1_eth0_after_renew="$(get_client_eth0_ipv4 "client1")"
c1_lease_ip_after_renew="$(get_last_lease_field "${c1_renew_leases}" ip)"
c1_lease_srv_after_renew="$(get_last_lease_field "${c1_renew_leases}" server)"

assert_contains "${c1_renew_out}" "DHCPACK of ${CLIENT1_IP} from ${STANDBY_IP}" \
    "Check 4c: client1 renewal dhclient output must show DHCPACK of ${CLIENT1_IP} from ${STANDBY_IP} (${STANDBY_NAME})"
assert_eq "${c1_eth0_after_renew}" "${CLIENT1_IP}" \
    "Check 4c: client1 eth0 must retain existing IP ${CLIENT1_IP} after renewal"
assert_eq "${c1_lease_ip_after_renew}" "${CLIENT1_IP}" \
    "Check 4c: client1 latest lease fixed-address must remain ${CLIENT1_IP}"
assert_eq "${c1_lease_srv_after_renew}" "${STANDBY_IP}" \
    "Check 4c: client1 latest lease option dhcp-server-identifier must be updated to ${STANDBY_IP} (${STANDBY_NAME})"

c1_standby_renew_logs="$(docker compose logs --no-color --tail=40 "${STANDBY_NAME}" \
    | grep -F "${CLIENT1_IP}" | grep -E "DHCPACK|DHCP4_LEASE_ALLOC" | tail -n 5 || true)"
echo "--- ${STANDBY_NAME} log evidence for client1 renewal ---"
echo "${c1_standby_renew_logs}"
[[ -n "${c1_standby_renew_logs}" ]] || fail "Check 4c: ${STANDBY_NAME} logs missing DHCPACK evidence for client1 renewal (${CLIENT1_IP})"

pass "Check 4 — Failover (part 2): ${STANDBY_NAME} took over in ${failover_elapsed}s, served client2 (${CLIENT2_IP} != ${CLIENT1_IP}), and honored/renewed client1 (${CLIENT1_IP})"

# ==============================================================================
# Check 5 — Recovery
# ==============================================================================
banner "Check 5 — Recovery"
info "Restarting ${PRIMARY_NAME} via 'docker compose start ${PRIMARY_NAME}'..."
docker compose start "${PRIMARY_NAME}"
assert_container_running "${PRIMARY_NAME}"

wait_for_pair_healthy "${RECOVERY_WAIT_SECONDS}" "Check 5 — Recovery"

info "Check 5: verifying BOTH client1 (${CLIENT1_IP}) and outage-issued client2 (${CLIENT2_IP}) leases re-synced identically on BOTH partners..."
assert_lease_present_on_partner "${PRIMARY_NAME}" "${PRIMARY_URL}" "${CLIENT1_IP}" "${CLIENT1_MAC}" "Check 5 — Recovery (client1 on primary)"
assert_lease_present_on_partner "${STANDBY_NAME}" "${STANDBY_URL}" "${CLIENT1_IP}" "${CLIENT1_MAC}" "Check 5 — Recovery (client1 on standby)"
assert_lease_present_on_partner "${PRIMARY_NAME}" "${PRIMARY_URL}" "${CLIENT2_IP}" "${CLIENT2_MAC}" "Check 5 — Recovery (client2 on primary)"
assert_lease_present_on_partner "${STANDBY_NAME}" "${STANDBY_URL}" "${CLIENT2_IP}" "${CLIENT2_MAC}" "Check 5 — Recovery (client2 on standby)"

primary_leases_norm="$(kea_api "${PRIMARY_URL}" '{"command":"lease4-get-all"}' \
    | jq_run -c '[.[0].arguments.leases[]? | {ip: ."ip-address", mac: (."hw-address" | ascii_downcase), state: .state}] | sort_by(.ip)')"
standby_leases_norm="$(kea_api "${STANDBY_URL}" '{"command":"lease4-get-all"}' \
    | jq_run -c '[.[0].arguments.leases[]? | {ip: ."ip-address", mac: (."hw-address" | ascii_downcase), state: .state}] | sort_by(.ip)')"

echo "--- Normalized active lease table comparison ---"
echo "${PRIMARY_NAME}: ${primary_leases_norm}"
echo "${STANDBY_NAME}: ${standby_leases_norm}"
assert_eq "${primary_leases_norm}" "${standby_leases_norm}" \
    "Check 5 — Recovery: normalized lease tables on ${PRIMARY_NAME} and ${STANDBY_NAME} must be identical"

pass "Check 5 — Recovery: ${PRIMARY_NAME} recovered to hot-standby and re-synced both client1 (${CLIENT1_IP}) and outage-issued client2 (${CLIENT2_IP}) leases identically on both partners"

# ==============================================================================
# Check 6 — Clean teardown and reproducibility
# ==============================================================================
banner "Check 6 — Clean teardown and reproducibility"
run_clean_and_up "Check 6 — Clean teardown and rebuild"

# Reproduce Check 1 from scratch
check_pair_healthy "Check 6a — Reproducibility: pair healthy"

# Confirm lease DB started empty after clean teardown
p_empty_count="$(kea_api "${PRIMARY_URL}" '{"command":"lease4-get-all"}' | jq_run -r '.[0].arguments.leases | length')"
s_empty_count="$(kea_api "${STANDBY_URL}" '{"command":"lease4-get-all"}' | jq_run -r '.[0].arguments.leases | length')"
info "Check 6: post-clean lease counts -> ${PRIMARY_NAME}=${p_empty_count}, ${STANDBY_NAME}=${s_empty_count}"
assert_eq "${p_empty_count}" "0" "Check 6: ${PRIMARY_NAME} lease DB must be empty after clean teardown"
assert_eq "${s_empty_count}" "0" "Check 6: ${STANDBY_NAME} lease DB must be empty after clean teardown"
pass "Check 6 — Clean state verified: both partners started with 0 leases after clean teardown"

# Reproduce Check 2 from scratch
acquire_and_verify_lease "client1" "${PRIMARY_IP}" "${PRIMARY_NAME}" "Check 6b — Reproducibility: fresh lease served"
FRESH_CLIENT1_IP="${LAST_LEASE_IP}"
FRESH_CLIENT1_MAC="${LAST_LEASE_MAC}"

# Reproduce Check 3 from scratch
verify_lease_sync_both_partners "${FRESH_CLIENT1_IP}" "${FRESH_CLIENT1_MAC}" "${STANDBY_NAME}" "Check 6c — Reproducibility: lease sync"

pass "Check 6 — Clean teardown and reproducibility: clean reset succeeded and Checks 1-3 reproduced cleanly from scratch"

banner "ALL 6 CHECKS PASSED (${PASS_COUNT} assertions/checkpoints passed)"
exit 0
