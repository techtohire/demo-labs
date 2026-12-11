#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

COMPOSE_CMD=(docker compose)
CONVERGENCE_TIMEOUT="${CONVERGENCE_TIMEOUT:-90}"
POLL_INTERVAL="${POLL_INTERVAL:-2}"

PASS_COUNT=0
FAIL_COUNT=0

# ---------------------------------------------------------------------------
# Output & assertion helpers
# ---------------------------------------------------------------------------

banner() {
    printf '\n========================================================================\n'
    printf '%s\n' "$1"
    printf '========================================================================\n'
}

section() {
    printf '\n--- %s ---\n' "$1"
}

evidence() {
    local label="$1"
    local content="$2"
    printf '  [evidence] %s:\n' "$label"
    if [[ -z "$content" ]]; then
        printf '    | <empty>\n'
    else
        while IFS= read -r line; do
            printf '    | %s\n' "$line"
        done <<< "$content"
    fi
}

pass() {
    PASS_COUNT=$((PASS_COUNT + 1))
    printf '[PASS] %s\n' "$1"
}

fail() {
    FAIL_COUNT=$((FAIL_COUNT + 1))
    printf '[FAIL] %s\n' "$1"
}

vtysh_cmd() {
    local router="$1"
    local cmd="$2"
    "${COMPOSE_CMD[@]}" exec -T "$router" vtysh -c "$cmd" 2>&1 | tr -d '\r'
}

ping6_cmd() {
    local router="$1"
    local src="$2"
    local dst="$3"
    "${COMPOSE_CMD[@]}" exec -T "$router" ping6 -c 3 -W 2 -I "$src" "$dst" 2>&1 | tr -d '\r'
}

# Extract a specific Link State Database section from `show ipv6 ospf6 database`
extract_lsdb_section() {
    local db_output="$1"
    local header_substr="$2"
    awk -v hdr="$header_substr" '
        index($0, hdr) > 0 { in_sec = 1; print; next }
        in_sec && /Link State Database/ { in_sec = 0 }
        in_sec { print }
    ' <<< "$db_output"
}

# Parse neighbor rows (Router-ID lines) from `show ipv6 ospf6 neighbor`
parse_neighbors() {
    local nbr_output="$1"
    awk '$1 ~ /^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$/ { print $1, $4 }' <<< "$nbr_output"
}

# Check whether a router has exact expected neighbor IDs all in Full state
router_neighbors_full() {
    local router="$1"
    shift
    local expected_ids=("$@")
    local nbr_out parsed actual_count actual_ids expected_sorted non_full

    if ! nbr_out="$(vtysh_cmd "$router" "show ipv6 ospf6 neighbor")"; then
        return 1
    fi

    parsed="$(parse_neighbors "$nbr_out")"
    if [[ -z "$parsed" ]]; then
        actual_count=0
        actual_ids=""
    else
        actual_count="$(wc -l <<< "$parsed" | tr -d ' ')"
        actual_ids="$(awk '{ print $1 }' <<< "$parsed" | sort)"
    fi

    expected_sorted="$(printf '%s\n' "${expected_ids[@]}" | sort)"
    non_full="$(awk '$2 !~ /^Full\// { print $1 ":" $2 }' <<< "$parsed")"

    [[ "$actual_count" -eq "${#expected_ids[@]}" ]] \
        && [[ "$actual_ids" == "$expected_sorted" ]] \
        && [[ -z "$non_full" ]]
}

# ---------------------------------------------------------------------------
# Bounded convergence wait helper
# ---------------------------------------------------------------------------

