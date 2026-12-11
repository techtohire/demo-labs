#!/usr/bin/env bash
set -euo pipefail

# Automated verification suite for the FRR EVPN/VXLAN fabric lab.
# Prints clear PASS / FAIL per check and exits non-zero on any failure.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "$REPO_ROOT"

PASS_COUNT=0
FAIL_COUNT=0

pass() {
    PASS_COUNT=$((PASS_COUNT + 1))
    printf '[PASS] %s\n' "$*"
}

fail() {
    FAIL_COUNT=$((FAIL_COUNT + 1))
    printf '[FAIL] %s\n' "$*" >&2
}

run_make_or_fallback() {
    local target="$1"
    local log_tmp
    log_tmp="$(mktemp)"
    if command -v make >/dev/null 2>&1; then
        if ! COMPOSE_PROGRESS=quiet make "$target" >"$log_tmp" 2>&1; then
            cat "$log_tmp" >&2
            rm -f "$log_tmp"
            return 1
        fi
    else
        case "$target" in
            up)
                if ! (COMPOSE_PROGRESS=quiet docker compose up -d && ./scripts/setup-fabric.sh) >"$log_tmp" 2>&1; then
                    cat "$log_tmp" >&2
                    rm -f "$log_tmp"
                    return 1
                fi
                ;;
            down)
                if ! COMPOSE_PROGRESS=quiet ./scripts/teardown-fabric.sh >"$log_tmp" 2>&1; then
                    cat "$log_tmp" >&2
                    rm -f "$log_tmp"
                    return 1
                fi
                ;;
            *)
                rm -f "$log_tmp"
                printf '[ERROR] Unsupported fallback target: %s\n' "$target" >&2
                return 1
                ;;
        esac
    fi
    rm -f "$log_tmp"
}

get_vxlan_counters() {
    local leaf="$1"
    # Outputs "<rx_packets> <tx_packets>" from ip -s link show vxlan10010.
    docker exec "$leaf" ip -s link show vxlan10010 | awk '
        /RX:/ { getline; rx=$2 }
        /TX:/ { getline; tx=$2 }
        END { printf "%s %s", rx+0, tx+0 }
    '
}

check_bgp_evpn_sessions() {
    local s1 s2 ok=1
    s1="$(docker exec evpn-leaf1 vtysh -c "show bgp l2vpn evpn summary json" 2>/dev/null || true)"
    s2="$(docker exec evpn-leaf2 vtysh -c "show bgp l2vpn evpn summary json" 2>/dev/null || true)"

    if ! printf '%s' "$s1" | grep -q '"10.255.0.12"' || \
       ! printf '%s' "$s1" | grep -q '"remoteAs":65102' || \
       ! printf '%s' "$s1" | grep -q '"state":"Established"'; then
        ok=0
    fi
    if ! printf '%s' "$s2" | grep -q '"10.255.0.11"' || \
       ! printf '%s' "$s2" | grep -q '"remoteAs":65101' || \
       ! printf '%s' "$s2" | grep -q '"state":"Established"'; then
        ok=0
    fi

    if [ "$ok" -eq 1 ]; then
        pass "Check 1: BGP L2VPN EVPN sessions Established on evpn-leaf1 (AS 65101 <-> 65102) and evpn-leaf2 (AS 65102 <-> 65101)"
    else
        fail "Check 1: BGP L2VPN EVPN sessions not Established on both leaves"
    fi
}

check_evpn_vni() {
    local v1 v2 ok=1
    v1="$(docker exec evpn-leaf1 vtysh -c "show evpn vni" 2>/dev/null || true)"
    v2="$(docker exec evpn-leaf2 vtysh -c "show evpn vni" 2>/dev/null || true)"

    if ! printf '%s\n' "$v1" | grep -Eq '^10010[[:space:]]+L2[[:space:]]+vxlan10010[[:space:]]+[0-9]+[[:space:]]+[0-9]+[[:space:]]+[1-9]'; then
        ok=0
    fi
    if ! printf '%s\n' "$v2" | grep -Eq '^10010[[:space:]]+L2[[:space:]]+vxlan10010[[:space:]]+[0-9]+[[:space:]]+[0-9]+[[:space:]]+[1-9]'; then
        ok=0
    fi

    if [ "$ok" -eq 1 ]; then
        pass "Check 2: VNI 10010 active on vxlan10010 with remote VTEP learned on both leaves"
    else
        fail "Check 2: VNI 10010 not active with remote VTEP on both leaves"
    fi
}

