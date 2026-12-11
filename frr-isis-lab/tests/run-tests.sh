#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

ROUTERS=(r1 r2 r3 r4)
CONVERGENCE_TIMEOUT=90
FAILOVER_TIMEOUT=30
RESTORE_TIMEOUT=60

LINK_R1_IFACE=""
LINK_R2_IFACE=""
LINK_DOWN_ACTIVE=0

PASS_COUNT=0
FAIL_COUNT=0

log_section() {
  echo ""
  echo "========================================================================"
  echo "$1"
  echo "========================================================================"
}

pass() {
  echo "[PASS] $1"
  PASS_COUNT=$((PASS_COUNT + 1))
}

fail() {
  echo "[FAIL] $1" >&2
  FAIL_COUNT=$((FAIL_COUNT + 1))
  exit 1
}

now_sec() {
  date +%s.%N
}

elapsed_sec() {
  python3 -c "print(f'{float($2) - float($1):.3f}')"
}

cleanup_on_exit() {
  local rc=$?
  if [ "$LINK_DOWN_ACTIVE" -eq 1 ]; then
    echo "[CLEANUP] Restoring link_r1_r2 interfaces after unexpected exit..." >&2
    [ -n "$LINK_R1_IFACE" ] && docker exec r1 ip link set "$LINK_R1_IFACE" up >/dev/null 2>&1 || true
    [ -n "$LINK_R2_IFACE" ] && docker exec r2 ip link set "$LINK_R2_IFACE" up >/dev/null 2>&1 || true
  fi
  if [ "$rc" -ne 0 ]; then
    echo ""
    echo "TEST SUITE FAILED (exit code $rc; passed checks: $PASS_COUNT)" >&2
  fi
}
trap cleanup_on_exit EXIT

run_make_target() {
  local target="$1"
  if command -v make >/dev/null 2>&1; then
    make "$target"
  else
    echo "[INFO] 'make' not installed on host; running equivalent Makefile recipe for '$target'"
    case "$target" in
      clean) docker compose down --remove-orphans --volumes ;;
      up)    docker compose up -d ;;
      down)  docker compose down ;;
      *)     fail "Unknown make target fallback: $target" ;;
    esac
  fi
}

resolve_iface_by_ip() {
  local router="$1"
  local ip_addr="$2"
  docker exec "$router" ip -o -4 addr show 2>/dev/null \
    | awk -v ip="$ip_addr" '$4 ~ ("^" ip "/") {print $2; exit}'
}

get_r3_nexthop_to_r2() {
  docker exec r3 ip route show 10.255.0.2 2>/dev/null \
    | awk '{for(i=1;i<=NF;i++) if($i=="via") {print $(i+1); exit}}'
}

get_r3_metric_to_r2() {
  docker exec r3 vtysh -c "show ip route 10.255.0.2/32" 2>/dev/null \
    | awk '/Known via "isis"/ {for(i=1;i<=NF;i++) if($i=="metric") {gsub(/,/, "", $(i+1)); print $(i+1); exit}}'
}

check_neighbor_up() {
  local router="$1"
  local peer="$2"
  local iface="$3"
  local level="$4"
  local out
  out="$(docker exec "$router" vtysh -c "show isis neighbor" 2>/dev/null || true)"
  awk -v p="$peer" -v i="$iface" -v l="$level" '
    $1 == p && $2 == i && $3 == l && $4 == "Up" { found = 1 }
    END { exit(found ? 0 : 1) }
  ' <<<"$out"
}

check_neighbor_absent_or_down() {
  local router="$1"
  local peer="$2"
  local out
  out="$(docker exec "$router" vtysh -c "show isis neighbor" 2>/dev/null || true)"
  if awk -v p="$peer" '$1 == p && $4 == "Up" { found = 1 } END { exit(found ? 0 : 1) }' <<<"$out"; then
    return 1
  fi
  return 0
}

ensure_interfaces_up() {
  for r in "${ROUTERS[@]}"; do
    for iface in eth0 eth1; do
      docker exec "$r" ip link set "$iface" up >/dev/null 2>&1 || true
    done
  done
}

