#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${REPO_ROOT}"

PASS_COUNT=0
FAIL_COUNT=0

RESERVED_DUID="00:03:00:01:02:00:00:00:00:02"
RESERVED_IA_NA="2001:db8:1:1::50"
RESERVED_IA_PD="2001:db8:10:8000::/56"
RESERVED_LAN_ADDR="2001:db8:10:8000::1"

DYNAMIC_NA_START="2001:db8:1:1::100"
DYNAMIC_NA_END="2001:db8:1:1::1ff"
DYNAMIC_PD_POOL="2001:db8:10::/49"

pass() {
    PASS_COUNT=$((PASS_COUNT + 1))
    printf '[PASS] %s\n' "$*"
}

fail() {
    FAIL_COUNT=$((FAIL_COUNT + 1))
    printf '[FAIL] %s\n' "$*" >&2
    return 1
}

info() {
    printf '       %s\n' "$*"
}

container_running() {
    local name="$1"
    [ "$(docker inspect -f '{{.State.Running}}' "${name}" 2>/dev/null || echo false)" = "true" ]
}

wait_for_kea_healthy() {
    local i=0
    while [ "$i" -lt 40 ]; do
        local status
        status="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' kea-pd-server 2>/dev/null || echo missing)"
        if [ "${status}" = "healthy" ]; then
            return 0
        fi
        i=$((i + 1))
        sleep 0.5
    done
    return 1
}

get_global_ipv6_addrs() {
    local container="$1"
    local iface="$2"
    docker exec "${container}" ip -6 -o addr show dev "${iface}" scope global 2>/dev/null \
        | awk '{print $4}'
}

wait_for_client_bound() {
    local container="$1"
    local i=0
    while [ "$i" -lt 40 ]; do
        local eth0_addr lan0_addr
        eth0_addr="$(get_global_ipv6_addrs "${container}" eth0 | head -n 1 || true)"
        lan0_addr="$(get_global_ipv6_addrs "${container}" lan0 | head -n 1 || true)"
        if [ -n "${eth0_addr}" ] && [ -n "${lan0_addr}" ]; then
            return 0
        fi
        i=$((i + 1))
        sleep 0.5
    done
    return 1
}

get_leases_csv() {
    docker exec kea-pd-server cat /var/lib/kea/kea-leases6.csv
}

ensure_stack_up() {
    if ! container_running kea-pd-server || ! container_running kea-pd-client1 || ! container_running kea-pd-client2; then
        info "Stack not fully running; bringing up lab with 'make up'..."
        make up >/dev/null
    fi
    wait_for_kea_healthy
    wait_for_client_bound kea-pd-client1
    wait_for_client_bound kea-pd-client2
}

