#!/usr/bin/env bash
# End-to-end verification suite for the FreeRADIUS + hostapd 802.1X & MAB NAC Lab.
# Exits 0 if and only if ALL verification checks pass.

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${REPO_ROOT}"

PASS_COUNT=0
FAIL_COUNT=0
FAILED_CHECKS=()

CONTAINERS=(
    "nac-freeradius"
    "nac-authenticator"
    "nac-employee"
    "nac-unknown"
    "nac-printer"
    "nac-bad-employee"
)

section() {
    printf '\n========================================================================\n'
    printf 'SECTION: %s\n' "$1"
    printf '========================================================================\n'
}

pass() {
    PASS_COUNT=$((PASS_COUNT + 1))
    printf '[PASS] %s\n' "$1"
}

fail() {
    FAIL_COUNT=$((FAIL_COUNT + 1))
    FAILED_CHECKS+=("$1")
    printf '[FAIL] %s\n' "$1"
}

run_and_show() {
    printf '\n$ %s\n' "$*"
    "$@"
}

wait_for_lab_settle() {
    local max_wait="${LAB_SETTLE_TIMEOUT:-45}"
    local elapsed=0
    printf 'Waiting up to %ss for lab services and endpoints to settle...\n' "${max_wait}"
    while [ "${elapsed}" -lt "${max_wait}" ]; do
        local fr_health auth_health emp_ip unk_ip prt_ip bad_fail
        fr_health="$(docker inspect -f '{{.State.Health.Status}}' nac-freeradius 2>/dev/null || echo 'missing')"
        auth_health="$(docker inspect -f '{{.State.Health.Status}}' nac-authenticator 2>/dev/null || echo 'missing')"
        emp_ip="$(docker exec nac-employee ip -4 -o addr show dev lan0 2>/dev/null | awk '{print $4}' | head -n1 || true)"
        unk_ip="$(docker exec nac-unknown ip -4 -o addr show dev lan0 2>/dev/null | awk '{print $4}' | head -n1 || true)"
        prt_ip="$(docker exec nac-printer ip -4 -o addr show dev lan0 2>/dev/null | awk '{print $4}' | head -n1 || true)"
        bad_fail="$(docker exec nac-bad-employee grep -c 'CTRL-EVENT-EAP-FAILURE' /var/log/wpa_supplicant.log 2>/dev/null || echo 0)"

        if [ "${fr_health}" = "healthy" ] \
            && [ "${auth_health}" = "healthy" ] \
            && [[ "${emp_ip}" == 10.10.10.* ]] \
            && [[ "${unk_ip}" == 10.10.30.* ]] \
            && [[ "${prt_ip}" == 10.10.20.* ]] \
            && [ "${bad_fail}" -ge 1 ]; then
            printf 'Lab settled after %ss (employee=%s, unknown=%s, printer=%s, bad-employee EAP-FAILURE=%s).\n' \
                "${elapsed}" "${emp_ip}" "${unk_ip}" "${prt_ip}" "${bad_fail}"
            return 0
        fi
        sleep 2
        elapsed=$((elapsed + 2))
    done
    printf 'WARNING: Lab did not fully settle within %ss; proceeding with checks to capture exact state.\n' "${max_wait}"
    return 0
}

# ==============================================================================
# Readiness Wait
# ==============================================================================
wait_for_lab_settle

# ==============================================================================
# 1. Stack & Zero-Published-Port Check
# ==============================================================================
section "1. Stack & Zero-Published-Port Check"

printf '\n$ docker compose ps\n'
COMPOSE_PS_OUT="$(docker compose ps 2>&1)"
printf '%s\n' "${COMPOSE_PS_OUT}"

ALL_RUNNING=1
for c in "${CONTAINERS[@]}"; do
    status="$(docker inspect -f '{{.State.Status}}' "${c}" 2>/dev/null || echo 'missing')"
    if [ "${status}" != "running" ]; then
        ALL_RUNNING=0
        fail "Container ${c} is not running (status=${status})"
    fi