wait_for_convergence() {
    local context="${1:-initial}"
    local start_ts now elapsed
    start_ts="$(date +%s)"

    printf '\n[INFO] Waiting for OSPFv3 convergence (%s, timeout=%ss)...\n' \
        "$context" "$CONVERGENCE_TIMEOUT"

    while true; do
        now="$(date +%s)"
        elapsed=$((now - start_ts))

        if router_neighbors_full r1 192.0.2.2 \
            && router_neighbors_full r2 192.0.2.1 192.0.2.3 \
            && router_neighbors_full r3 192.0.2.2 192.0.2.4 \
            && router_neighbors_full r4 192.0.2.3; then

            # Also wait for SPF + inter-area/default/external LSA & route propagation
            local r1_rt r4_rt r1_ase
            r1_rt="$(vtysh_cmd r1 "show ipv6 ospf6 route" || true)"
            r4_rt="$(vtysh_cmd r4 "show ipv6 ospf6 route" || true)"
            r1_ase="$(vtysh_cmd r1 "show ipv6 ospf6 database as-external" || true)"

            if awk '$1 == "*N" && $2 == "IE" && $3 == "2001:db8:0:4::1/128" { found=1 } END { exit !found }' <<< "$r1_rt" \
                && awk '$1 == "*N" && $2 == "IE" && $3 == "::/0" { found=1 } END { exit !found }' <<< "$r4_rt" \
                && awk '$1 == "ASE" && $3 == "192.0.2.1" && $6 == "2001:db8:ee::/48" { found=1 } END { exit !found }' <<< "$r1_ase"; then
                printf '[INFO] OSPFv3 converged (%s) in %ss.\n' "$context" "$elapsed"
                return 0
            fi
        fi

        if [[ "$elapsed" -ge "$CONVERGENCE_TIMEOUT" ]]; then
            fail "Convergence wait ($context) timed out after ${CONVERGENCE_TIMEOUT}s"
            return 1
        fi

        sleep "$POLL_INTERVAL"
    done
}

# ---------------------------------------------------------------------------
# Check 1: Adjacencies
# ---------------------------------------------------------------------------

assert_router_adjacencies() {
    local phase="$1"
    local router="$2"
    local expected_count="$3"
    shift 3
    local expected_ids=("$@")

    local nbr_out parsed actual_count actual_ids expected_sorted non_full
    if ! nbr_out="$(vtysh_cmd "$router" "show ipv6 ospf6 neighbor")"; then
        fail "[$phase] $router: failed to execute 'show ipv6 ospf6 neighbor'"
        return
    fi

    evidence "$router: show ipv6 ospf6 neighbor" "$nbr_out"

    parsed="$(parse_neighbors "$nbr_out")"
    if [[ -z "$parsed" ]]; then
        actual_count=0
        actual_ids=""
    else
        actual_count="$(wc -l <<< "$parsed" | tr -d ' ')"
        actual_ids="$(awk '{ print $1 }' <<< "$parsed" | sort)"
    fi

    expected_sorted="$(printf '%s\n' "${expected_ids[@]}" | sort)"
    non_full="$(awk '$2 !~ /^Full\// { print $1 " (" $2 ")" }' <<< "$parsed")"

    if [[ "$actual_count" -ne "$expected_count" ]]; then
        fail "[$phase] $router: expected $expected_count neighbor(s), found $actual_count"
        return
    fi

    if [[ "$actual_ids" != "$expected_sorted" ]]; then
        fail "[$phase] $router: neighbor IDs mismatch (expected: $(tr '\n' ' ' <<< "$expected_sorted"), got: $(tr '\n' ' ' <<< "$actual_ids"))"
        return
    fi

    if [[ -n "$non_full" ]]; then
        fail "[$phase] $router: neighbor(s) not in Full state: $non_full"
        return
    fi

    pass "[$phase] $router: exact $expected_count neighbor(s) [${expected_ids[*]}] in Full state"
}

check_1_adjacencies() {
    local phase="${1:-initial}"
    banner "Check 1 ($phase): OSPFv3 Adjacencies (exact counts, router IDs, Full state)"
    assert_router_adjacencies "$phase" r1 1 192.0.2.2
    assert_router_adjacencies "$phase" r2 2 192.0.2.1 192.0.2.3
    assert_router_adjacencies "$phase" r3 2 192.0.2.2 192.0.2.4
    assert_router_adjacencies "$phase" r4 1 192.0.2.3
}

# ---------------------------------------------------------------------------
# Check 2: Backbone LSDB (r1)
# ---------------------------------------------------------------------------