wait_for_convergence() {
  local timeout="$1"
  local start_ts now_ts elapsed
  start_ts="$(date +%s)"
  echo "[INFO] Waiting up to ${timeout}s for all 4 routers to converge..."

  while true; do
    local ready=1
    for r in "${ROUTERS[@]}"; do
      if ! docker inspect -f '{{.State.Running}}' "$r" 2>/dev/null | grep -qx "true"; then
        ready=0
        break
      fi
      local route_out
      route_out="$(docker exec "$r" vtysh -c "show ip route isis" 2>/dev/null || true)"
      local cnt
      cnt="$(grep -cE 'I>\* 10\.255\.0\.[1-4]/32' <<<"$route_out" || true)"
      if [ "$cnt" -lt 3 ]; then
        ready=0
        break
      fi
    done

    if [ "$ready" -eq 1 ]; then
      if check_neighbor_up r1 r2 eth0 2 \
        && check_neighbor_up r1 r3 eth1 2 \
        && check_neighbor_up r2 r1 eth0 2 \
        && check_neighbor_up r2 r4 eth1 2 \
        && check_neighbor_up r3 r1 eth0 2 \
        && check_neighbor_up r3 r4 eth1 3 \
        && check_neighbor_up r4 r2 eth0 2 \
        && check_neighbor_up r4 r3 eth1 3; then
        local nh metric
        nh="$(get_r3_nexthop_to_r2)"
        metric="$(get_r3_metric_to_r2)"
        if [ "$nh" = "10.10.13.11" ] && [ "$metric" = "20" ]; then
          now_ts="$(date +%s)"
          elapsed=$((now_ts - start_ts))
          echo "[INFO] Fabric converged cleanly in ${elapsed}s (r3 -> 10.255.0.2/32 via ${nh}, metric ${metric})."
          return 0
        fi
      fi
    fi

    now_ts="$(date +%s)"
    if [ $((now_ts - start_ts)) -ge "$timeout" ]; then
      fail "Timed out after ${timeout}s waiting for initial IS-IS fabric convergence"
    fi
    sleep 1
  done
}

assert_interface_mappings() {
  local label="$1"
  echo "--- Runtime interface IPv4 mappings (${label}) ---"
  for r in "${ROUTERS[@]}"; do
    echo "[$r]"
    docker exec "$r" ip -o -4 addr show
  done

  [ "$(resolve_iface_by_ip r1 10.255.0.1)" = "lo" ]   || fail "r1 lo missing 10.255.0.1/32"
  [ "$(resolve_iface_by_ip r1 10.10.12.11)" = "eth0" ] || fail "r1 eth0 does not map to 10.10.12.11/28"
  [ "$(resolve_iface_by_ip r1 10.10.13.11)" = "eth1" ] || fail "r1 eth1 does not map to 10.10.13.11/28"

  [ "$(resolve_iface_by_ip r2 10.255.0.2)" = "lo" ]   || fail "r2 lo missing 10.255.0.2/32"
  [ "$(resolve_iface_by_ip r2 10.10.12.12)" = "eth0" ] || fail "r2 eth0 does not map to 10.10.12.12/28"
  [ "$(resolve_iface_by_ip r2 10.10.24.12)" = "eth1" ] || fail "r2 eth1 does not map to 10.10.24.12/28"

  [ "$(resolve_iface_by_ip r3 10.255.0.3)" = "lo" ]   || fail "r3 lo missing 10.255.0.3/32"
  [ "$(resolve_iface_by_ip r3 10.10.13.13)" = "eth0" ] || fail "r3 eth0 does not map to 10.10.13.13/28"
  [ "$(resolve_iface_by_ip r3 10.10.34.13)" = "eth1" ] || fail "r3 eth1 does not map to 10.10.34.13/28"

  [ "$(resolve_iface_by_ip r4 10.255.0.4)" = "lo" ]   || fail "r4 lo missing 10.255.0.4/32"
  [ "$(resolve_iface_by_ip r4 10.10.24.14)" = "eth0" ] || fail "r4 eth0 does not map to 10.10.24.14/28"
  [ "$(resolve_iface_by_ip r4 10.10.34.14)" = "eth1" ] || fail "r4 eth1 does not map to 10.10.34.14/28"
}