# ---------------------------------------------------------------------------
# Check 1: Server health, configuration validation, and container security
# ---------------------------------------------------------------------------
check_1_server_health_and_config() {
    printf '\n=== Check 1: Server health and configuration ===\n'

    for c in kea-pd-server kea-pd-client1 kea-pd-client2; do
        container_running "${c}" || fail "Container ${c} is not running"
    done
    wait_for_kea_healthy || fail "kea-pd-server did not reach healthy state"

    docker exec kea-pd-server /usr/sbin/kea-dhcp6 -t /etc/kea/kea-dhcp6.conf >/dev/null 2>&1 \
        || fail "kea-dhcp6 -t /etc/kea/kea-dhcp6.conf failed"

    docker exec kea-pd-server supervisorctl status kea-dhcp6 | grep -q 'RUNNING' \
        || fail "kea-dhcp6 process is not RUNNING under supervisord"

    local kea_logs
    kea_logs="$(docker logs kea-pd-server 2>&1)"
    echo "${kea_logs}" | grep -q 'DHCPSRV_CFGMGR_ADD_IFACE listening on interface eth0' \
        || fail "Kea logs do not show listening on eth0"
    echo "${kea_logs}" | grep -q 'DHCP6_STARTED' \
        || fail "Kea logs do not show DHCP6_STARTED"

    # Assert zero published host ports, privileged=false across all containers,
    # and zero extra capabilities on kea-pd-server.
    python3 - <<'PY' || fail "Security posture check failed"
import json, subprocess, sys

containers = ["kea-pd-server", "kea-pd-client1", "kea-pd-client2"]
raw = subprocess.check_output(["docker", "inspect", *containers], text=True)
data = json.loads(raw)

for c in data:
    name = c["Name"].lstrip("/")
    hc = c["HostConfig"]
    if hc.get("Privileged") is not False:
        sys.exit(f"{name} has Privileged={hc.get('Privileged')}")
    pb = hc.get("PortBindings") or {}
    if pb:
        sys.exit(f"{name} publishes host ports: {pb}")
    ports = (c.get("NetworkSettings") or {}).get("Ports") or {}
    for proto_port, bindings in ports.items():
        if bindings:
            sys.exit(f"{name} has active host port binding for {proto_port}: {bindings}")
    caps = hc.get("CapAdd") or []
    if name == "kea-pd-server" and caps:
        sys.exit(f"kea-pd-server has unexpected CapAdd={caps}")
    print(f"       verified {name}: privileged=false, published_ports=0, cap_add={caps}")
PY

    pass "Check 1: Kea server healthy, config valid, listening on eth0, zero host ports, no privileged containers"
}

# ---------------------------------------------------------------------------
# Check 2: Dynamic client IA_NA (client1)
# ---------------------------------------------------------------------------
check_2_dynamic_ia_na() {
    local label="${1:-Check 2}"
    printf '\n=== %s: Dynamic client IA_NA (client1) ===\n' "${label}"

    wait_for_client_bound kea-pd-client1 || fail "client1 did not obtain DHCPv6 leases in time"

    local client1_log
    client1_log="$(docker exec kea-pd-client1 cat /var/log/dhclient6.log)"
    for token in "XMT: Forming Solicit" "RCV: Advertise message" "XMT: Forming Request" "RCV: Reply message" "BOUND6"; do
        echo "${client1_log}" | grep -q "${token}" \
            || fail "client1 dhclient6 log missing expected DHCPv6 exchange step: ${token}"
    done

    local eth0_addrs count client1_ia_na
    eth0_addrs="$(get_global_ipv6_addrs kea-pd-client1 eth0)"
    count="$(printf '%s\n' "${eth0_addrs}" | sed '/^$/d' | wc -l)"
    [ "${count}" -eq 1 ] || fail "Expected exactly 1 global IPv6 address on client1 eth0, found ${count}: ${eth0_addrs}"
    client1_ia_na="${eth0_addrs%%/*}"

    docker exec kea-pd-client1 ip -6 route show dev eth0 | grep -q '^2001:db8:1:1::/64 ' \
        || fail "client1 eth0 missing on-link route 2001:db8:1:1::/64"

    python3 - "${client1_ia_na}" "${DYNAMIC_NA_START}" "${DYNAMIC_NA_END}" <<'PY' || fail "client1 IA_NA ${client1_ia_na} outside dynamic pool"
import ipaddress, sys
addr = ipaddress.IPv6Address(sys.argv[1])
start = ipaddress.IPv6Address(sys.argv[2])
end = ipaddress.IPv6Address(sys.argv[3])
if not (start <= addr <= end):
    sys.exit(f"{addr} not in [{start}, {end}]")
print(f"       client1 eth0 IA_NA={addr} verified within dynamic pool {start} - {end}")
PY

    CLIENT1_IA_NA="${client1_ia_na}"
    pass "${label}: client1 completed Solicit/Advertise/Request/Reply and configured IA_NA ${CLIENT1_IA_NA}"
}