check_2_database() {
    local phase="${1:-initial}"
    banner "Check 2 ($phase): Backbone OSPFv3 Link-State Database on r1"

    local db_out area0_sec as_sec iap_detail ase_detail
    if ! db_out="$(vtysh_cmd r1 "show ipv6 ospf6 database")"; then
        fail "[$phase] r1: failed to query 'show ipv6 ospf6 database'"
        return
    fi

    area0_sec="$(extract_lsdb_section "$db_out" "Area Scoped Link State Database (Area 0.0.0.0)")"
    as_sec="$(extract_lsdb_section "$db_out" "AS Scoped Link State Database")"
    iap_detail="$(vtysh_cmd r1 "show ipv6 ospf6 database inter-prefix" || true)"
    ase_detail="$(vtysh_cmd r1 "show ipv6 ospf6 database as-external detail" || true)"

    evidence "r1: Area 0.0.0.0 LSDB" "$area0_sec"
    evidence "r1: AS-External LSDB (detail)" "$ase_detail"

    # 2a. Area 0.0.0.0 Router LSAs for 192.0.2.1 and 192.0.2.2
    local rid
    for rid in 192.0.2.1 192.0.2.2; do
        if awk -v r="$rid" '$1 == "Rtr" && $3 == r { found=1 } END { exit !found }' <<< "$area0_sec"; then
            pass "[$phase] r1 LSDB: Area 0.0.0.0 Router LSA (Rtr) present for $rid"
        else
            fail "[$phase] r1 LSDB: Area 0.0.0.0 Router LSA (Rtr) MISSING for $rid"
        fi
    done

    # 2b. Inter-Area Prefix LSAs (IAP) originated by ABR 192.0.2.2 for r3 and r4 loopbacks
    local pfx
    for pfx in 2001:db8:0:3::1/128 2001:db8:0:4::1/128; do
        if awk -v p="$pfx" '$1 == "IAP" && $3 == "192.0.2.2" && $6 == p { found=1 } END { exit !found }' <<< "$area0_sec" \
            && awk -v p="$pfx" '$1 == "IAP" && $3 == "192.0.2.2" && $6 == p { found=1 } END { exit !found }' <<< "$iap_detail"; then
            pass "[$phase] r1 LSDB: Area 0.0.0.0 Inter-Area Prefix LSA (IAP) from ABR 192.0.2.2 present for $pfx"
        else
            fail "[$phase] r1 LSDB: Area 0.0.0.0 Inter-Area Prefix LSA (IAP) from ABR 192.0.2.2 MISSING for $pfx"
        fi
    done

    # 2c. AS-External LSA (ASE) originated by 192.0.2.1 for 2001:db8:ee::/48
    if awk '$1 == "ASE" && $3 == "192.0.2.1" && $6 == "2001:db8:ee::/48" { found=1 } END { exit !found }' <<< "$as_sec" \
        && grep -q 'Advertising Router: 192\.0\.2\.1' <<< "$ase_detail" \
        && grep -q 'Prefix: 2001:db8:ee::/48' <<< "$ase_detail"; then
        pass "[$phase] r1 LSDB: AS-External LSA (ASE) from 192.0.2.1 present for 2001:db8:ee::/48"
    else
        fail "[$phase] r1 LSDB: AS-External LSA (ASE) from 192.0.2.1 MISSING for 2001:db8:ee::/48"
    fi
}

# ---------------------------------------------------------------------------
# Check 3: Route Exchange & Bidirectional End-to-End ping6
# ---------------------------------------------------------------------------

assert_ospf6_route() {
    local phase="$1"
    local router="$2"
    local route_out="$3"
    local rtype="$4"
    local prefix="$5"

    if awk -v t="$rtype" -v p="$prefix" '$1 == "*N" && $2 == t && $3 == p { found=1 } END { exit !found }' <<< "$route_out"; then
        pass "[$phase] $router route: OSPFv3 best route (*N $rtype) present for $prefix"
    else
        fail "[$phase] $router route: OSPFv3 best route (*N $rtype) MISSING for $prefix"
    fi
}