check_evpn_routes() {
    local r1 r2 ok=1
    r1="$(docker exec evpn-leaf1 vtysh -c "show bgp l2vpn evpn route" 2>/dev/null || true)"
    r2="$(docker exec evpn-leaf2 vtysh -c "show bgp l2vpn evpn route" 2>/dev/null || true)"

    # Leaf1: type-3 for both VTEPs + remote host2 type-2 MAC/IP + default gateway
    if ! printf '%s\n' "$r1" | grep -Fq '[3]:[0]:[32]:[10.255.0.11]' || \
       ! printf '%s\n' "$r1" | grep -Fq '[3]:[0]:[32]:[10.255.0.12]' || \
       ! printf '%s\n' "$r1" | grep -Fq '[2]:[0]:[48]:[02:42:0a:0a:0a:12]:[32]:[10.10.10.12]' || \
       ! printf '%s\n' "$r1" | grep -Fq '[2]:[0]:[48]:[00:00:5e:00:01:01]:[32]:[10.10.10.1]'; then
        ok=0
    fi

    # Leaf2: type-3 for both VTEPs + remote host1 type-2 MAC/IP + default gateway
    if ! printf '%s\n' "$r2" | grep -Fq '[3]:[0]:[32]:[10.255.0.11]' || \
       ! printf '%s\n' "$r2" | grep -Fq '[3]:[0]:[32]:[10.255.0.12]' || \
       ! printf '%s\n' "$r2" | grep -Fq '[2]:[0]:[48]:[02:42:0a:0a:0a:11]:[32]:[10.10.10.11]' || \
       ! printf '%s\n' "$r2" | grep -Fq '[2]:[0]:[48]:[00:00:5e:00:01:01]:[32]:[10.10.10.1]'; then
        ok=0
    fi

    if [ "$ok" -eq 1 ]; then
        pass "Check 3: EVPN route tables contain type-3 inclusive-multicast, remote type-2 MAC/IP, and default-gw routes on both leaves"
    else
        fail "Check 3: Missing expected EVPN type-2 MAC/IP or type-3 inclusive-multicast routes"
    fi
}

check_cross_fabric_pings() {
    local p12 p21 ok=1
    p12="$(docker exec evpn-host1 ping -c 4 -W 2 10.10.10.12 2>&1 || true)"
    p21="$(docker exec evpn-host2 ping -c 4 -W 2 10.10.10.11 2>&1 || true)"

    if ! printf '%s\n' "$p12" | grep -Fq '4 packets transmitted, 4 packets received, 0% packet loss' || \
       printf '%s\n' "$p12" | grep -Fq 'DUP!'; then
        ok=0
    fi
    if ! printf '%s\n' "$p21" | grep -Fq '4 packets transmitted, 4 packets received, 0% packet loss' || \
       printf '%s\n' "$p21" | grep -Fq 'DUP!'; then
        ok=0
    fi

    if [ "$ok" -eq 1 ]; then
        pass "Check 4: Cross-fabric pings succeeded with 0% packet loss (evpn-host1 <-> evpn-host2)"
    else
        fail "Check 4: Cross-fabric ping failed or saw unexpected loss/duplicates"
    fi
}

