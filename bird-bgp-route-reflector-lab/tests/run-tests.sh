#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

ROUTERS=(bird-rr1 bird-c1 bird-c2 bird-c3)
CLIENTS=(bird-c1 bird-c2 bird-c3)

RR_CLUSTER_ID="192.0.2.10"
CONVERGE_TIMEOUT=45

PASS_COUNT=0
FAIL_COUNT=0

pass() {
    PASS_COUNT=$((PASS_COUNT + 1))
    printf '  [PASS] %s\n' "$1"
}

fail() {
    FAIL_COUNT=$((FAIL_COUNT + 1))
    printf '  [FAIL] %s\n' "$1" >&2
}

section() {
    printf '\n========================================================================\n'
    printf '%s\n' "$1"
    printf '========================================================================\n'
}

birdc_cmd() {
    local container="$1"
    shift
    docker exec "$container" birdc "$@"
}

all_containers_running() {
    local c state
    for c in "${ROUTERS[@]}"; do
        state="$(docker inspect -f '{{.State.Running}}' "$c" 2>/dev/null || echo "false")"
        if [[ "$state" != "true" ]]; then
            return 1
        fi
    done
    return 0
}

sessions_and_routes_converged() {
    local out c

    # Check rr1 has 3 Established BGP sessions
    out="$(birdc_cmd bird-rr1 show protocols 2>/dev/null || true)"
    if [[ "$(awk '$2 == "BGP" && $4 == "up" && $6 == "Established" { n++ } END { print n + 0 }' <<<"$out")" -ne 3 ]]; then
        return 1
    fi

    # Check each client has 1 Established BGP session
    for c in "${CLIENTS[@]}"; do
        out="$(birdc_cmd "$c" show protocols 2>/dev/null || true)"
        if [[ "$(awk '$2 == "BGP" && $4 == "up" && $6 == "Established" { n++ } END { print n + 0 }' <<<"$out")" -ne 1 ]]; then
            return 1
        fi
    done

    # Check reflected routes have arrived at each client
    out="$(birdc_cmd bird-c1 show route 2>/dev/null || true)"
    grep -Eq '^198\.51\.100\.64/26[[:space:]]+unicast[[:space:]]+\[ibgp_rr1[[:space:]].*from 192\.0\.2\.10\]' <<<"$out" || return 1
    grep -Eq '^203\.0\.113\.0/26[[:space:]]+unicast[[:space:]]+\[ibgp_rr1[[:space:]].*from 192\.0\.2\.10\]' <<<"$out" || return 1

    out="$(birdc_cmd bird-c2 show route 2>/dev/null || true)"
    grep -Eq '^198\.51\.100\.0/26[[:space:]]+unicast[[:space:]]+\[ibgp_rr1[[:space:]].*from 192\.0\.2\.10\]' <<<"$out" || return 1
    grep -Eq '^203\.0\.113\.0/26[[:space:]]+unicast[[:space:]]+\[ibgp_rr1[[:space:]].*from 192\.0\.2\.10\]' <<<"$out" || return 1

    out="$(birdc_cmd bird-c3 show route 2>/dev/null || true)"
    grep -Eq '^198\.51\.100\.0/26[[:space:]]+unicast[[:space:]]+\[ibgp_rr1[[:space:]].*from 192\.0\.2\.10\]' <<<"$out" || return 1
    grep -Eq '^198\.51\.100\.64/26[[:space:]]+unicast[[:space:]]+\[ibgp_rr1[[:space:]].*from 192\.0\.2\.10\]' <<<"$out" || return 1

    # Check rr1 has received and filtered the blocked prefix from c3
    out="$(birdc_cmd bird-rr1 show route filtered 2>/dev/null || true)"
    grep -Eq '^203\.0\.113\.128/26[[:space:]]+unicast[[:space:]]+\[ibgp_c3[[:space:]]' <<<"$out" || return 1

    return 0
}