assert_ping6() {
    local phase="$1"
    local router="$2"
    local src="$3"
    local dst="$4"
    local desc="$5"

    local out rc=0
    out="$(ping6_cmd "$router" "$src" "$dst")" || rc=$?
    evidence "$desc (ping6 -c 3 -I $src $dst on $router)" "$out"

    if [[ "$rc" -eq 0 ]] && grep -q '0% packet loss' <<< "$out"; then
        pass "[$phase] $desc succeeded (0% packet loss)"
    else
        fail "[$phase] $desc FAILED (exit=$rc)"
    fi
}

check_3_route_exchange() {
    local phase="${1:-initial}"
    banner "Check 3 ($phase): OSPFv3 Route Exchange & End-to-End Loopback ping6"

    local r1_rt r2_rt r3_rt r4_rt
    r1_rt="$(vtysh_cmd r1 "show ipv6 ospf6 route" || true)"
    r2_rt="$(vtysh_cmd r2 "show ipv6 ospf6 route" || true)"
    r3_rt="$(vtysh_cmd r3 "show ipv6 ospf6 route" || true)"
    r4_rt="$(vtysh_cmd r4 "show ipv6 ospf6 route" || true)"

    section "r1 OSPFv3 routing table"
    evidence "r1: show ipv6 ospf6 route" "$r1_rt"
    assert_ospf6_route "$phase" r1 "$r1_rt" IA 2001:db8:0:1::1/128
    assert_ospf6_route "$phase" r1 "$r1_rt" IA 2001:db8:0:2::1/128
    assert_ospf6_route "$phase" r1 "$r1_rt" IE 2001:db8:0:3::1/128
    assert_ospf6_route "$phase" r1 "$r1_rt" IE 2001:db8:0:4::1/128

    section "r2 (ABR) OSPFv3 routing table"
    evidence "r2: show ipv6 ospf6 route" "$r2_rt"
    assert_ospf6_route "$phase" r2 "$r2_rt" IA 2001:db8:0:1::1/128
    assert_ospf6_route "$phase" r2 "$r2_rt" IA 2001:db8:0:2::1/128
    assert_ospf6_route "$phase" r2 "$r2_rt" IA 2001:db8:0:3::1/128
    assert_ospf6_route "$phase" r2 "$r2_rt" IA 2001:db8:0:4::1/128

    section "r3 (stub) OSPFv3 routing table"
    evidence "r3: show ipv6 ospf6 route" "$r3_rt"
    assert_ospf6_route "$phase" r3 "$r3_rt" IA 2001:db8:0:3::1/128
    assert_ospf6_route "$phase" r3 "$r3_rt" IA 2001:db8:0:4::1/128
    assert_ospf6_route "$phase" r3 "$r3_rt" IE ::/0

    section "r4 (stub) OSPFv3 routing table"
    evidence "r4: show ipv6 ospf6 route" "$r4_rt"
    assert_ospf6_route "$phase" r4 "$r4_rt" IA 2001:db8:0:3::1/128
    assert_ospf6_route "$phase" r4 "$r4_rt" IA 2001:db8:0:4::1/128
    assert_ospf6_route "$phase" r4 "$r4_rt" IE ::/0

    section "Bidirectional loopback-to-loopback ping6 (r1 <-> r4)"
    assert_ping6 "$phase" r1 2001:db8:0:1::1 2001:db8:0:4::1 "ping6 r1 loopback -> r4 loopback"
    assert_ping6 "$phase" r4 2001:db8:0:4::1 2001:db8:0:1::1 "ping6 r4 loopback -> r1 loopback"
}

# ---------------------------------------------------------------------------
# Check 4: Stub-Area Proof (Centerpiece)
# ---------------------------------------------------------------------------