check_anycast_gateway() {
    local p1 p2 n1 n2 ok=1
    p1="$(docker exec evpn-host1 ping -c 4 -W 2 10.10.10.1 2>&1 || true)"
    p2="$(docker exec evpn-host2 ping -c 4 -W 2 10.10.10.1 2>&1 || true)"
    n1="$(docker exec evpn-host1 ip neigh show 10.10.10.1 2>/dev/null || true)"
    n2="$(docker exec evpn-host2 ip neigh show 10.10.10.1 2>/dev/null || true)"

    if ! printf '%s\n' "$p1" | grep -Fq '4 packets transmitted, 4 packets received, 0% packet loss' || \
       printf '%s\n' "$p1" | grep -Fq 'DUP!'; then
        ok=0
    fi
    if ! printf '%s\n' "$p2" | grep -Fq '4 packets transmitted, 4 packets received, 0% packet loss' || \
       printf '%s\n' "$p2" | grep -Fq 'DUP!'; then
        ok=0
    fi
    if ! printf '%s\n' "$n1" | grep -Fqi '00:00:5e:00:01:01'; then
        ok=0
    fi
    if ! printf '%s\n' "$n2" | grep -Fqi '00:00:5e:00:01:01'; then
        ok=0
    fi

    if [ "$ok" -eq 1 ]; then
        pass "Check 5: Both hosts ping anycast gateway 10.10.10.1 with 0% loss, 0 duplicates, and resolve MAC 00:00:5e:00:01:01"
    else
        fail "Check 5: Anycast gateway ping or MAC resolution (00:00:5e:00:01:01) failed"
    fi
}

check_underlay_vxlan_usage() {
    local fdb1 fdb2 ok=1
    local l1_rx_before l1_tx_before l2_rx_before l2_tx_before
    local l1_rx_after l1_tx_after l2_rx_after l2_tx_after

    fdb1="$(docker exec evpn-leaf1 bridge fdb show dev vxlan10010 2>/dev/null || true)"
    fdb2="$(docker exec evpn-leaf2 bridge fdb show dev vxlan10010 2>/dev/null || true)"

    if ! printf '%s\n' "$fdb1" | grep -Fq '02:42:0a:0a:0a:12 dst 10.255.0.12' || \
       ! printf '%s\n' "$fdb1" | grep -Fq '00:00:00:00:00:00 dst 10.255.0.12'; then
        ok=0
    fi
    if ! printf '%s\n' "$fdb2" | grep -Fq '02:42:0a:0a:0a:11 dst 10.255.0.11' || \
       ! printf '%s\n' "$fdb2" | grep -Fq '00:00:00:00:00:00 dst 10.255.0.11'; then
        ok=0
    fi

    read -r l1_rx_before l1_tx_before <<< "$(get_vxlan_counters evpn-leaf1)"
    read -r l2_rx_before l2_tx_before <<< "$(get_vxlan_counters evpn-leaf2)"

    docker exec evpn-host1 ping -c 3 -W 2 10.10.10.12 >/dev/null 2>&1 || ok=0

    read -r l1_rx_after l1_tx_after <<< "$(get_vxlan_counters evpn-leaf1)"
    read -r l2_rx_after l2_tx_after <<< "$(get_vxlan_counters evpn-leaf2)"

    if [ "$l1_rx_after" -le "$l1_rx_before" ] || [ "$l1_tx_after" -le "$l1_tx_before" ] || \
       [ "$l2_rx_after" -le "$l2_rx_before" ] || [ "$l2_tx_after" -le "$l2_tx_before" ]; then
        ok=0
    fi

    if [ "$ok" -eq 1 ]; then
        pass "Check 6: Underlay VXLAN FDB maps remote host MACs + BUM 00:00:00:00:00:00 to remote VTEPs and vxlan10010 counters incremented (leaf1 RX:${l1_rx_before}->${l1_rx_after} TX:${l1_tx_before}->${l1_tx_after}, leaf2 RX:${l2_rx_before}->${l2_rx_after} TX:${l2_tx_before}->${l2_tx_after})"
    else
        fail "Check 6: VXLAN FDB verification or vxlan10010 packet counter increment failed"
    fi
}

