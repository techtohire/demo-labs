#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

CONTAINERS=(vrf-router red-host red-svc blue-host blue-svc)
PASS_COUNT=0
FAIL_COUNT=0

log_section() {
    echo ""
    echo "================================================================================"
    echo "$1"
    echo "================================================================================"
}

pass() {
    PASS_COUNT=$((PASS_COUNT + 1))
    echo "[PASS] $1"
}

fail() {
    FAIL_COUNT=$((FAIL_COUNT + 1))
    echo "[FAIL] $1" >&2
    exit 1
}

assert_contains() {
    local haystack="$1"
    local pattern="$2"
    local desc="$3"
    if printf '%s\n' "${haystack}" | grep -Eq "${pattern}"; then
        pass "${desc}"
    else
        echo "--- Output did not match /${pattern}/ ---" >&2
        printf '%s\n' "${haystack}" >&2
        fail "${desc}"
    fi
}

assert_not_contains() {
    local haystack="$1"
    local pattern="$2"
    local desc="$3"
    if printf '%s\n' "${haystack}" | grep -Eq "${pattern}"; then
        echo "--- Output unexpectedly matched /${pattern}/ ---" >&2
        printf '%s\n' "${haystack}" >&2
        fail "${desc}"
    else
        pass "${desc}"
    fi
}

assert_ping_succeeds() {
    local container="$1"
    local target="$2"
    local desc="$3"
    local out=""

    if out="$(docker compose exec -T "${container}" ping -c 3 -W 1 "${target}" 2>&1)"; then
        if printf '%s\n' "${out}" | grep -Eq '0% packet loss'; then
            pass "${desc} (${container} -> ${target}: 0% loss)"
        else
            printf '%s\n' "${out}" >&2
            fail "${desc} (${container} -> ${target}: non-zero packet loss)"
        fi
    else
        printf '%s\n' "${out}" >&2
        fail "${desc} (${container} -> ${target}: ping exited non-zero)"
    fi
}

assert_ping_fails() {
    local container="$1"
    local target="$2"
    local desc="$3"
    local out=""
    local rc=0

    set +e
    out="$(docker compose exec -T "${container}" ping -c 2 -W 1 "${target}" 2>&1)"
    rc=$?
    set -e

    if [ "${rc}" -eq 0 ]; then
        printf '%s\n' "${out}" >&2
        fail "${desc} (${container} -> ${target}: unexpectedly succeeded)"
    fi

    if printf '%s\n' "${out}" | grep -Eq '100% packet loss'; then
        pass "${desc} (${container} -> ${target}: 100% loss, exit=${rc})"
    else
        printf '%s\n' "${out}" >&2
        fail "${desc} (${container} -> ${target}: expected 100% packet loss)"
    fi
}

check_1_health() {
    log_section "CHECK 1: Router and VRF Health"

    for c in "${CONTAINERS[@]}"; do
        local status port_bindings net_ports privileged
        status="$(docker inspect --format '{{.State.Status}}' "${c}" 2>/dev/null || true)"
        if [ "${status}" = "running" ]; then
            pass "Container ${c} is running"
        else
            fail "Container ${c} is not running (status='${status}')"
        fi

        port_bindings="$(docker inspect --format '{{json .HostConfig.PortBindings}}' "${c}")"
        net_ports="$(docker inspect --format '{{json .NetworkSettings.Ports}}' "${c}")"
        if { [ "${port_bindings}" = "{}" ] || [ "${port_bindings}" = "null" ]; } && \
           { [ "${net_ports}" = "{}" ] || [ "${net_ports}" = "null" ]; }; then
            pass "Container ${c} publishes zero host ports (PortBindings=${port_bindings}, Ports=${net_ports})"
        else
            fail "Container ${c} has published/exposed ports (PortBindings=${port_bindings}, Ports=${net_ports})"
        fi

        privileged="$(docker inspect --format '{{.HostConfig.Privileged}}' "${c}")"
        if [ "${privileged}" = "false" ]; then
            pass "Container ${c} runs non-privileged (Privileged=false)"
        else
            fail "Container ${c} is running privileged"
        fi
    done

    local vrf_links
    vrf_links="$(docker compose exec -T vrf-router ip -d link show type vrf)"
    echo "${vrf_links}"
    assert_contains "${vrf_links}" 'vrf-red:.*state UP' "vrf-red device exists and is UP"
    assert_contains "${vrf_links}" 'vrf table 100' "vrf-red uses routing table 100"
    assert_contains "${vrf_links}" 'vrf-blue:.*state UP' "vrf-blue device exists and is UP"
    assert_contains "${vrf_links}" 'vrf table 200' "vrf-blue uses routing table 200"

    local red_slaves blue_slaves
    red_slaves="$(docker compose exec -T vrf-router ip -o link show master vrf-red)"
    blue_slaves="$(docker compose exec -T vrf-router ip -o link show master vrf-blue)"
    assert_contains "${red_slaves}" 'eth-red@' "eth-red is enslaved to vrf-red"
    assert_contains "${red_slaves}" 'eth-red-svc@' "eth-red-svc is enslaved to vrf-red"
    assert_contains "${blue_slaves}" 'eth-blue@' "eth-blue is enslaved to vrf-blue"
    assert_contains "${blue_slaves}" 'eth-blue-svc@' "eth-blue-svc is enslaved to vrf-blue"

    local daemons
    daemons="$(docker compose exec -T vrf-router vtysh -c "show daemons")"
    echo "FRR daemons: ${daemons}"
    assert_contains "${daemons}" '\bzebra\b' "FRR zebra daemon is running"
    assert_contains "${daemons}" '\bstaticd\b' "FRR staticd daemon is running"
}