check_4_stub_area_proof() {
    banner "Check 4: Stub-Area Proof (Area 0.0.0.1 Totally Stubby Isolation + Reachability)"

    local router
    for router in r3 r4; do
        section "Stub-internal router $router: LSDB & default-route verification"

        local db_full db_ase db_iap db_iap_detail ospf6_rt rib_default
        db_full="$(vtysh_cmd "$router" "show ipv6 ospf6 database" || true)"
        db_ase="$(vtysh_cmd "$router" "show ipv6 ospf6 database as-external" || true)"
        db_iap="$(vtysh_cmd "$router" "show ipv6 ospf6 database inter-prefix" || true)"
        db_iap_detail="$(vtysh_cmd "$router" "show ipv6 ospf6 database inter-prefix detail" || true)"
        ospf6_rt="$(vtysh_cmd "$router" "show ipv6 ospf6 route" || true)"
        rib_default="$(vtysh_cmd "$router" "show ipv6 route ::/0" || true)"

        evidence "$router: show ipv6 ospf6 database as-external" "$db_ase"
        evidence "$router: show ipv6 ospf6 database inter-prefix" "$db_iap"
        evidence "$router: show ipv6 ospf6 database inter-prefix detail" "$db_iap_detail"
        evidence "$router: show ipv6 route ::/0" "$rib_default"

        # 4a-1: Zero AS-External LSAs and 2001:db8:ee::/48 absent
        local ase_count_cmd ase_count_full
        ase_count_cmd="$(awk '$1 == "ASE" { c++ } END { print c + 0 }' <<< "$db_ase")"
        ase_count_full="$(awk '$1 == "ASE" { c++ } END { print c + 0 }' <<< "$db_full")"
        if [[ "$ase_count_cmd" -eq 0 ]] && [[ "$ase_count_full" -eq 0 ]] \
            && ! grep -q '2001:db8:ee::/48' <<< "$db_full" \
            && ! grep -q '2001:db8:ee::/48' <<< "$db_ase"; then
            pass "$router stub LSDB: ZERO AS-External LSAs (ASE count=0; 2001:db8:ee::/48 absent)"
        else
            fail "$router stub LSDB: unexpected AS-External LSA(s) found (cmd=$ase_count_cmd, full=$ase_count_full)"
        fi

        # 4a-2: Exactly ONE Inter-Area Prefix LSA: ::/0 originated by ABR 192.0.2.2
        local iap_count_cmd iap_count_full iap_adv iap_pfx
        iap_count_cmd="$(awk '$1 == "IAP" { c++ } END { print c + 0 }' <<< "$db_iap")"
        iap_count_full="$(awk '$1 == "IAP" { c++ } END { print c + 0 }' <<< "$db_full")"
        iap_adv="$(awk '$1 == "IAP" { print $3; exit }' <<< "$db_iap")"
        iap_pfx="$(awk '$1 == "IAP" { print $6; exit }' <<< "$db_iap")"

        if [[ "$iap_count_cmd" -eq 1 ]] && [[ "$iap_count_full" -eq 1 ]] \
            && [[ "$iap_adv" == "192.0.2.2" ]] && [[ "$iap_pfx" == "::/0" ]]; then
            pass "$router stub LSDB: exact IAP count == 1, AdvRouter == 192.0.2.2, Prefix == ::/0"
        else
            fail "$router stub LSDB: expected exactly 1 IAP (::/0 from 192.0.2.2), got count=$iap_count_cmd/$iap_count_full adv=$iap_adv pfx=$iap_pfx"
        fi

        # 4a-3: Explicitly assert backbone loopbacks are NOT present as IAP LSAs (or anywhere in LSDB)
        local bb_pfx
        for bb_pfx in 2001:db8:0:1::1/128 2001:db8:0:2::1/128; do
            if ! grep -Fq "$bb_pfx" <<< "$db_iap" && ! grep -Fq "$bb_pfx" <<< "$db_full"; then
                pass "$router stub LSDB: backbone prefix $bb_pfx is ABSENT from stub LSDB/IAP"
            else
                fail "$router stub LSDB: backbone prefix $bb_pfx leaked into stub LSDB/IAP"
            fi
        done

        # 4b-1: show ipv6 ospf6 route contains ::/0 learned via OSPFv3 (IE) via eth0
        if awk '$1 == "*N" && $2 == "IE" && $3 == "::/0" && $5 == "eth0" { found=1 } END { exit !found }' <<< "$ospf6_rt"; then
            pass "$router ospf6 route: ::/0 learned as Inter-Area (*N IE) via eth0 toward ABR r2"
        else
            fail "$router ospf6 route: ::/0 (*N IE via eth0) NOT found"
        fi

        # 4b-2: show ipv6 route ::/0 confirms learned via ospf6 (best) with link-local next-hop via eth0
        if grep -q 'Known via "ospf6".*best' <<< "$rib_default" \
            && grep -Eq '^\s+\* fe80::[0-9a-f:]+, via eth0' <<< "$rib_default" \
            && ! grep -qiE 'Known via "(static|kernel|connected)"' <<< "$rib_default"; then
            pass "$router RIB: ::/0 installed via \"ospf6\" (best) with link-local next-hop via eth0"
        else
            fail "$router RIB: ::/0 is NOT an ospf6 best route via eth0"
        fi
    done

    # 4c: End-to-end ping6 from backbone r1 to BOTH stub-internal loopbacks (r3 and r4)
    section "Backbone-to-stub reachability (restricted, not partitioned)"
    assert_ping6 "stub-proof" r1 2001:db8:0:1::1 2001:db8:0:3::1 "ping6 r1 loopback -> stub r3 loopback"
    assert_ping6 "stub-proof" r1 2001:db8:0:1::1 2001:db8:0:4::1 "ping6 r1 loopback -> stub r4 loopback"
}