run_check_1() {
  local prefix="${1:-Check 1}"
  log_section "${prefix}: IS-IS Adjacencies (L1 & L2) and Interface Mapping"

  assert_interface_mappings "$prefix"

  for r in "${ROUTERS[@]}"; do
    echo "--- ${r}: show isis neighbor ---"
    docker exec "$r" vtysh -c "show isis neighbor"
  done

  check_neighbor_up r1 r2 eth0 2 || fail "${prefix}: r1 missing L2 Up adjacency to r2 on eth0"
  check_neighbor_up r1 r3 eth1 2 || fail "${prefix}: r1 missing L2 Up adjacency to r3 on eth1"

  check_neighbor_up r2 r1 eth0 2 || fail "${prefix}: r2 missing L2 Up adjacency to r1 on eth0"
  check_neighbor_up r2 r4 eth1 2 || fail "${prefix}: r2 missing L2 Up adjacency to r4 on eth1"

  check_neighbor_up r3 r1 eth0 2 || fail "${prefix}: r3 missing L2 Up adjacency to r1 on eth0"
  check_neighbor_up r3 r4 eth1 3 || fail "${prefix}: r3 missing L1+L2 (L=3) Up adjacency to r4 on eth1"

  check_neighbor_up r4 r2 eth0 2 || fail "${prefix}: r4 missing L2 Up adjacency to r2 on eth0"
  check_neighbor_up r4 r3 eth1 3 || fail "${prefix}: r4 missing L1+L2 (L=3) Up adjacency to r3 on eth1"

  pass "${prefix}: All expected L1 and L2 IS-IS adjacencies are Up across r1, r2, r3, r4"
}

run_check_2() {
  local prefix="${1:-Check 2}"
  log_section "${prefix}: IS-IS Link-State Database (LSDB)"

  local db_r1 db_r3 l1_r3 l2_r3
  echo "--- r1: show isis database ---"
  db_r1="$(docker exec r1 vtysh -c "show isis database")"
  echo "$db_r1"

  for lsp in r1.00-00 r2.00-00 r3.00-00 r4.00-00; do
    grep -q "^${lsp}[[:space:]]" <<<"$db_r1" || fail "${prefix}: r1 L2 LSDB missing ${lsp}"
  done
  grep -qE '^[[:space:]]*4 LSPs' <<<"$db_r1" || fail "${prefix}: r1 L2 LSDB does not report 4 LSPs"

  echo "--- r3: show isis database ---"
  db_r3="$(docker exec r3 vtysh -c "show isis database")"
  echo "$db_r3"

  l1_r3="$(awk '/IS-IS Level-1 link-state database:/,/IS-IS Level-2 link-state database:/' <<<"$db_r3")"
  l2_r3="$(awk '/IS-IS Level-2 link-state database:/,0' <<<"$db_r3")"

  grep -q "^r3\.00-00[[:space:]]" <<<"$l1_r3" || fail "${prefix}: r3 L1 LSDB missing r3.00-00"
  grep -q "^r4\.00-00[[:space:]]" <<<"$l1_r3" || fail "${prefix}: r3 L1 LSDB missing r4.00-00"
  grep -qE '^[[:space:]]*2 LSPs' <<<"$l1_r3"  || fail "${prefix}: r3 L1 LSDB does not report 2 LSPs"
  if grep -qE '^(r1|r2)\.00-00[[:space:]]' <<<"$l1_r3"; then
    fail "${prefix}: r3 L1 LSDB unexpectedly contains Area 0000 backbone router LSP"
  fi

  for lsp in r1.00-00 r2.00-00 r3.00-00 r4.00-00; do
    grep -q "^${lsp}[[:space:]]" <<<"$l2_r3" || fail "${prefix}: r3 L2 LSDB missing ${lsp}"
  done
  grep -qE '^[[:space:]]*4 LSPs' <<<"$l2_r3" || fail "${prefix}: r3 L2 LSDB does not report 4 LSPs"

  pass "${prefix}: Backbone L2 LSDB has all 4 router LSPs and Area 0001 L1 LSDB contains r3 and r4 only"
}