done
if [ "${ALL_RUNNING}" -eq 1 ]; then
    pass "All 6 lab containers are running (${CONTAINERS[*]})"
fi

for hc in nac-freeradius nac-authenticator; do
    hstatus="$(docker inspect -f '{{.State.Health.Status}}' "${hc}" 2>/dev/null || echo 'missing')"
    if [ "${hstatus}" = "healthy" ]; then
        pass "Container ${hc} healthcheck is healthy"
    else
        fail "Container ${hc} healthcheck is not healthy (status=${hstatus})"
    fi
done

printf '\n$ docker inspect -f "{{.Name}} -> {{json .NetworkSettings.Ports}}" %s\n' "${CONTAINERS[*]}"
PORTS_JSON_OUT="$(docker inspect -f '{{.Name}} -> {{json .NetworkSettings.Ports}}' "${CONTAINERS[@]}" 2>&1)"
printf '%s\n' "${PORTS_JSON_OUT}"

HOST_PORTS_FOUND="$(python3 - "${CONTAINERS[@]}" <<'PY'
import json, subprocess, sys
containers = sys.argv[1:]
raw = subprocess.check_output(["docker", "inspect", *containers], text=True)
data = json.loads(raw)
published = []
for item in data:
    name = item.get("Name", "").lstrip("/")
    ports = (item.get("NetworkSettings") or {}).get("Ports") or {}
    for cport, bindings in ports.items():
        if bindings:
            for b in bindings:
                if b.get("HostPort"):
                    published.append(f"{name}:{b.get('HostIp', '')}:{b.get('HostPort')}->{cport}")
if published:
    print("\n".join(published))
PY
)"
if [ -z "${HOST_PORTS_FOUND}" ]; then
    pass "Zero host ports published across all 6 containers"
else
    fail "Unexpected published host ports detected: ${HOST_PORTS_FOUND}"
fi

# ==============================================================================
# 2. FreeRADIUS Local Auth Tests (radtest inside nac-freeradius)
# ==============================================================================
section "2. FreeRADIUS Local Auth Tests (radtest inside nac-freeradius)"

run_radtest_case() {
    local label="$1"
    local user="$2"
    local passw="$3"
    local expected_code="$4"
    local expected_vlan="$5"

    printf '\n$ docker exec nac-freeradius /opt/bin/radtest %s %s 127.0.0.1 0 testing123\n' "${user}" "${passw}"
    local out rc
    out="$(docker exec nac-freeradius /opt/bin/radtest "${user}" "${passw}" 127.0.0.1 0 testing123 2>&1)"
    rc=$?
    printf '%s\n' "${out}"

    if [ "${expected_code}" = "Access-Accept" ]; then
        if [ "${rc}" -eq 0 ] \
            && printf '%s\n' "${out}" | grep -q 'Received Access-Accept' \
            && printf '%s\n' "${out}" | grep -Eq "Tunnel-Private-Group-Id(:0)? = \"${expected_vlan}\""; then
            pass "radtest ${label}: Access-Accept with Tunnel-Private-Group-Id = \"${expected_vlan}\""
        else
            fail "radtest ${label}: expected Access-Accept + VLAN ${expected_vlan} (rc=${rc})"
        fi
    else
        if printf '%s\n' "${out}" | grep -q 'Received Access-Reject' \
            && ! printf '%s\n' "${out}" | grep -q 'Received Access-Accept'; then
            pass "radtest ${label}: Access-Reject outright"
        else
            fail "radtest ${label}: expected Access-Reject (rc=${rc})"
        fi
    fi
}

run_radtest_case "employee valid (alice)" "alice" "LabEmployeePass2026!" "Access-Accept" "10"
run_radtest_case "known printer MAC (022000000001)" "022000000001" "022000000001" "Access-Accept" "20"
run_radtest_case "unknown plain MAC (023000000001)" "023000000001" "023000000001" "Access-Accept" "30"
run_radtest_case "employee wrong password (alice)" "alice" "WrongLabPass999!" "Access-Reject" ""