# ---------------------------------------------------------------------------
# Check 5: Area Configuration Consistency (via live vtysh running-config)
# ---------------------------------------------------------------------------

check_5_area_config_consistency() {
    banner "Check 5: Area Configuration Consistency (via live vtysh show running-config)"

    local r1_cfg r2_cfg r3_cfg r4_cfg
    local r1_ospf r2_ospf r3_ospf r4_ospf

    r1_cfg="$(vtysh_cmd r1 "show running-config" || true)"
    r2_cfg="$(vtysh_cmd r2 "show running-config" || true)"
    r3_cfg="$(vtysh_cmd r3 "show running-config" || true)"
    r4_cfg="$(vtysh_cmd r4 "show running-config" || true)"

    r1_ospf="$(awk '/^router ospf6$/,/^exit$/' <<< "$r1_cfg")"
    r2_ospf="$(awk '/^router ospf6$/,/^exit$/' <<< "$r2_cfg")"
    r3_ospf="$(awk '/^router ospf6$/,/^exit$/' <<< "$r3_cfg")"
    r4_ospf="$(awk '/^router ospf6$/,/^exit$/' <<< "$r4_cfg")"

    evidence "r1: running-config (router ospf6)" "$r1_ospf"
    evidence "r2: running-config (router ospf6)" "$r2_ospf"
    evidence "r3: running-config (router ospf6)" "$r3_ospf"
    evidence "r4: running-config (router ospf6)" "$r4_ospf"

    # Backbone router r1: NO area 0.0.0.0 stub (and no stub at all)
    if [[ -n "$r1_ospf" ]] && ! grep -q 'area 0\.0\.0\.0 stub' <<< "$r1_cfg" && ! grep -q 'stub' <<< "$r1_ospf"; then
        pass "r1 running-config: NO 'area 0.0.0.0 stub' setting (pure backbone router)"
    else
        fail "r1 running-config: unexpected stub configuration or missing router ospf6 block"
    fi

    # ABR r2: HAS 'area 0.0.0.1 stub no-summary' AND NO 'area 0.0.0.0 stub'
    if grep -qE '^ area 0\.0\.0\.1 stub no-summary$' <<< "$r2_ospf"; then
        pass "r2 running-config: 'area 0.0.0.1 stub no-summary' present on ABR"
    else
        fail "r2 running-config: 'area 0.0.0.1 stub no-summary' MISSING on ABR"
    fi

    if ! grep -q 'area 0\.0\.0\.0 stub' <<< "$r2_cfg"; then
        pass "r2 running-config: NO 'area 0.0.0.0 stub' setting on backbone side"
    else
        fail "r2 running-config: unexpected 'area 0.0.0.0 stub' found on ABR"
    fi

    # Stub-internal routers r3 and r4: HAS 'area 0.0.0.1 stub' AND NO 'area 0.0.0.0 stub'
    local r cfg ospf
    for r in r3 r4; do
        if [[ "$r" == "r3" ]]; then
            cfg="$r3_cfg"; ospf="$r3_ospf"
        else
            cfg="$r4_cfg"; ospf="$r4_ospf"
        fi

        if grep -qE '^ area 0\.0\.0\.1 stub$' <<< "$ospf" && ! grep -q 'area 0\.0\.0\.0 stub' <<< "$cfg"; then
            pass "$r running-config: 'area 0.0.0.1 stub' present (and no area 0.0.0.0 stub)"
        else
            fail "$r running-config: expected 'area 0.0.0.1 stub' without area 0.0.0.0 stub"
        fi
    done
}