check_2_vrf_tables() {
    local prefix="${1:-}"
    log_section "${prefix}CHECK 2: Per-VRF Routing Tables"

    local red_rib blue_rib
    red_rib="$(docker compose exec -T vrf-router vtysh -c "show ip route vrf vrf-red")"
    blue_rib="$(docker compose exec -T vrf-router vtysh -c "show ip route vrf vrf-blue")"

    echo "--- FRR: show ip route vrf vrf-red ---"
    echo "${red_rib}"
    echo ""
    echo "--- FRR: show ip route vrf vrf-blue ---"
    echo "${blue_rib}"
    echo ""

    # Assertions on vrf-red
    assert_contains "${red_rib}" '^C>\*[[:space:]]+198\.51\.100\.0/24.*eth-red(,|[[:space:]]|$)' \
        "${prefix}vrf-red has connected route 198.51.100.0/24 on eth-red"
    assert_contains "${red_rib}" '^C>\*[[:space:]]+203\.0\.113\.0/24.*eth-red-svc(,|[[:space:]]|$)' \
        "${prefix}vrf-red has connected route 203.0.113.0/24 on eth-red-svc"
    assert_not_contains "${red_rib}" '192\.0\.2\.0/24' \
        "${prefix}vrf-red does NOT contain BLUE service subnet 192.0.2.0/24"
    assert_not_contains "${red_rib}" 'eth-blue(,|[[:space:]]|$)' \
        "${prefix}vrf-red does NOT reference eth-blue"
    assert_not_contains "${red_rib}" 'eth-blue-svc(,|[[:space:]]|$)' \
        "${prefix}vrf-red does NOT reference eth-blue-svc"
    assert_not_contains "${red_rib}" '^S' \
        "${prefix}vrf-red has ZERO static/leaked routes"

    # Assertions on vrf-blue
    assert_contains "${blue_rib}" '^C>\*[[:space:]]+198\.51\.100\.0/24.*eth-blue(,|[[:space:]]|$)' \
        "${prefix}vrf-blue has connected route 198.51.100.0/24 on eth-blue"
    assert_contains "${blue_rib}" '^C>\*[[:space:]]+192\.0\.2\.0/24.*eth-blue-svc(,|[[:space:]]|$)' \
        "${prefix}vrf-blue has connected route 192.0.2.0/24 on eth-blue-svc"
    assert_contains "${blue_rib}" '^S>\*[[:space:]]+203\.0\.113\.0/24.*via 203\.0\.113\.10, eth-red-svc \(vrf vrf-red\)' \
        "${prefix}vrf-blue has active leaked route 203.0.113.0/24 via eth-red-svc (vrf vrf-red)"
    assert_not_contains "${blue_rib}" 'eth-red(,|[[:space:]]|$)' \
        "${prefix}vrf-blue does NOT reference eth-red"
    assert_not_contains "${blue_rib}" '198\.51\.100\.10/32' \
        "${prefix}vrf-blue does NOT contain 198.51.100.10/32"

    local static_count leak_count
    static_count="$(printf '%s\n' "${blue_rib}" | grep -Ec '^S' || true)"
    leak_count="$(printf '%s\n' "${blue_rib}" | grep -Ec '\(vrf ' || true)"
    if [ "${static_count}" -eq 1 ] && [ "${leak_count}" -eq 1 ]; then
        pass "${prefix}vrf-blue contains ONLY the single controlled leaked route (static=${static_count}, cross-vrf=${leak_count})"
    else
        fail "${prefix}vrf-blue expected exactly 1 static/leaked route, got static=${static_count}, cross-vrf=${leak_count}"
    fi
}