run_check_3() {
  local prefix="${1:-Check 3}"
  log_section "${prefix}: IS-IS Route Exchange and End-to-End Loopback Reachability"

  declare -A LOOPBACKS=(
    [r1]="10.255.0.1/32"
    [r2]="10.255.0.2/32"
    [r3]="10.255.0.3/32"
    [r4]="10.255.0.4/32"
  )

  for r in "${ROUTERS[@]}"; do
    echo "--- ${r}: show ip route isis ---"
    local ip_routes isis_routes
    ip_routes="$(docker exec "$r" vtysh -c "show ip route isis")"
    echo "$ip_routes"

    echo "--- ${r}: show isis route ---"
    isis_routes="$(docker exec "$r" vtysh -c "show isis route")"
    echo "$isis_routes"

    for peer in "${ROUTERS[@]}"; do
      [ "$peer" = "$r" ] && continue
      local pfx="${LOOPBACKS[$peer]}"
      grep -qE "^I>\* ${pfx//./\\.}[[:space:]]" <<<"$ip_routes" \
        || fail "${prefix}: ${r} missing selected IS-IS route for ${peer} loopback ${pfx}"
    done

    if [ "$r" = "r3" ]; then
      local l1_tbl l2_tbl
      l1_tbl="$(awk '/IS-IS L1 IPv4 routing table:/,/IS-IS L2 IPv4 routing table:/' <<<"$isis_routes")"
      l2_tbl="$(awk '/IS-IS L2 IPv4 routing table:/,0' <<<"$isis_routes")"
      grep -qE '10\.255\.0\.4/32[[:space:]]+10[[:space:]]+eth1[[:space:]]+10\.10\.34\.14' <<<"$l1_tbl" \
        || fail "${prefix}: r3 missing L1 route to r4 loopback 10.255.0.4/32 via eth1 10.10.34.14"
      grep -qE '10\.255\.0\.1/32[[:space:]]+10[[:space:]]+eth0[[:space:]]+10\.10\.13\.11' <<<"$l2_tbl" \
        || fail "${prefix}: r3 missing L2 route to r1 loopback 10.255.0.1/32"
      grep -qE '10\.255\.0\.2/32[[:space:]]+20[[:space:]]+eth0[[:space:]]+10\.10\.13\.11' <<<"$l2_tbl" \
        || fail "${prefix}: r3 missing L2 route to r2 loopback 10.255.0.2/32"
    fi

    if [ "$r" = "r4" ]; then
      local l1_tbl l2_tbl
      l1_tbl="$(awk '/IS-IS L1 IPv4 routing table:/,/IS-IS L2 IPv4 routing table:/' <<<"$isis_routes")"
      l2_tbl="$(awk '/IS-IS L2 IPv4 routing table:/,0' <<<"$isis_routes")"
      grep -qE '10\.255\.0\.3/32[[:space:]]+10[[:space:]]+eth1[[:space:]]+10\.10\.34\.13' <<<"$l1_tbl" \
        || fail "${prefix}: r4 missing L1 route to r3 loopback 10.255.0.3/32 via eth1 10.10.34.13"
      grep -qE '10\.255\.0\.2/32[[:space:]]+20[[:space:]]+eth0[[:space:]]+10\.10\.24\.12' <<<"$l2_tbl" \
        || fail "${prefix}: r4 missing L2 route to r2 loopback 10.255.0.2/32"
    fi
  done

  echo "--- Ping r3 (10.255.0.3) -> r2 (10.255.0.2) ---"
  docker exec r3 ping -c 3 -W 2 -I 10.255.0.3 10.255.0.2 \
    || fail "${prefix}: Ping from r3 (10.255.0.3) to r2 (10.255.0.2) failed"

  echo "--- Ping r2 (10.255.0.2) -> r3 (10.255.0.3) ---"
  docker exec r2 ping -c 3 -W 2 -I 10.255.0.2 10.255.0.3 \
    || fail "${prefix}: Ping from r2 (10.255.0.2) to r3 (10.255.0.3) failed"

  pass "${prefix}: All routers exchange /32 loopbacks (L1 intra-area + L2 backbone) and farthest loopbacks ping cleanly"
}