# ---------------------------------------------------------------------------
# Check 3: Dynamic client IA_PD (centerpiece)
# ---------------------------------------------------------------------------
check_3_dynamic_ia_pd() {
    local label="${1:-Check 3}"
    printf '\n=== %s: Dynamic client IA_PD and downstream reachability (client1) ===\n' "${label}"

    wait_for_client_bound kea-pd-client1 || fail "client1 not bound"
    wait_for_client_bound kea-pd-client2 || fail "client2 not bound"

    local client1_ia_na lan0_cidr lan0_ip leases_csv
    client1_ia_na="$(get_global_ipv6_addrs kea-pd-client1 eth0 | head -n 1)"
    client1_ia_na="${client1_ia_na%%/*}"
    lan0_cidr="$(get_global_ipv6_addrs kea-pd-client1 lan0 | head -n 1)"
    [ -n "${lan0_cidr}" ] || fail "client1 lan0 has no global IPv6 address"
    lan0_ip="${lan0_cidr%%/*}"

    leases_csv="$(get_leases_csv)"

    local pd_info
    pd_info="$(LEASES_CSV="${leases_csv}" python3 - "${client1_ia_na}" "${lan0_cidr}" "${DYNAMIC_PD_POOL}" <<'PY'
import csv, io, ipaddress, os, sys

ia_na_addr = ipaddress.IPv6Address(sys.argv[1])
lan0_iface = ipaddress.IPv6Interface(sys.argv[2])
pd_pool = ipaddress.IPv6Network(sys.argv[3])

rows = list(csv.DictReader(io.StringIO(os.environ["LEASES_CSV"])))
# Find latest IA_NA row matching client1_ia_na (lease_type=0)
na_rows = [r for r in rows if r["lease_type"] == "0" and ipaddress.IPv6Address(r["address"]) == ia_na_addr]
if not na_rows:
    sys.exit(f"No IA_NA lease row found in kea-leases6.csv for {ia_na_addr}")
client1_duid = na_rows[-1]["duid"]

# Find latest IA_PD row for that DUID (lease_type=2)
pd_rows = [r for r in rows if r["lease_type"] == "2" and r["duid"] == client1_duid]
if not pd_rows:
    sys.exit(f"No IA_PD lease row found in kea-leases6.csv for client1 DUID {client1_duid}")
latest_pd = pd_rows[-1]
plen = int(latest_pd["prefix_len"])
if plen != 56:
    sys.exit(f"Expected delegated prefix_len=56, got {plen}")

delegated = ipaddress.IPv6Network(f"{latest_pd['address']}/{plen}", strict=True)
if not delegated.subnet_of(pd_pool):
    sys.exit(f"Delegated prefix {delegated} is NOT inside dynamic PD pool {pd_pool}")

expected_lan = ipaddress.IPv6Interface(f"{delegated.network_address + 1}/64")
if lan0_iface != expected_lan:
    sys.exit(f"client1 lan0 has {lan0_iface}, expected {expected_lan} from delegated {delegated}")

print(f"{delegated} {client1_duid} {expected_lan.ip}")
PY
)" || fail "client1 IA_PD verification against Kea leases and lan0 failed"

    CLIENT1_IA_PD="$(printf '%s' "${pd_info}" | awk '{print $1}')"
    CLIENT1_DUID="$(printf '%s' "${pd_info}" | awk '{print $2}')"
    CLIENT1_LAN_IP="$(printf '%s' "${pd_info}" | awk '{print $3}')"

    info "client1 DUID=${CLIENT1_DUID}"
    info "client1 delegated IA_PD=${CLIENT1_IA_PD} (verified in kea-leases6.csv and inside ${DYNAMIC_PD_POOL})"
    info "client1 lan0=${CLIENT1_LAN_IP}/64"

    # Configure route on client2 to client1's delegated /56 via client1's IA_NA and verify ping6!
    docker exec kea-pd-client2 ip -6 route replace "${CLIENT1_IA_PD}" via "${client1_ia_na}" dev eth0 \
        || fail "Failed to install route to ${CLIENT1_IA_PD} via ${client1_ia_na} on client2"

    local ping_out
    ping_out="$(docker exec kea-pd-client2 ping6 -c 3 -W 2 "${CLIENT1_LAN_IP}")" \
        || fail "ping6 from client2 to client1 lan0 (${CLIENT1_LAN_IP}) failed"
    echo "${ping_out}" | grep -q ' 0% packet loss' \
        || fail "ping6 to ${CLIENT1_LAN_IP} had packet loss: ${ping_out}"
    info "ping6 client2 -> ${CLIENT1_LAN_IP} via ${client1_ia_na}: 3/3 replies (0% packet loss)"

    pass "${label}: client1 received IA_PD ${CLIENT1_IA_PD}, configured ${CLIENT1_LAN_IP}/64 on lan0, and answered ping6 from client2"
}