# ==============================================================================
# 3. Employee 802.1X PEAP Authentication & VLAN 10 Placement (nac-employee)
# ==============================================================================
section "3. Employee 802.1X PEAP Authentication & VLAN 10 Placement (nac-employee)"

printf '\n$ docker exec nac-employee grep -E "CTRL-EVENT-EAP-METHOD|CTRL-EVENT-EAP-SUCCESS|CTRL-EVENT-CONNECTED|MSCHAPV2|PEAP" /var/log/wpa_supplicant.log | tail -n 20\n'
EMP_WPA_OUT="$(docker exec nac-employee sh -c 'grep -E "CTRL-EVENT-EAP-METHOD|CTRL-EVENT-EAP-SUCCESS|CTRL-EVENT-CONNECTED|MSCHAPV2|PEAP" /var/log/wpa_supplicant.log | tail -n 20' 2>&1)"
printf '%s\n' "${EMP_WPA_OUT}"

if printf '%s\n' "${EMP_WPA_OUT}" | grep -q 'CTRL-EVENT-EAP-SUCCESS' \
    && printf '%s\n' "${EMP_WPA_OUT}" | grep -q 'CTRL-EVENT-CONNECTED'; then
    pass "nac-employee wpa_supplicant log confirms PEAP-MSCHAPv2 authentication (CTRL-EVENT-EAP-SUCCESS & CTRL-EVENT-CONNECTED)"
else
    fail "nac-employee wpa_supplicant log missing CTRL-EVENT-EAP-SUCCESS or CTRL-EVENT-CONNECTED"
fi

printf '\n$ docker exec nac-employee ip -4 addr show dev lan0\n'
EMP_ADDR_OUT="$(docker exec nac-employee ip -4 addr show dev lan0 2>&1)"
printf '%s\n' "${EMP_ADDR_OUT}"
EMP_IP="$(printf '%s\n' "${EMP_ADDR_OUT}" | awk '/inet /{split($2,a,"/"); print a[1]; exit}')"

if [[ "${EMP_IP}" =~ ^10\.10\.10\.[0-9]+$ ]] && printf '%s\n' "${EMP_ADDR_OUT}" | grep -q '/24'; then
    pass "nac-employee received VLAN 10 IPv4 address ${EMP_IP}/24 on lan0"
else
    fail "nac-employee did not receive a 10.10.10.x/24 address on lan0 (got '${EMP_IP}')"
fi

printf '\n$ docker exec nac-employee ping -c 3 -W 2 -I lan0 10.10.10.1\n'
EMP_PING_OUT="$(docker exec nac-employee ping -c 3 -W 2 -I lan0 10.10.10.1 2>&1)"
EMP_PING_RC=$?
printf '%s\n' "${EMP_PING_OUT}"
if [ "${EMP_PING_RC}" -eq 0 ] && printf '%s\n' "${EMP_PING_OUT}" | grep -q ' 0% packet loss'; then
    pass "nac-employee ping to VLAN 10 gateway 10.10.10.1 succeeded (0% packet loss)"
else
    fail "nac-employee ping to VLAN 10 gateway 10.10.10.1 failed (rc=${EMP_PING_RC})"
fi

# ==============================================================================
# 4. Unknown Plain Endpoint MAB Fallback & Restricted VLAN 30 (nac-unknown)
# ==============================================================================
section "4. Unknown Plain Endpoint MAB Fallback & Restricted VLAN 30 Placement (nac-unknown)"

printf '\n$ docker exec nac-unknown ps -ef\n'
UNK_PS_OUT="$(docker exec nac-unknown ps -ef 2>&1)"
printf '%s\n' "${UNK_PS_OUT}"
if ! docker exec nac-unknown pgrep -x wpa_supplicant >/dev/null 2>&1; then
    pass "nac-unknown has NO wpa_supplicant process running"
else
    fail "nac-unknown unexpectedly has wpa_supplicant running"
fi