check_3_reachability() {
    local prefix="${1:-}"
    log_section "${prefix}CHECK 3: Intra-Tenant Reachability"

    assert_ping_succeeds red-host  198.51.100.1 "${prefix}RED host reaches RED gateway"
    assert_ping_succeeds red-host  203.0.113.10 "${prefix}RED host reaches RED service"
    assert_ping_succeeds blue-host 198.51.100.1 "${prefix}BLUE host reaches BLUE gateway"
    assert_ping_succeeds blue-host 192.0.2.20   "${prefix}BLUE host reaches BLUE service"
}

check_4_isolation() {
    local prefix="${1:-}"
    log_section "${prefix}CHECK 4: Tenant Isolation and Overlapping IPs"

    assert_ping_fails red-host  192.0.2.20    "${prefix}RED host CANNOT reach BLUE-only service"
    assert_ping_fails blue-host 198.51.100.10 "${prefix}BLUE host CANNOT reach RED host"
    assert_ping_fails red-host  198.51.100.20 "${prefix}RED host CANNOT reach BLUE host"

    local eth_red_addr eth_blue_addr t100 t200
    eth_red_addr="$(docker compose exec -T vrf-router ip -4 addr show dev eth-red)"
    eth_blue_addr="$(docker compose exec -T vrf-router ip -4 addr show dev eth-blue)"
    t100="$(docker compose exec -T vrf-router ip route show table 100)"
    t200="$(docker compose exec -T vrf-router ip route show table 200)"

    assert_contains "${eth_red_addr}" 'inet 198\.51\.100\.1/24' \
        "${prefix}vrf-router eth-red (vrf-red) holds overlapping IP 198.51.100.1/24"
    assert_contains "${eth_blue_addr}" 'inet 198\.51\.100\.1/24' \
        "${prefix}vrf-router eth-blue (vrf-blue) holds overlapping IP 198.51.100.1/24"
    assert_contains "${t100}" '^198\.51\.100\.0/24 dev eth-red ' \
        "${prefix}table 100 (vrf-red) owns 198.51.100.0/24 via eth-red"
    assert_contains "${t200}" '^198\.51\.100\.0/24 dev eth-blue ' \
        "${prefix}table 200 (vrf-blue) owns 198.51.100.0/24 via eth-blue"
}

check_5_controlled_leak() {
    local prefix="${1:-}"
    log_section "${prefix}CHECK 5: Controlled Inter-VRF Route Leak"

    assert_ping_succeeds blue-host 203.0.113.10 "${prefix}BLUE host reaches leaked RED service"
    assert_ping_fails    red-host  192.0.2.20   "${prefix}Isolation preserved: RED host still CANNOT reach BLUE-only service"
    assert_ping_fails    blue-host 198.51.100.10 "${prefix}Isolation preserved: BLUE host still CANNOT reach RED host"
}

check_6_reproducibility() {
    log_section "CHECK 6: Clean Teardown and Reproducibility"

    echo "Running: make clean"
    make clean
    echo "Running: make up"
    make up

    check_2_vrf_tables "[Repro] "
    check_3_reachability "[Repro] "
    check_4_isolation "[Repro] "
    check_5_controlled_leak "[Repro] "
    pass "Clean teardown and full rebuild reproduced all checks"
}

main() {
    check_1_health
    check_2_vrf_tables
    check_3_reachability
    check_4_isolation
    check_5_controlled_leak
    check_6_reproducibility

    log_section "SUMMARY"
    echo "ALL 6 CHECKS PASSED (${PASS_COUNT} assertions passed, ${FAIL_COUNT} failed)."
}

main "$@"