# ---------------------------------------------------------------------------
# Check 4: Reserved client (client2)
# ---------------------------------------------------------------------------
check_4_reserved_client() {
    local label="${1:-Check 4}"
    printf '\n=== %s: Reserved client IA_NA + IA_PD (client2) ===\n' "${label}"

    wait_for_client_bound kea-pd-client2 || fail "client2 did not obtain DHCPv6 leases in time"

    local eth0_addrs count client2_ia_na lan0_cidr leases_csv
    eth0_addrs="$(get_global_ipv6_addrs kea-pd-client2 eth0)"
    count="$(printf '%s\n' "${eth0_addrs}" | sed '/^$/d' | wc -l)"
    [ "${count}" -eq 1 ] || fail "Expected exactly 1 global IPv6 address on client2 eth0, found ${count}: ${eth0_addrs}"
    client2_ia_na="${eth0_addrs%%/*}"

    [ "${client2_ia_na}" = "${RESERVED_IA_NA}" ] \
        || fail "client2 eth0 has ${client2_ia_na}, expected verbatim ${RESERVED_IA_NA}"

    lan0_cidr="$(get_global_ipv6_addrs kea-pd-client2 lan0 | head -n 1)"
    [ "${lan0_cidr}" = "${RESERVED_LAN_ADDR}/64" ] \
        || fail "client2 lan0 has ${lan0_cidr}, expected verbatim ${RESERVED_LAN_ADDR}/64"

    leases_csv="$(get_leases_csv)"

    LEASES_CSV="${leases_csv}" python3 - "${RESERVED_DUID}" "${RESERVED_IA_NA}" "${RESERVED_IA_PD}" \
              "${DYNAMIC_NA_START}" "${DYNAMIC_NA_END}" "${DYNAMIC_PD_POOL}" <<'PY' || fail "Reserved client lease/range assertions failed"
import csv, io, ipaddress, os, sys

duid = sys.argv[1]
res_na = ipaddress.IPv6Address(sys.argv[2])
res_pd = ipaddress.IPv6Network(sys.argv[3], strict=True)
dyn_na_start = ipaddress.IPv6Address(sys.argv[4])
dyn_na_end = ipaddress.IPv6Address(sys.argv[5])
dyn_pd_pool = ipaddress.IPv6Network(sys.argv[6], strict=True)

# Assert reserved IA_NA is inside subnet 2001:db8:1:1::/64 and strictly outside dynamic IA_NA pool
if res_na not in ipaddress.IPv6Network("2001:db8:1:1::/64"):
    sys.exit(f"{res_na} not in 2001:db8:1:1::/64")
if dyn_na_start <= res_na <= dyn_na_end:
    sys.exit(f"{res_na} overlaps dynamic IA_NA pool {dyn_na_start}-{dyn_na_end}")

# Assert reserved IA_PD is inside 2001:db8:10::/48 and strictly outside dynamic IA_PD pool /49
if not res_pd.subnet_of(ipaddress.IPv6Network("2001:db8:10::/48")):
    sys.exit(f"{res_pd} not inside 2001:db8:10::/48")
if res_pd.overlaps(dyn_pd_pool):
    sys.exit(f"{res_pd} overlaps dynamic IA_PD pool {dyn_pd_pool}")

rows = list(csv.DictReader(io.StringIO(os.environ["LEASES_CSV"])))
na_match = [r for r in rows if r["duid"] == duid and r["lease_type"] == "0"
            and ipaddress.IPv6Address(r["address"]) == res_na and int(r["prefix_len"]) == 128]
pd_match = [r for r in rows if r["duid"] == duid and r["lease_type"] == "2"
            and ipaddress.IPv6Network(f"{r['address']}/{r['prefix_len']}", strict=True) == res_pd]

if not na_match:
    sys.exit(f"Missing reserved IA_NA lease in kea-leases6.csv for DUID {duid} / {res_na}")
if not pd_match:
    sys.exit(f"Missing reserved IA_PD lease in kea-leases6.csv for DUID {duid} / {res_pd}")

print(f"       client2 DUID={duid}: IA_NA={res_na} (outside {dyn_na_start}-{dyn_na_end})")
print(f"       client2 DUID={duid}: IA_PD={res_pd} (outside {dyn_pd_pool}) -> lan0={res_pd.network_address + 1}/64")
PY

    pass "${label}: client2 (DUID ${RESERVED_DUID}) received reserved ${RESERVED_IA_NA} and ${RESERVED_IA_PD} outside dynamic pools"
}