printf '\n$ docker exec nac-unknown ip -4 addr show dev lan0\n'
UNK_ADDR_OUT="$(docker exec nac-unknown ip -4 addr show dev lan0 2>&1)"
printf '%s\n' "${UNK_ADDR_OUT}"
UNK_IP="$(printf '%s\n' "${UNK_ADDR_OUT}" | awk '/inet /{split($2,a,"/"); print a[1]; exit}')"

if [[ "${UNK_IP}" =~ ^10\.10\.30\.[0-9]+$ ]] && printf '%s\n' "${UNK_ADDR_OUT}" | grep -q '/24'; then
    pass "nac-unknown received Restricted VLAN 30 IPv4 address ${UNK_IP}/24 on lan0"
else
    fail "nac-unknown did not receive a 10.10.30.x/24 address on lan0 (got '${UNK_IP}')"
fi

printf '\n$ docker exec nac-unknown ping -c 3 -W 2 -I lan0 10.10.30.1\n'
UNK_PING_OUT="$(docker exec nac-unknown ping -c 3 -W 2 -I lan0 10.10.30.1 2>&1)"
UNK_PING_RC=$?
printf '%s\n' "${UNK_PING_OUT}"
if [ "${UNK_PING_RC}" -eq 0 ] && printf '%s\n' "${UNK_PING_OUT}" | grep -q ' 0% packet loss'; then
    pass "nac-unknown ping to VLAN 30 gateway 10.10.30.1 succeeded (0% packet loss)"
else
    fail "nac-unknown ping to VLAN 30 gateway 10.10.30.1 failed (rc=${UNK_PING_RC})"
fi

# ==============================================================================
# 5. Known Printer MAC MAB & VLAN 20 Placement (nac-printer)
# ==============================================================================
section "5. Known Printer MAC MAB & VLAN 20 Placement (nac-printer)"

printf '\n$ docker exec nac-printer ps -ef\n'
PRT_PS_OUT="$(docker exec nac-printer ps -ef 2>&1)"
printf '%s\n' "${PRT_PS_OUT}"
if ! docker exec nac-printer pgrep -x wpa_supplicant >/dev/null 2>&1; then
    pass "nac-printer has NO wpa_supplicant process running"
else
    fail "nac-printer unexpectedly has wpa_supplicant running"
fi

printf '\n$ docker exec nac-printer ip -4 addr show dev lan0\n'
PRT_ADDR_OUT="$(docker exec nac-printer ip -4 addr show dev lan0 2>&1)"
printf '%s\n' "${PRT_ADDR_OUT}"
PRT_IP="$(printf '%s\n' "${PRT_ADDR_OUT}" | awk '/inet /{split($2,a,"/"); print a[1]; exit}')"

if [[ "${PRT_IP}" =~ ^10\.10\.20\.[0-9]+$ ]] && printf '%s\n' "${PRT_ADDR_OUT}" | grep -q '/24'; then
    pass "nac-printer received VLAN 20 IPv4 address ${PRT_IP}/24 on lan0"
else
    fail "nac-printer did not receive a 10.10.20.x/24 address on lan0 (got '${PRT_IP}')"
fi

printf '\n$ docker exec nac-printer ping -c 3 -W 2 -I lan0 10.10.20.1\n'
PRT_PING_OUT="$(docker exec nac-printer ping -c 3 -W 2 -I lan0 10.10.20.1 2>&1)"
PRT_PING_RC=$?
printf '%s\n' "${PRT_PING_OUT}"
if [ "${PRT_PING_RC}" -eq 0 ] && printf '%s\n' "${PRT_PING_OUT}" | grep -q ' 0% packet loss'; then
    pass "nac-printer ping to VLAN 20 gateway 10.10.20.1 succeeded (0% packet loss)"
else
    fail "nac-printer ping to VLAN 20 gateway 10.10.20.1 failed (rc=${PRT_PING_RC})"
fi

# ==============================================================================
# 6. Cross-VLAN Isolation (Proved with Real Pings)
# ==============================================================================
section "6. Cross-VLAN Isolation (Proved with Real Pings)"