wait_for_convergence() {
    local start_ts now elapsed
    start_ts="$(date +%s)"
    printf 'Waiting up to %ds for BGP sessions to reach Established and routes to converge...\n' "$CONVERGE_TIMEOUT"
    while true; do
        if all_containers_running && sessions_and_routes_converged; then
            now="$(date +%s)"
            elapsed=$((now - start_ts))
            printf 'Converged in %ds.\n' "$elapsed"
            return 0
        fi
        now="$(date +%s)"
        elapsed=$((now - start_ts))
        if (( elapsed >= CONVERGE_TIMEOUT )); then
            printf 'WARNING: Convergence timed out after %ds; proceeding to assertions for diagnostics.\n' "$elapsed" >&2
            return 1
        fi
        sleep 1
    done
}

ensure_stack_up() {
    if ! all_containers_running; then
        printf 'Stack not fully running; invoking `make up`...\n'
        make up
    fi
    wait_for_convergence || true
}

# ------------------------------------------------------------------------------
# Check 1: Sessions
# ------------------------------------------------------------------------------
run_check_1_sessions() {
    local label="${1:-Check 1: BGP Sessions (Hub-and-Spoke Topology)}"
    section "$label"

    local out total_bgp est_bgp names expected_rr_names c

    # bird-rr1: exactly 3 BGP sessions (ibgp_c1, ibgp_c2, ibgp_c3), all Established
    out="$(birdc_cmd bird-rr1 show protocols)"
    printf -- '--- bird-rr1: birdc show protocols ---\n%s\n' "$out"

    total_bgp="$(awk '$2 == "BGP" { n++ } END { print n + 0 }' <<<"$out")"
    est_bgp="$(awk '$2 == "BGP" && $4 == "up" && $6 == "Established" { n++ } END { print n + 0 }' <<<"$out")"
    names="$(awk '$2 == "BGP" { print $1 }' <<<"$out" | sort | paste -sd ',' -)"
    expected_rr_names="ibgp_c1,ibgp_c2,ibgp_c3"

    if [[ "$total_bgp" -eq 3 && "$est_bgp" -eq 3 && "$names" == "$expected_rr_names" ]]; then
        pass "bird-rr1 has exactly 3 Established BGP sessions (${names})"
    else
        fail "bird-rr1 BGP session mismatch (total=${total_bgp}, established=${est_bgp}, names='${names}', expected='${expected_rr_names}')"
    fi

    # Clients: each has exactly 1 BGP session (ibgp_rr1), Established (proves no client-to-client sessions)
    for c in "${CLIENTS[@]}"; do
        out="$(birdc_cmd "$c" show protocols)"
        printf -- '--- %s: birdc show protocols ---\n%s\n' "$c" "$out"

        total_bgp="$(awk '$2 == "BGP" { n++ } END { print n + 0 }' <<<"$out")"
        est_bgp="$(awk '$2 == "BGP" && $4 == "up" && $6 == "Established" { n++ } END { print n + 0 }' <<<"$out")"
        names="$(awk '$2 == "BGP" { print $1 }' <<<"$out" | sort | paste -sd ',' -)"

        if [[ "$total_bgp" -eq 1 && "$est_bgp" -eq 1 && "$names" == "ibgp_rr1" ]]; then
            pass "${c} has exactly 1 Established BGP session (${names}; zero client-to-client sessions)"
        else
            fail "${c} BGP session mismatch (total=${total_bgp}, established=${est_bgp}, names='${names}', expected='ibgp_rr1')"
        fi
    done
}

# ------------------------------------------------------------------------------
# Check 2: Route exchange through the reflector
# ------------------------------------------------------------------------------
assert_reflected_route() {
    local client="$1"
    local prefix="$2"
    local origin_label="$3"
    local table_output="$4"
    local regex="^${prefix//./\\.}[[:space:]]+unicast[[:space:]]+\\[ibgp_rr1[[:space:]].*from ${RR_CLUSTER_ID//./\\.}\\]"

    if grep -Eq "$regex" <<<"$table_output"; then
        pass "${client} learned ${prefix} (from ${origin_label}) via ibgp_rr1 (from ${RR_CLUSTER_ID})"
    else
        fail "${client} is missing reflected route ${prefix} (from ${origin_label}) via ibgp_rr1 (from ${RR_CLUSTER_ID})"
    fi
}