run_check_4() {
  log_section "Check 4: Path Evidence Before Failure (r3 -> r2)"

  echo "--- r3: show ip route 10.255.0.2/32 ---"
  docker exec r3 vtysh -c "show ip route 10.255.0.2/32"

  echo "--- r3: kernel FIB route ---"
  docker exec r3 ip route show 10.255.0.2

  local nh metric
  nh="$(get_r3_nexthop_to_r2)"
  metric="$(get_r3_metric_to_r2)"
  echo "[INFO] Before failure: r3 -> 10.255.0.2/32 next-hop=${nh}, metric=${metric}"

  [ "$nh" = "10.10.13.11" ] || fail "Check 4: Expected r3 next-hop 10.10.13.11 (r1), got '${nh}'"
  [ "$metric" = "20" ]      || fail "Check 4: Expected r3 metric 20, got '${metric}'"

  echo "--- r3: traceroute -n -s 10.255.0.3 10.255.0.2 ---"
  local tr_out
  tr_out="$(docker exec r3 traceroute -n -w 2 -q 2 -s 10.255.0.3 10.255.0.2)"
  echo "$tr_out"

  awk '$1 == 1 && $2 == "10.10.13.11" { found = 1 } END { exit(found ? 0 : 1) }' <<<"$tr_out" \
    || fail "Check 4: Expected traceroute hop 1 to be 10.10.13.11 (r1)"
  awk '$1 == 2 && $2 == "10.255.0.2" { found = 1 } END { exit(found ? 0 : 1) }' <<<"$tr_out" \
    || fail "Check 4: Expected traceroute hop 2 to be 10.255.0.2 (r2)"

  pass "Check 4: Before failure r3 reaches 10.255.0.2/32 via 10.10.13.11 (r1), metric 20 (path r3 -> r1 -> r2)"
}