check_reproducibility() {
    local ok=1
    printf '[info] Check 7: Running clean teardown -> verify zero leftovers -> clean bring-up -> re-verify...\n'

    run_make_or_fallback down

    local leftover_veths leftover_containers
    leftover_veths="$(ip -o link show | awk -F': ' '{print $2}' | cut -d'@' -f1 | grep '^veth-evpn-' || true)"
    leftover_containers="$(docker ps -a --format '{{.Names}}' | grep -E '^evpn-(leaf1|leaf2|host1|host2)$' || true)"
    if [ -n "$leftover_veths" ] || [ -n "$leftover_containers" ]; then
        printf '[FAIL] Check 7: Leftover resources after down (veths="%s", containers="%s")\n' "$leftover_veths" "$leftover_containers" >&2
        FAIL_COUNT=$((FAIL_COUNT + 1))
        return
    fi

    run_make_or_fallback up

    # Confirm zero published host ports on our 4 containers.
    local published_ports
    published_ports="$(docker ps --filter 'name=^evpn-(leaf1|leaf2|host1|host2)$' --format '{{.Ports}}' | tr -d '[:space:]')"
    if [ -n "$published_ports" ]; then
        ok=0
    fi

    # Re-verify EVPN routes, cross-fabric pings, and anycast gateway after clean rebuild.
    local r1 r2 p12 p21 pg1 pg2
    r1="$(docker exec evpn-leaf1 vtysh -c "show bgp l2vpn evpn route" 2>/dev/null || true)"
    r2="$(docker exec evpn-leaf2 vtysh -c "show bgp l2vpn evpn route" 2>/dev/null || true)"
    p12="$(docker exec evpn-host1 ping -c 4 -W 2 10.10.10.12 2>&1 || true)"
    p21="$(docker exec evpn-host2 ping -c 4 -W 2 10.10.10.11 2>&1 || true)"
    pg1="$(docker exec evpn-host1 ping -c 4 -W 2 10.10.10.1 2>&1 || true)"
    pg2="$(docker exec evpn-host2 ping -c 4 -W 2 10.10.10.1 2>&1 || true)"

    if ! printf '%s\n' "$r1" | grep -Fq '[2]:[0]:[48]:[02:42:0a:0a:0a:12]:[32]:[10.10.10.12]' || \
       ! printf '%s\n' "$r1" | grep -Fq '[3]:[0]:[32]:[10.255.0.12]' || \
       ! printf '%s\n' "$r2" | grep -Fq '[2]:[0]:[48]:[02:42:0a:0a:0a:11]:[32]:[10.10.10.11]' || \
       ! printf '%s\n' "$r2" | grep -Fq '[3]:[0]:[32]:[10.255.0.11]' || \
       ! printf '%s\n' "$p12" | grep -Fq '4 packets transmitted, 4 packets received, 0% packet loss' || \
       ! printf '%s\n' "$p21" | grep -Fq '4 packets transmitted, 4 packets received, 0% packet loss' || \
       ! printf '%s\n' "$pg1" | grep -Fq '4 packets transmitted, 4 packets received, 0% packet loss' || \
       ! printf '%s\n' "$pg2" | grep -Fq '4 packets transmitted, 4 packets received, 0% packet loss' || \
       printf '%s\n%s\n' "$pg1" "$pg2" | grep -Fq 'DUP!'; then
        ok=0
    fi

    if [ "$ok" -eq 1 ]; then
        pass "Check 7: Clean down -> zero leftover veth-evpn-* links -> clean up -> EVPN routes, cross-fabric pings, and anycast gateway all verified (0 published ports)"
    else
        fail "Check 7: Clean reproducibility cycle failed"
    fi
}

main() {
    printf '=== FRR EVPN/VXLAN Fabric Lab Automated Verification ===\n'

    # Ensure fabric is up before running checks 1-6.
    local running_count
    running_count="$(docker ps --filter 'name=^evpn-(leaf1|leaf2|host1|host2)$' --format '{{.Names}}' | wc -l | tr -d ' ')"
    if [ "$running_count" -lt 4 ]; then
        printf '[info] Lab containers not all running; bringing fabric up...\n'
        run_make_or_fallback up
    fi

    check_bgp_evpn_sessions
    check_evpn_vni
    check_evpn_routes
    check_cross_fabric_pings
    check_anycast_gateway
    check_underlay_vxlan_usage
    check_reproducibility

    printf '=== Summary: %d passed, %d failed ===\n' "$PASS_COUNT" "$FAIL_COUNT"
    if [ "$FAIL_COUNT" -ne 0 ]; then
        exit 1
    fi
}

main "$@"