# ---------------------------------------------------------------------------
# Check 5: Lease persistence across Kea restart and client1 renewal
# ---------------------------------------------------------------------------
check_5_persistence_and_renewal() {
    printf '\n=== Check 5: Lease persistence and renewal ===\n'

    local leases_before server_id_before
    leases_before="$(get_leases_csv)"
    server_id_before="$(docker exec kea-pd-server cat /var/lib/kea/kea-dhcp6-serverid)"

    # Snapshot client1 pre-restart IA_NA, IA_PD, and max expire timestamp
    local before_snapshot
    before_snapshot="$(LEASES_CSV="${leases_before}" python3 - "${CLIENT1_DUID}" "${RESERVED_DUID}" <<'PY'
import csv, io, os, sys

c1_duid, c2_duid = sys.argv[1], sys.argv[2]
rows = list(csv.DictReader(io.StringIO(os.environ["LEASES_CSV"])))

def latest(duid, ltype):
    m = [r for r in rows if r["duid"] == duid and r["lease_type"] == ltype]
    if not m:
        sys.exit(f"Missing lease_type={ltype} for DUID {duid} in kea-leases6.csv")
    return m[-1]

c1_na = latest(c1_duid, "0")
c1_pd = latest(c1_duid, "2")
c2_na = latest(c2_duid, "0")
c2_pd = latest(c2_duid, "2")

print(f"{c1_na['address']} {c1_pd['address']}/{c1_pd['prefix_len']} {c1_na['expire']} {c1_pd['expire']} {c2_na['address']} {c2_pd['address']}/{c2_pd['prefix_len']}")
PY
)" || fail "kea-leases6.csv missing IA_NA or IA_PD entries for client1 or client2"

    local c1_na_before c1_pd_before c1_na_exp_before c1_pd_exp_before
    read -r c1_na_before c1_pd_before c1_na_exp_before c1_pd_exp_before _ _ <<< "${before_snapshot}"
    info "Pre-restart leases verified for both clients (server-id=${server_id_before})"
    info "client1 before restart: IA_NA=${c1_na_before} (expire=${c1_na_exp_before}), IA_PD=${c1_pd_before} (expire=${c1_pd_exp_before})"

    # Restart Kea server preserving kea_leases volume
    docker compose restart kea >/dev/null 2>&1
    wait_for_kea_healthy || fail "kea-pd-server failed to recover after restart"

    local server_id_after
    server_id_after="$(docker exec kea-pd-server cat /var/lib/kea/kea-dhcp6-serverid)"
    [ "${server_id_after}" = "${server_id_before}" ] \
        || fail "Kea server-id changed across restart (${server_id_before} -> ${server_id_after})"

    # Wait 2s so renewed expire timestamp strictly advances, then trigger client1 renew/rebind
    sleep 2
    docker exec kea-pd-client1 /usr/local/sbin/renew-dhcp6.sh \
        || fail "client1 renew/rebind failed after Kea restart"

    local c1_eth0_after c1_lan0_after c2_eth0_after c2_lan0_after leases_after
    c1_eth0_after="$(get_global_ipv6_addrs kea-pd-client1 eth0 | head -n 1)"
    c1_eth0_after="${c1_eth0_after%%/*}"
    c1_lan0_after="$(get_global_ipv6_addrs kea-pd-client1 lan0 | head -n 1)"
    c2_eth0_after="$(get_global_ipv6_addrs kea-pd-client2 eth0 | head -n 1)"
    c2_eth0_after="${c2_eth0_after%%/*}"
    c2_lan0_after="$(get_global_ipv6_addrs kea-pd-client2 lan0 | head -n 1)"
    leases_after="$(get_leases_csv)"

    [ "${c1_eth0_after}" = "${c1_na_before}" ] \
        || fail "client1 IA_NA changed after restart+renew (${c1_na_before} -> ${c1_eth0_after})"
    [ "${c1_lan0_after}" = "${CLIENT1_LAN_IP}/64" ] \
        || fail "client1 lan0 changed after restart+renew (${CLIENT1_LAN_IP}/64 -> ${c1_lan0_after})"
    [ "${c2_eth0_after}" = "${RESERVED_IA_NA}" ] \
        || fail "client2 IA_NA changed after restart (${RESERVED_IA_NA} -> ${c2_eth0_after})"
    [ "${c2_lan0_after}" = "${RESERVED_LAN_ADDR}/64" ] \
        || fail "client2 lan0 changed after restart (${RESERVED_LAN_ADDR}/64 -> ${c2_lan0_after})"

    LEASES_CSV="${leases_after}" python3 - "${CLIENT1_DUID}" "${c1_na_before}" "${c1_pd_before}" "${c1_na_exp_before}" "${c1_pd_exp_before}" "${RESERVED_DUID}" <<'PY' || fail "Lease persistence/renewal check against kea-leases6.csv failed"