assert_ping_blocked() {
    local src_container="$1"
    local dst_ip="$2"
    local desc="$3"

    if [ -z "${dst_ip}" ]; then
        fail "Cross-VLAN isolation (${desc}): destination IP unavailable"
        return
    fi

    printf '\n$ docker exec %s ping -c 2 -W 1 -I lan0 %s\n' "${src_container}" "${dst_ip}"
    local out rc
    out="$(docker exec "${src_container}" ping -c 2 -W 1 -I lan0 "${dst_ip}" 2>&1)"
    rc=$?
    printf '%s\n' "${out}"

    if [ "${rc}" -ne 0 ] && printf '%s\n' "${out}" | grep -q '100% packet loss'; then
        pass "Cross-VLAN blocked: ${desc} (${src_container} -> ${dst_ip}, 100% packet loss)"
    else
        fail "Cross-VLAN NOT blocked: ${desc} (${src_container} -> ${dst_ip}, rc=${rc})"
    fi
}

assert_ping_blocked "nac-employee" "10.10.30.1" "VLAN 10 employee -> VLAN 30 gateway"
assert_ping_blocked "nac-employee" "${UNK_IP}" "VLAN 10 employee -> VLAN 30 nac-unknown (${UNK_IP})"
assert_ping_blocked "nac-employee" "10.10.20.1" "VLAN 10 employee -> VLAN 20 gateway"

assert_ping_blocked "nac-unknown" "10.10.10.1" "VLAN 30 unknown -> VLAN 10 gateway"
assert_ping_blocked "nac-unknown" "${EMP_IP}" "VLAN 30 unknown -> VLAN 10 nac-employee (${EMP_IP})"
assert_ping_blocked "nac-unknown" "10.10.20.1" "VLAN 30 unknown -> VLAN 20 gateway"

assert_ping_blocked "nac-printer" "10.10.10.1" "VLAN 20 printer -> VLAN 10 gateway"
assert_ping_blocked "nac-printer" "10.10.30.1" "VLAN 20 printer -> VLAN 30 gateway"

# ==============================================================================
# 7. Wrong-Password PEAP Rejection & Quarantine (nac-bad-employee + Switch State)
# ==============================================================================
section "7. Wrong-Password PEAP Rejection & Quarantine (nac-bad-employee)"

printf '\n$ docker exec nac-bad-employee grep -E "CTRL-EVENT-EAP-METHOD|CTRL-EVENT-EAP-FAILURE|MSCHAPV2|EAP-FAILURE" /var/log/wpa_supplicant.log | tail -n 20\n'
BAD_WPA_OUT="$(docker exec nac-bad-employee sh -c 'grep -E "CTRL-EVENT-EAP-METHOD|CTRL-EVENT-EAP-FAILURE|MSCHAPV2|EAP-FAILURE" /var/log/wpa_supplicant.log | tail -n 20' 2>&1)"
printf '%s\n' "${BAD_WPA_OUT}"
if printf '%s\n' "${BAD_WPA_OUT}" | grep -q 'CTRL-EVENT-EAP-FAILURE'; then
    pass "nac-bad-employee wpa_supplicant log confirms CTRL-EVENT-EAP-FAILURE"
else
    fail "nac-bad-employee wpa_supplicant log missing CTRL-EVENT-EAP-FAILURE"
fi

printf '\n$ docker logs nac-freeradius 2>&1 | grep -E "Sent Access-Reject|MSCHAP|Login incorrect|02-99-00-00-00-01|02:99:00:00:00:01" | tail -n 25\n'
FR_REJECT_OUT="$(docker logs nac-freeradius 2>&1 | grep -E 'Sent Access-Reject|MSCHAP|Login incorrect|02-99-00-00-00-01|02:99:00:00:00:01' | tail -n 25)"
printf '%s\n' "${FR_REJECT_OUT}"
if printf '%s\n' "${FR_REJECT_OUT}" | grep -q 'Sent Access-Reject' \
    && printf '%s\n' "${FR_REJECT_OUT}" | grep -Eq 'MSCHAP|mschap|Login incorrect'; then
    pass "nac-freeradius logs confirm Access-Reject for alice (MSCHAP failure / wrong password)"