run_check_2_route_exchange() {
    local label="${1:-Check 2: Route Exchange Through the Reflector}"
    section "$label"

    local c1_routes c2_routes c3_routes

    c1_routes="$(birdc_cmd bird-c1 show route)"
    printf -- '--- bird-c1: birdc show route ---\n%s\n' "$c1_routes"
    assert_reflected_route "bird-c1" "198.51.100.64/26" "c2" "$c1_routes"
    assert_reflected_route "bird-c1" "203.0.113.0/26" "c3" "$c1_routes"

    c2_routes="$(birdc_cmd bird-c2 show route)"
    printf -- '--- bird-c2: birdc show route ---\n%s\n' "$c2_routes"
    assert_reflected_route "bird-c2" "198.51.100.0/26" "c1" "$c2_routes"
    assert_reflected_route "bird-c2" "203.0.113.0/26" "c3" "$c2_routes"

    c3_routes="$(birdc_cmd bird-c3 show route)"
    printf -- '--- bird-c3: birdc show route ---\n%s\n' "$c3_routes"
    assert_reflected_route "bird-c3" "198.51.100.0/26" "c1" "$c3_routes"
    assert_reflected_route "bird-c3" "198.51.100.64/26" "c2" "$c3_routes"
}

# ------------------------------------------------------------------------------
# Check 3: Reflection attributes (ORIGINATOR_ID, CLUSTER_LIST, empty AS_PATH)
# ------------------------------------------------------------------------------
assert_reflection_attrs() {
    local client="$1"
    local prefix="$2"
    local expected_orig="$3"
    local out

    out="$(birdc_cmd "$client" show route all "$prefix")"
    printf -- '--- %s: birdc show route all %s ---\n%s\n' "$client" "$prefix" "$out"

    if grep -Eq "^[[:space:]]*BGP\\.originator_id:[[:space:]]*${expected_orig//./\\.}[[:space:]]*$" <<<"$out"; then
        pass "${client} ${prefix}: BGP.originator_id == ${expected_orig}"
    else
        fail "${client} ${prefix}: expected BGP.originator_id == ${expected_orig}"
    fi

    if grep -Eq "^[[:space:]]*BGP\\.cluster_list:[[:space:]]*(.*[[:space:]])?${RR_CLUSTER_ID//./\\.}([[:space:]].*)?$" <<<"$out"; then
        pass "${client} ${prefix}: BGP.cluster_list contains ${RR_CLUSTER_ID}"
    else
        fail "${client} ${prefix}: expected BGP.cluster_list to contain ${RR_CLUSTER_ID}"
    fi

    if grep -Eq '^[[:space:]]*BGP\.as_path:[[:space:]]*$' <<<"$out"; then
        pass "${client} ${prefix}: BGP.as_path is empty (iBGP reflection)"
    else
        fail "${client} ${prefix}: expected empty BGP.as_path"
    fi
}

run_check_3_reflection_attributes() {
    section "Check 3: RFC 4456 Reflection Attributes (ORIGINATOR_ID, CLUSTER_LIST, AS_PATH)"

    assert_reflection_attrs "bird-c1" "198.51.100.64/26" "192.0.2.12"
    assert_reflection_attrs "bird-c1" "203.0.113.0/26"   "192.0.2.13"

    assert_reflection_attrs "bird-c2" "198.51.100.0/26"  "192.0.2.11"
    assert_reflection_attrs "bird-c2" "203.0.113.0/26"   "192.0.2.13"

    assert_reflection_attrs "bird-c3" "198.51.100.0/26"  "192.0.2.11"
    assert_reflection_attrs "bird-c3" "198.51.100.64/26" "192.0.2.12"
}