run_check_5() {
  log_section "Check 5: Link Failure Reconvergence (link_r1_r2 down)"

  LINK_R1_IFACE="$(resolve_iface_by_ip r1 10.10.12.11)"
  LINK_R2_IFACE="$(resolve_iface_by_ip r2 10.10.12.12)"
  [ -n "$LINK_R1_IFACE" ] || fail "Check 5: Could not resolve r1 interface for 10.10.12.11"
  [ -n "$LINK_R2_IFACE" ] || fail "Check 5: Could not resolve r2 interface for 10.10.12.12"
  echo "[INFO] Resolved link_r1_r2 interfaces dynamically: r1=${LINK_R1_IFACE} (10.10.12.11), r2=${LINK_R2_IFACE} (10.10.12.12)"

  local t_start t_now t_end elapsed
  t_start="$(now_sec)"
  LINK_DOWN_ACTIVE=1
  docker exec r1 ip link set "$LINK_R1_IFACE" down
  docker exec r2 ip link set "$LINK_R2_IFACE" down
  echo "[INFO] Brought down r1:${LINK_R1_IFACE} and r2:${LINK_R2_IFACE} at epoch ${t_start}"

  # Assert r1-r2 adjacency loss is detected
  local adj_lost=0
  for _ in $(seq 1 40); do
    if check_neighbor_absent_or_down r1 r2 && check_neighbor_absent_or_down r2 r1; then
      adj_lost=1
      break
    fi
    sleep 0.25
  done
  [ "$adj_lost" -eq 1 ] || fail "Check 5: r1-r2 adjacency loss was not detected within 10s"

  echo "--- r1: show isis neighbor (after link_r1_r2 down) ---"
  docker exec r1 vtysh -c "show isis neighbor"
  echo "--- r2: show isis neighbor (after link_r1_r2 down) ---"
  docker exec r2 vtysh -c "show isis neighbor"

  # Poll with strict bounded timeout (30s) until r3 fails over to r4 (10.10.34.14) and ping succeeds
  local converged=0
  local deadline
  deadline="$(python3 -c "print(float($t_start) + $FAILOVER_TIMEOUT)")"
  while true; do
    local nh
    nh="$(get_r3_nexthop_to_r2)"
    if [ "$nh" = "10.10.34.14" ]; then
      if docker exec r3 ping -c 1 -W 1 -I 10.255.0.3 10.255.0.2 >/dev/null 2>&1; then
        t_end="$(now_sec)"
        elapsed="$(elapsed_sec "$t_start" "$t_end")"
        converged=1
        break
      fi
    fi
    t_now="$(now_sec)"
    if python3 -c "import sys; sys.exit(0 if float($t_now) >= float($deadline) else 1)"; then
      break
    fi
    sleep 0.25
  done

  [ "$converged" -eq 1 ] || fail "Check 5: r3 did not reconverge to 10.10.34.14 (r4) within ${FAILOVER_TIMEOUT}s"

  echo "[INFO] Measured reconvergence time (link_r1_r2 down -> r3 failover + ping): ${elapsed}s"

  echo "--- r3: show ip route 10.255.0.2/32 (after failover) ---"
  docker exec r3 vtysh -c "show ip route 10.255.0.2/32"

  local metric_after
  metric_after="$(get_r3_metric_to_r2)"
  [ "$metric_after" = "30" ] || fail "Check 5: Expected post-failover metric 30, got '${metric_after}'"

  echo "--- Ping r3 (10.255.0.3) -> r2 (10.255.0.2) over surviving path ---"
  docker exec r3 ping -c 3 -W 2 -I 10.255.0.3 10.255.0.2 \
    || fail "Check 5: Post-failover ping r3 -> r2 failed"

  echo "--- r3: traceroute -n -s 10.255.0.3 10.255.0.2 (after failover) ---"
  local tr_after
  tr_after="$(docker exec r3 traceroute -n -w 2 -q 2 -s 10.255.0.3 10.255.0.2)"
  echo "$tr_after"

  awk '$1 == 1 && $2 == "10.10.34.14" { found = 1 } END { exit(found ? 0 : 1) }' <<<"$tr_after" \
    || fail "Check 5: Expected failover traceroute hop 1 to be 10.10.34.14 (r4)"
  awk '$1 == 2 && $2 == "10.255.0.2" { found = 1 } END { exit(found ? 0 : 1) }' <<<"$tr_after" \
    || fail "Check 5: Expected failover traceroute hop 2 to be 10.255.0.2 (r2)"

  pass "Check 5: Reconverged to 10.10.34.14 (r4, metric 30, path r3 -> r4 -> r2) in ${elapsed}s"
}