else
    fail "nac-freeradius logs missing expected Access-Reject / MSCHAP failure for alice"
fi

printf '\n$ docker exec nac-bad-employee ip -4 addr show dev lan0\n'
BAD_ADDR_OUT="$(docker exec nac-bad-employee ip -4 addr show dev lan0 2>&1)"
printf '%s\n' "${BAD_ADDR_OUT}"
if ! printf '%s\n' "${BAD_ADDR_OUT}" | grep -q 'inet '; then
    pass "nac-bad-employee has NO IPv4 address assigned on lan0 (quarantined)"
else
    fail "nac-bad-employee unexpectedly received an IPv4 address on lan0: ${BAD_ADDR_OUT}"
fi

printf '\n$ docker exec nac-authenticator bridge vlan show\n'
BRIDGE_VLAN_OUT="$(docker exec nac-authenticator bridge vlan show 2>&1)"
printf '%s\n' "${BRIDGE_VLAN_OUT}"

printf '\n$ docker exec nac-authenticator bridge fdb show br br0\n'
BRIDGE_FDB_OUT="$(docker exec nac-authenticator bridge fdb show br br0 2>&1)"
printf '%s\n' "${BRIDGE_FDB_OUT}"

printf '\n$ docker exec nac-authenticator cat /var/run/nac-state.json\n'
NAC_STATE_OUT="$(docker exec nac-authenticator cat /var/run/nac-state.json 2>&1)"
printf '%s\n' "${NAC_STATE_OUT}"

printf '\n$ docker exec nac-authenticator cat /var/log/nac-controller.log\n'
NAC_LOG_OUT="$(docker exec nac-authenticator cat /var/log/nac-controller.log 2>&1)"
printf '%s\n' "${NAC_LOG_OUT}"

# Programmatic verification of nac-state.json, bridge vlan show, and bridge fdb show br br0
STATE_CHECK_OUT="$(python3 - "${NAC_STATE_OUT}" "${BRIDGE_VLAN_OUT}" "${BRIDGE_FDB_OUT}" "${NAC_LOG_OUT}" <<'PY'
import json, re, sys

state_raw, vlan_raw, fdb_raw, log_raw = sys.argv[1:5]
errors = []

try:
    state = json.loads(state_raw)
except Exception as exc:
    print(f"ERROR: invalid nac-state.json: {exc}")
    sys.exit(1)

expected = {
    "swp1": {"mode": "802.1X", "mac": "02:10:00:00:00:01", "vlan": 10},
    "swp2": {"mode": "MAB", "mac": "02:30:00:00:00:01", "vlan": 30},
    "swp3": {"mode": "MAB", "mac": "02:20:00:00:00:01", "vlan": 20},
    "swp4": {"mode": "LOCKED", "mac": "02:99:00:00:00:01", "vlan": 999},
}

for port, exp in expected.items():
    entry = state.get(port)
    if not entry:
        errors.append(f"Missing {port} in nac-state.json")
        continue
    if entry.get("mode") != exp["mode"]:
        errors.append(f"{port}: expected mode={exp['mode']}, got {entry.get('mode')}")
    if (entry.get("mac") or "").lower() != exp["mac"]:
        errors.append(f"{port}: expected mac={exp['mac']}, got {entry.get('mac')}")
    if entry.get("vlan") != exp["vlan"]:
        errors.append(f"{port}: expected vlan={exp['vlan']}, got {entry.get('vlan')}")

# Parse `bridge vlan show` per interface
port_vlans = {}
cur_port = None
for line in vlan_raw.splitlines():
    if not line.strip() or line.startswith("port"):
        continue
    if not line[0].isspace():
        parts = line.split()
        cur_port = parts[0]
        port_vlans.setdefault(cur_port, [])
        if len(parts) >= 2:
            port_vlans[cur_port].append(" ".join(parts[1:]))
    elif cur_port:
        port_vlans[cur_port].append(line.strip())