# ------------------------------------------------------------------------------
# Check 4: Community preservation
# ------------------------------------------------------------------------------
run_check_4_community_preservation() {
    section "Check 4: BGP Community Preservation (65000:100 on c1's 198.51.100.0/26)"

    local client out comm_line
    for client in bird-c2 bird-c3; do
        out="$(birdc_cmd "$client" show route all 198.51.100.0/26)"
        comm_line="$(grep -E '^[[:space:]]*BGP\.community:' <<<"$out" || true)"
        printf -- '--- %s: 198.51.100.0/26 community line: %s ---\n' "$client" "${comm_line:-<none>}"

        if grep -Eq '^[[:space:]]*BGP\.community:.*\(65000,100\)' <<<"$out"; then
            pass "${client} preserves BGP community (65000,100) on reflected prefix 198.51.100.0/26"
        else
            fail "${client} missing BGP community (65000,100) on 198.51.100.0/26"
        fi
    done
}

# ------------------------------------------------------------------------------
# Check 5: Reflector policy (selective rejection of 203.0.113.128/26)
# ------------------------------------------------------------------------------
run_check_5_reflector_policy() {
    section "Check 5: Reflector Import Policy (Block 203.0.113.128/26, Allow 203.0.113.0/26)"

    local c3_routes c3_export rr1_routes rr1_filtered c1_routes c2_routes

    c3_routes="$(birdc_cmd bird-c3 show route)"
    c3_export="$(birdc_cmd bird-c3 show route export ibgp_rr1)"
    rr1_routes="$(birdc_cmd bird-rr1 show route)"
    rr1_filtered="$(birdc_cmd bird-rr1 show route filtered)"
    c1_routes="$(birdc_cmd bird-c1 show route)"
    c2_routes="$(birdc_cmd bird-c2 show route)"

    printf -- '--- bird-c3: birdc show route export ibgp_rr1 ---\n%s\n' "$c3_export"
    printf -- '--- bird-rr1: birdc show route ---\n%s\n' "$rr1_routes"
    printf -- '--- bird-rr1: birdc show route filtered ---\n%s\n' "$rr1_filtered"

    # 1. 203.0.113.128/26 IS present in bird-c3's own routing table
    if grep -Eq '^203\.0\.113\.128/26[[:space:]]' <<<"$c3_routes"; then
        pass "bird-c3 routing table contains originated prefix 203.0.113.128/26"
    else
        fail "bird-c3 routing table is missing originated prefix 203.0.113.128/26"
    fi

    # 2. 203.0.113.128/26 IS exported by bird-c3 to ibgp_rr1
    if grep -Eq '^203\.0\.113\.128/26[[:space:]]' <<<"$c3_export"; then
        pass "bird-c3 exports 203.0.113.128/26 to ibgp_rr1"
    else
        fail "bird-c3 is NOT exporting 203.0.113.128/26 to ibgp_rr1"
    fi

    # 3. 203.0.113.128/26 IS ABSENT from bird-rr1's accepted routing table
    if ! grep -Eq '^203\.0\.113\.128/26[[:space:]]' <<<"$rr1_routes"; then
        pass "bird-rr1 accepted routing table excludes blocked prefix 203.0.113.128/26"
    else
        fail "bird-rr1 accepted routing table unexpectedly contains 203.0.113.128/26"
    fi

    # 4. 203.0.113.128/26 IS PRESENT in bird-rr1's filtered table from ibgp_c3
    if grep -Eq '^203\.0\.113\.128/26[[:space:]]+unicast[[:space:]]+\[ibgp_c3[[:space:]]' <<<"$rr1_filtered"; then
        pass "bird-rr1 filtered table confirms 203.0.113.128/26 was received from ibgp_c3 and rejected by policy"
    else
        fail "bird-rr1 filtered table does not show 203.0.113.128/26 filtered from ibgp_c3"
    fi

    # 5. 203.0.113.128/26 IS ABSENT from bird-c1 and bird-c2
    if ! grep -Eq '^203\.0\.113\.128/26[[:space:]]' <<<"$c1_routes"; then
        pass "bird-c1 routing table excludes blocked prefix 203.0.113.128/26"
    else
        fail "bird-c1 routing table unexpectedly contains 203.0.113.128/26"
    fi

    if ! grep -Eq '^203\.0\.113\.128/26[[:space:]]' <<<"$c2_routes"; then
        pass "bird-c2 routing table excludes blocked prefix 203.0.113.128/26"
    else
        fail "bird-c2 routing table unexpectedly contains 203.0.113.128/26"
    fi

    # 6. 203.0.113.0/26 (c3's normal prefix) IS PRESENT in rr1, c1, and c2
    if grep -Eq '^203\.0\.113\.0/26[[:space:]]+unicast[[:space:]]+\[ibgp_c3[[:space:]]' <<<"$rr1_routes"; then
        pass "bird-rr1 accepted routing table contains c3's allowed prefix 203.0.113.0/26"
    else
        fail "bird-rr1 accepted routing table is missing c3's allowed prefix 203.0.113.0/26"
    fi

    if grep -Eq '^203\.0\.113\.0/26[[:space:]]+unicast[[:space:]]+\[ibgp_rr1[[:space:]].*from 192\.0\.2\.10\]' <<<"$c1_routes"; then
        pass "bird-c1 routing table contains c3's allowed prefix 203.0.113.0/26 (selective policy proven)"
    else
        fail "bird-c1 routing table is missing c3's allowed prefix 203.0.113.0/26"
    fi

    if grep -Eq '^203\.0\.113\.0/26[[:space:]]+unicast[[:space:]]+\[ibgp_rr1[[:space:]].*from 192\.0\.2\.10\]' <<<"$c2_routes"; then
        pass "bird-c2 routing table contains c3's allowed prefix 203.0.113.0/26 (selective policy proven)"
    else
        fail "bird-c2 routing table is missing c3's allowed prefix 203.0.113.0/26"
    fi
}