run_check_6() {
  log_section "Check 6: Link Restore (link_r1_r2 up)"

  local t_start t_now t_end elapsed
  t_start="$(now_sec)"
  docker exec r1 ip link set "$LINK_R1_IFACE" up
  docker exec r2 ip link set "$LINK_R2_IFACE" up
  LINK_DOWN_ACTIVE=0
  echo "[INFO] Restored r1:${LINK_R1_IFACE} and r2:${LINK_R2_IFACE} at epoch ${t_start}"

  local restored=0
  local deadline
  deadline="$(python3 -c "print(float($t_start) + $RESTORE_TIMEOUT)")"
  while true; do
    if check_neighbor_up r1 r2 "$LINK_R1_IFACE" 2 \
      && check_neighbor_up r2 r1 "$LINK_R2_IFACE" 2; then
      local nh metric
      nh="$(get_r3_nexthop_to_r2)"
      metric="$(get_r3_metric_to_r2)"
      if [ "$nh" = "10.10.13.11" ] && [ "$metric" = "20" ]; then
        if docker exec r3 ping -c 1 -W 1 -I 10.255.0.3 10.255.0.2 >/dev/null 2>&1; then
          t_end="$(now_sec)"
          elapsed="$(elapsed_sec "$t_start" "$t_end")"
          restored=1
          break
        fi
      fi
    fi
    t_now="$(now_sec)"
    if python3 -c "import sys; sys.exit(0 if float($t_now) >= float($deadline) else 1)"; then
      break
    fi
    sleep 0.25
  done

  [ "$restored" -eq 1 ] || fail "Check 6: Link restore did not re-establish r1-r2 adjacency and return r3 next-hop to 10.10.13.11 within ${RESTORE_TIMEOUT}s"

  echo "[INFO] Measured restore time (link_r1_r2 up -> adjacency Up + r3 primary path restored): ${elapsed}s"

  echo "--- r1: show isis neighbor (after restore) ---"
  docker exec r1 vtysh -c "show isis neighbor"
  echo "--- r2: show isis neighbor (after restore) ---"
  docker exec r2 vtysh -c "show isis neighbor"
  echo "--- r3: show ip route 10.255.0.2/32 (after restore) ---"
  docker exec r3 vtysh -c "show ip route 10.255.0.2/32"

  echo "--- Ping r3 (10.255.0.3) -> r2 (10.255.0.2) after restore ---"
  docker exec r3 ping -c 3 -W 2 -I 10.255.0.3 10.255.0.2 \
    || fail "Check 6: Post-restore ping r3 -> r2 failed"

  echo "--- r3: traceroute -n -s 10.255.0.3 10.255.0.2 (after restore) ---"
  local tr_restored
  tr_restored="$(docker exec r3 traceroute -n -w 2 -q 2 -s 10.255.0.3 10.255.0.2)"
  echo "$tr_restored"

  awk '$1 == 1 && $2 == "10.10.13.11" { found = 1 } END { exit(found ? 0 : 1) }' <<<"$tr_restored" \
    || fail "Check 6: Expected restored traceroute hop 1 to be 10.10.13.11 (r1)"

  pass "Check 6: r1-r2 adjacency restored and r3 returned to 10.10.13.11 (r1, metric 20) in ${elapsed}s"
}

run_check_7() {
  log_section "Check 7: Clean Teardown and Reproducibility (clean -> up -> Checks 1-3)"

  echo "[INFO] Executing clean teardown..."
  run_make_target clean

  echo "[INFO] Bringing up fresh fabric..."
  run_make_target up

  wait_for_convergence "$CONVERGENCE_TIMEOUT"

  run_check_1 "Check 7 / Repro Check 1"
  run_check_2 "Check 7 / Repro Check 2"
  run_check_3 "Check 7 / Repro Check 3"

  pass "Check 7: Clean teardown, fresh startup, and Checks 1-3 reproduced cleanly"
}

main() {
  echo "FRR IS-IS L1/L2 Fabric Lab — Automated Verification Suite"
  echo "Timestamp (UTC): $(date -u +%Y-%m-%dT%H:%M:%SZ)"

  # Ensure lab containers are running (idempotent if called after 'make up')
  for r in "${ROUTERS[@]}"; do
    if ! docker inspect -f '{{.State.Running}}' "$r" 2>/dev/null | grep -qx "true"; then
      fail "Container '${r}' is not running. Start the lab first (make up / docker compose up -d)."
    fi
  done

  ensure_interfaces_up
  wait_for_convergence "$CONVERGENCE_TIMEOUT"

  run_check_1
  run_check_2
  run_check_3
  run_check_4
  run_check_5
  run_check_6
  run_check_7

  log_section "SUMMARY"
  echo "ALL CHECKS PASSED (${PASS_COUNT} passed, ${FAIL_COUNT} failed)"
}

main "$@"