for port, exp in expected.items():
    lines = port_vlans.get(port, [])
    vid = str(exp["vlan"])
    has_pvid = any(re.match(rf"^{vid}\s+.*PVID.*Egress Untagged", l) for l in lines)
    if not has_pvid:
        errors.append(f"bridge vlan show: {port} missing '{vid} PVID Egress Untagged' (got {lines})")
    if port == "swp4":
        for forbidden in ("10", "20", "30"):
            if any(re.match(rf"^{forbidden}\b", l) for l in lines):
                errors.append(f"bridge vlan show: swp4 unexpectedly has allowed VLAN {forbidden}")

# Parse `bridge fdb show br br0` for unlocked static entries & locked quarantine on swp4
fdb_lines = [l.strip().lower() for l in fdb_raw.splitlines() if l.strip()]
for port in ("swp1", "swp2", "swp3"):
    mac = expected[port]["mac"]
    vid = str(expected[port]["vlan"])
    matched = any(
        mac in l and f"dev {port}" in l and f"vlan {vid}" in l and "static" in l and "locked" not in l
        for l in fdb_lines
    )
    if not matched:
        errors.append(f"bridge fdb: {port} missing unlocked static entry for {mac} vlan {vid}")

# For swp4: must NOT have an unlocked static entry on VLAN 10/20/30
swp4_mac = expected["swp4"]["mac"]
for vid in ("10", "20", "30"):
    if any(swp4_mac in l and "dev swp4" in l and f"vlan {vid}" in l for l in fdb_lines):
        errors.append(f"bridge fdb: swp4 unexpectedly has FDB entry for {swp4_mac} on VLAN {vid}")

# Check MAB suppression logged or recorded for swp4
swp4_msg = (state.get("swp4", {}).get("message") or "").lower()
if "mab suppressed" not in swp4_msg and "mab suppressed" not in log_raw.lower():
    errors.append("MAB suppression on swp4 EAP failure not confirmed in state/controller log")

if errors:
    print("\n".join(errors))
    sys.exit(1)
print("ALL_SWITCH_CHECKS_OK")
PY
)"
STATE_CHECK_RC=$?
if [ "${STATE_CHECK_RC}" -eq 0 ]; then
    pass "Switch state, bridge VLAN table, and FDB table verified: swp1=VLAN10(802.1X), swp2=VLAN30(MAB), swp3=VLAN20(MAB), swp4=VLAN999(LOCKED, MAB suppressed)"
else
    fail "Switch state / bridge VLAN / FDB verification failed: ${STATE_CHECK_OUT}"
fi

# ==============================================================================
# Final Summary
# ==============================================================================
section "FINAL VERIFICATION SUMMARY"
printf 'Observed Endpoint IPs:\n'
printf '  nac-employee     (swp1 / 02:10:00:00:00:01 / VLAN 10 / 802.1X) : %s\n' "${EMP_IP:-NONE}"
printf '  nac-unknown      (swp2 / 02:30:00:00:00:01 / VLAN 30 / MAB)    : %s\n' "${UNK_IP:-NONE}"
printf '  nac-printer      (swp3 / 02:20:00:00:00:01 / VLAN 20 / MAB)    : %s\n' "${PRT_IP:-NONE}"
BAD_IP="$(printf '%s\n' "${BAD_ADDR_OUT}" | awk '/inet /{print $2; exit}')"
printf '  nac-bad-employee (swp4 / 02:99:00:00:00:01 / VLAN 999 / LOCKED): %s\n' "${BAD_IP:-NONE}"
printf '\nChecks Passed: %d\n' "${PASS_COUNT}"
printf 'Checks Failed: %d\n' "${FAIL_COUNT}"

if [ "${FAIL_COUNT}" -gt 0 ]; then
    printf '\nFailed checks:\n'
    for f in "${FAILED_CHECKS[@]}"; do
        printf '  - %s\n' "${f}"
    done
    exit 1
fi

printf '\nALL NAC LAB END-TO-END CHECKS PASSED!\n'
exit 0