import csv, io, ipaddress, os, sys

c1_duid, c1_na_exp_addr, c1_pd_exp_net, exp_na_before, exp_pd_before, c2_duid = sys.argv[1:7]
exp_na_before = int(exp_na_before)
exp_pd_before = int(exp_pd_before)

rows = list(csv.DictReader(io.StringIO(os.environ["LEASES_CSV"])))
c1_na_rows = [r for r in rows if r["duid"] == c1_duid and r["lease_type"] == "0"]
c1_pd_rows = [r for r in rows if r["duid"] == c1_duid and r["lease_type"] == "2"]
c2_na_rows = [r for r in rows if r["duid"] == c2_duid and r["lease_type"] == "0"]
c2_pd_rows = [r for r in rows if r["duid"] == c2_duid and r["lease_type"] == "2"]

if not (c1_na_rows and c1_pd_rows and c2_na_rows and c2_pd_rows):
    sys.exit("Missing persisted leases after Kea restart")

c1_na_last = c1_na_rows[-1]
c1_pd_last = c1_pd_rows[-1]

if ipaddress.IPv6Address(c1_na_last["address"]) != ipaddress.IPv6Address(c1_na_exp_addr):
    sys.exit(f"Renewed client1 IA_NA mismatch: {c1_na_last['address']} != {c1_na_exp_addr}")