# ------------------------------------------------------------------------------
# Check 6: Clean teardown and reproducibility
# ------------------------------------------------------------------------------
run_check_6_clean_reproducibility() {
    section "Check 6: Clean Teardown and Reproducible Bring-Up"

    local remaining c

    printf 'Running `make clean`...\n'
    make clean

    remaining=""
    for c in "${ROUTERS[@]}"; do
        if docker ps -a --format '{{.Names}}' | grep -Fxq "$c"; then
            remaining="${remaining:+${remaining}, }${c}"
        fi
    done

    if [[ -z "$remaining" ]]; then
        pass "make clean removed all lab containers cleanly"
    else
        fail "make clean left containers behind: ${remaining}"
    fi

    printf 'Running `make up`...\n'
    make up

    if wait_for_convergence; then
        pass "stack rebuilt/started cleanly and BGP converged after make clean && make up"
    else
        fail "stack failed to converge within ${CONVERGE_TIMEOUT}s after make clean && make up"
    fi

    run_check_1_sessions "Check 6a: Re-verify Check 1 (Sessions) After Clean Rebuild"
    run_check_2_route_exchange "Check 6b: Re-verify Check 2 (Route Exchange) After Clean Rebuild"
}

main() {
    printf 'BIRD 2 BGP Route Reflector Lab — Automated Test Suite\n'
    printf 'Timestamp (UTC): %s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
    printf 'Repository:      %s\n' "$REPO_ROOT"

    ensure_stack_up

    run_check_1_sessions
    run_check_2_route_exchange
    run_check_3_reflection_attributes
    run_check_4_community_preservation
    run_check_5_reflector_policy
    run_check_6_clean_reproducibility

    section "Test Summary"
    printf 'Passed assertions: %d\n' "$PASS_COUNT"
    printf 'Failed assertions: %d\n' "$FAIL_COUNT"

    if (( FAIL_COUNT > 0 )); then
        printf 'RESULT: FAIL\n' >&2
        exit 1
    fi

    printf 'RESULT: PASS (all %d assertions passed)\n' "$PASS_COUNT"
}

main "$@"