# ---------------------------------------------------------------------------
# Check 6: Clean Teardown and Reproducibility
# ---------------------------------------------------------------------------

check_6_clean_reproducibility() {
    banner "Check 6: Clean Teardown and Reproducibility (make clean -> make up -> re-verify 1-3)"

    section "Running 'make clean'"
    local clean_out clean_rc=0
    clean_out="$(make clean 2>&1 | tr -d '\r')" || clean_rc=$?
    evidence "make clean output" "$clean_out"

    local remaining
    remaining="$("${COMPOSE_CMD[@]}" ps -q 2>/dev/null || true)"
    if [[ "$clean_rc" -eq 0 ]] && [[ -z "$remaining" ]]; then
        pass "make clean exited 0 and removed all lab containers"
    else
        fail "make clean failed (exit=$clean_rc, remaining containers='$remaining')"
        return
    fi

    section "Running 'make up'"
    local up_out up_rc=0
    up_out="$(make up 2>&1 | tr -d '\r')" || up_rc=$?
    evidence "make up output" "$up_out"

    if [[ "$up_rc" -eq 0 ]]; then
        pass "make up exited 0"
    else
        fail "make up failed (exit=$up_rc)"
        return
    fi

    if wait_for_convergence "post-clean"; then
        pass "post-clean OSPFv3 convergence achieved within ${CONVERGENCE_TIMEOUT}s"
    else
        return
    fi

    # Re-run Checks 1, 2, and 3 after fresh recreation
    check_1_adjacencies "post-clean"
    check_2_database "post-clean"
    check_3_route_exchange "post-clean"
}

# ---------------------------------------------------------------------------
# Main execution
# ---------------------------------------------------------------------------

main() {
    banner "FRR OSPFv3 Multi-Area Stub Lab — Automated Verification Suite"
    printf 'Workspace : %s\n' "$REPO_ROOT"
    printf 'Timestamp : %s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')"

    # Ensure containers are running before waiting for convergence
    local running_svcs
    running_svcs="$("${COMPOSE_CMD[@]}" ps --status running --services 2>/dev/null | sort || true)"
    if [[ "$running_svcs" != "$(printf 'r1\nr2\nr3\nr4')" ]]; then
        printf '[INFO] Lab is not fully running; starting via make up...\n'
        make up 2>&1 | tr -d '\r'
    fi

    wait_for_convergence "initial"

    check_1_adjacencies "initial"
    check_2_database "initial"
    check_3_route_exchange "initial"
    check_4_stub_area_proof
    check_5_area_config_consistency
    check_6_clean_reproducibility

    banner "Test Suite Summary"
    printf 'Total assertions passed : %d\n' "$PASS_COUNT"
    printf 'Total assertions failed : %d\n' "$FAIL_COUNT"

    if [[ "$FAIL_COUNT" -gt 0 ]]; then
        printf 'OVERALL RESULT: FAIL (%d failure(s))\n' "$FAIL_COUNT"
        exit 1
    fi

    printf 'OVERALL RESULT: PASS (all %d assertions passed)\n' "$PASS_COUNT"
}

main "$@"