if ipaddress.IPv6Network(f"{c1_pd_last['address']}/{c1_pd_last['prefix_len']}", strict=True) != ipaddress.IPv6Network(c1_pd_exp_net, strict=True):
    sys.exit(f"Renewed client1 IA_PD mismatch: {c1_pd_last['address']}/{c1_pd_last['prefix_len']} != {c1_pd_exp_net}")
if int(c1_na_last["expire"]) <= exp_na_before:
    sys.exit(f"client1 IA_NA expire did not advance: {c1_na_last['expire']} <= {exp_na_before}")
if int(c1_pd_last["expire"]) <= exp_pd_before:
    sys.exit(f"client1 IA_PD expire did not advance: {c1_pd_last['expire']} <= {exp_pd_before}")

print(f"       client1 after restart+renew: IA_NA={c1_na_last['address']} (expire={c1_na_last['expire']}), IA_PD={c1_pd_last['address']}/{c1_pd_last['prefix_len']} (expire={c1_pd_last['expire']})")
print(f"       client2 persisted: IA_NA={c2_na_rows[-1]['address']}, IA_PD={c2_pd_rows[-1]['address']}/{c2_pd_rows[-1]['prefix_len']}")
PY

    pass "Check 5: Leases persisted across Kea restart and client1 renewed exact same IA_NA (${c1_na_before}) and IA_PD (${c1_pd_before})"
}

# ---------------------------------------------------------------------------
# Check 6: Clean teardown and full reproducibility from scratch
# ---------------------------------------------------------------------------
check_6_clean_teardown_and_repro() {
    printf '\n=== Check 6: Clean teardown and reproducibility ===\n'

    info "Running 'make clean' to wipe containers, network, and kea_leases volume..."
    make clean >/dev/null 2>&1

    for c in kea-pd-server kea-pd-client1 kea-pd-client2; do
        if docker inspect "${c}" >/dev/null 2>&1; then
            fail "Container ${c} still exists after 'make clean'"
        fi
    done

    if docker volume ls -q | grep -q 'kea_leases$'; then
        fail "Volume kea_leases still exists after 'make clean'"
    fi
    info "Verified all containers and kea_leases volume removed cleanly"

    info "Running 'make up' from scratch..."
    make up >/dev/null 2>&1
    wait_for_kea_healthy || fail "kea-pd-server failed to come up healthy after clean rebuild"
    wait_for_client_bound kea-pd-client1 || fail "client1 failed to bind after clean rebuild"
    wait_for_client_bound kea-pd-client2 || fail "client2 failed to bind after clean rebuild"

    check_2_dynamic_ia_na "Check 6a (Repro Check 2)"
    check_3_dynamic_ia_pd "Check 6b (Repro Check 3)"
    check_4_reserved_client "Check 6c (Repro Check 4)"

    pass "Check 6: 'make clean && make up' cleanly reproduced Checks 2, 3, and 4 from scratch"
}

main() {
    local skip_repro=0
    for arg in "$@"; do
        case "${arg}" in
            --no-repro) skip_repro=1 ;;
            *) echo "Unknown option: ${arg}" >&2; exit 2 ;;
        esac
    done
    if [ "${SKIP_CLEAN_REPRO:-0}" = "1" ]; then
        skip_repro=1
    fi

    printf '============================================================\n'
    printf ' Kea DHCPv6 Prefix Delegation Lab — Automated Test Suite\n'
    printf '============================================================\n'

    ensure_stack_up
    check_1_server_health_and_config
    check_2_dynamic_ia_na
    check_3_dynamic_ia_pd
    check_4_reserved_client
    check_5_persistence_and_renewal

    if [ "${skip_repro}" -eq 0 ]; then
        check_6_clean_teardown_and_repro
    fi

    printf '\n============================================================\n'
    printf ' Summary: %d passed, %d failed\n' "${PASS_COUNT}" "${FAIL_COUNT}"
    printf '============================================================\n'

    [ "${FAIL_COUNT}" -eq 0 ]
}

main "$@"
