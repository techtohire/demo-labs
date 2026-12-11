#!/usr/bin/env bash
# End-to-end verification suite for the strongSwan IPsec + FRRouting dual-tunnel failover lab.
# Verifies all 6 required checks plus container port-exposure hygiene.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

# --- Configuration (Architecture Contract) ---
GW_A="gw-a"
GW_B="gw-b"
HOST_A="site-a-host"
HOST_B="site-b-host"

HOST_A_IP="10.10.1.10"
HOST_B_IP="10.20.1.10"
HOST_B_HTTP_URL="http://${HOST_B_IP}:8080/"

SITE_A_NET="10.10.1.0/24"
SITE_B_NET="10.20.1.0/24"

GW_A_TRANSIT1_IP="172.16.1.1"
GW_B_TRANSIT1_IP="172.16.1.2"
GW_A_TRANSIT2_IP="172.16.2.1"
GW_B_TRANSIT2_IP="172.16.2.2"

IKE_PRIMARY="ike-transit1"
CHILD_PRIMARY="child-transit1"
IKE_STANDBY="ike-transit2"
CHILD_STANDBY="child-transit2"

IF_PRIMARY="xfrm1"
IF_STANDBY="xfrm2"
DIST_PRIMARY="10"
DIST_STANDBY="20"

READY_TIMEOUT="${READY_TIMEOUT:-90}"
FAILOVER_TIMEOUT="${FAILOVER_TIMEOUT:-30}"
FAILBACK_TIMEOUT="${FAILBACK_TIMEOUT:-30}"

# --- Runtime state & metrics ---
PASS_COUNT=0
FAIL_COUNT=0
declare -a SUMMARY_ROWS=()

FAULT_ACTIVE=0
TRANSIT1_IF_GWA=""

FAILOVER_FRR_SEC="N/A"
FAILOVER_TRAFFIC_SEC="N/A"
FAILOVER_PING_LOSS="N/A"
FAILBACK_SEC="N/A"
CHECK6_READY_SEC="N/A"

# --- Formatting helpers ---
hr() {
  printf '%s\n' "========================================================================"
}

section() {
  echo ""
  hr
  printf '  %s\n' "$1"
  hr
}

info() {
  printf '[INFO] %s\n' "$*"
}

pass_check() {
  local name="$1"
  local detail="$2"
  PASS_COUNT=$((PASS_COUNT + 1))
  SUMMARY_ROWS+=("$(printf '%-44s | %-4s | %s' "$name" "PASS" "$detail")")
  printf '[PASS] %s — %s\n' "$name" "$detail"
}

fail_check() {
  local name="$1"
  local detail="$2"
  FAIL_COUNT=$((FAIL_COUNT + 1))
  SUMMARY_ROWS+=("$(printf '%-44s | %-4s | %s' "$name" "FAIL" "$detail")")
  printf '[FAIL] %s — %s\n' "$name" "$detail"
}

now_ms() {
  date +%s%3N
}

elapsed_sec() {
  local start_ms="$1"
  local end_ms="$2"
  awk -v s="$start_ms" -v e="$end_ms" 'BEGIN { printf "%.2f", (e - s) / 1000.0 }'
}

# --- Container exec helpers ---
cexec() {
  local svc="$1"
  shift
  docker compose exec -T "$svc" "$@"
}

# --- Cleanup trap (ensures transit_1 is restored if script aborts mid-fault) ---
cleanup() {
  if [[ "$FAULT_ACTIVE" -eq 1 ]]; then
    info "Cleanup trap: restoring transit_1 path on ${GW_A}..."
    restore_transit1_path || true
  fi
}
trap cleanup EXIT

# --- Fault injection & restoration helpers ---
# Dynamically discovers the interface holding 172.16.1.1 on gw-a (never hardcodes ethN).
discover_transit1_if() {
  cexec "$GW_A" sh -c "ip -o -4 addr show to ${GW_A_TRANSIT1_IP}/32 | awk '{print \$2; exit}'" | tr -d '\r'
}

inject_transit1_fault() {
  TRANSIT1_IF_GWA="$(discover_transit1_if)"
  if [[ -z "$TRANSIT1_IF_GWA" ]]; then
    echo "ERROR: Could not find interface with ${GW_A_TRANSIT1_IP} on ${GW_A}" >&2
    return 1
  fi
  info "Injecting transit_1 fault on ${GW_A}: ip link set dev ${TRANSIT1_IF_GWA} down (${GW_A_TRANSIT1_IP})"
  cexec "$GW_A" ip link set dev "$TRANSIT1_IF_GWA" down
  FAULT_ACTIVE=1
}

restore_transit1_path() {
  if [[ -z "$TRANSIT1_IF_GWA" ]]; then
    TRANSIT1_IF_GWA="$(discover_transit1_if || true)"
  fi
  if [[ -z "$TRANSIT1_IF_GWA" ]]; then
    echo "ERROR: Unknown transit_1 interface on ${GW_A} during restore" >&2
    return 1
  fi
  info "Restoring transit_1 path on ${GW_A}: ip link set dev ${TRANSIT1_IF_GWA} up"
  cexec "$GW_A" ip link set dev "$TRANSIT1_IF_GWA" up
  FAULT_ACTIVE=0
}

# --- strongSwan parsing helpers ---
get_sas() {
  local gw="$1"
  cexec "$gw" swanctl --list-sas 2>/dev/null || true
}

ike_is_established() {
  local sas="$1"
  local ike="$2"
  grep -Eq "^${ike}:.*ESTABLISHED" <<< "$sas"
}

child_is_installed() {
  local sas="$1"
  local child="$2"
  grep -Eq "^[[:space:]]+${child}:.*INSTALLED" <<< "$sas"
}

# Prints "in_bytes in_pkts out_bytes out_pkts" summed across INSTALLED instances of <child>.
# Prints empty string if no INSTALLED child SA matches.
get_child_counters() {
  local sas="$1"
  local child="$2"
  awk -v child="$child" '
    BEGIN { in_block = 0; found = 0; ib = 0; ip = 0; ob = 0; op = 0 }
    {
      if ($0 ~ /^[^[:space:]]+:/) {
        in_block = 0
      } else if ($0 ~ /^[[:space:]]+[^[:space:]]+:/) {
        if ($0 ~ ("^[[:space:]]+" child ":.*INSTALLED")) {
          in_block = 1
          found = 1
        } else {
          in_block = 0
        }
      } else if (in_block) {
        if ($0 ~ /^[[:space:]]+in[[:space:]]+/) {
          if (match($0, /[0-9]+[[:space:]]+bytes,[[:space:]]+[0-9]+[[:space:]]+packets/)) {
            s = substr($0, RSTART, RLENGTH)
            gsub(/[^0-9]+/, " ", s)
            sub(/^ /, "", s)
            split(s, a, " ")
            ib += a[1]
            ip += a[2]
          }
        } else if ($0 ~ /^[[:space:]]+out[[:space:]]+/) {
          if (match($0, /[0-9]+[[:space:]]+bytes,[[:space:]]+[0-9]+[[:space:]]+packets/)) {
            s = substr($0, RSTART, RLENGTH)
            gsub(/[^0-9]+/, " ", s)
            sub(/^ /, "", s)
            split(s, a, " ")
            ob += a[1]
            op += a[2]
          }
        }
      }
    }
    END {
      if (found) printf "%d %d %d %d\n", ib, ip, ob, op
    }
  ' <<< "$sas"
}

counters_are_zero() {
  local c="$1"
  [[ -n "$c" ]] || return 1
  local ib ip ob op
  read -r ib ip ob op <<< "$c"
  [[ "$ib" -eq 0 && "$ip" -eq 0 && "$ob" -eq 0 && "$op" -eq 0 ]]
}

counters_increased() {
  local before="$1"
  local after="$2"
  [[ -n "$before" && -n "$after" ]] || return 1
  local b_ib b_ip b_ob b_op a_ib a_ip a_ob a_op
  read -r b_ib b_ip b_ob b_op <<< "$before"
  read -r a_ib a_ip a_ob a_op <<< "$after"
  [[ "$a_ib" -gt "$b_ib" && "$a_ip" -gt "$b_ip" && "$a_ob" -gt "$b_ob" && "$a_op" -gt "$b_op" ]]
}

counters_unchanged() {
  local before="$1"
  local after="$2"
  [[ -n "$before" && -n "$after" ]] || return 1
  [[ "$before" == "$after" ]]
}

format_counters() {
  local c="$1"
  if [[ -z "$c" ]]; then
    echo "(not installed)"
    return
  fi
  local ib ip ob op
  read -r ib ip ob op <<< "$c"
  printf 'in=%sB/%spkts out=%sB/%spkts' "$ib" "$ip" "$ob" "$op"
}

# --- FRR routing parsing helpers ---
get_frr_route_detail() {
  local gw="$1"
  local prefix="$2"
  cexec "$gw" vtysh -c "show ip route ${prefix}" 2>/dev/null || true
}

get_frr_route_table() {
  local gw="$1"
  cexec "$gw" vtysh -c "show ip route" 2>/dev/null || true
}

# Checks whether `show ip route <prefix>` shows the active/best route via <expected_if> with <expected_dist>,
# AND `show ip route` table shows active marker (`*>`) or `S>*` on <prefix> via <expected_if>.
frr_active_route_is() {
  local detail="$1"
  local expected_if="$2"
  local expected_dist="$3"

  awk -v iface="$expected_if" -v dist="$expected_dist" '
    BEGIN { in_best = 0; dist_ok = 0; if_ok = 0 }
    /^Routing entry for / {
      if (in_best && dist_ok && if_ok) exit 0
      in_best = 0; dist_ok = 0; if_ok = 0
      next
    }
    /Known via / {
      if (in_best && dist_ok && if_ok) exit 0
      in_best = 0; dist_ok = 0; if_ok = 0
      if ($0 ~ /best/) in_best = 1
      if ($0 ~ ("distance " dist "([^0-9]|$)")) dist_ok = 1
      next
    }
    /^[[:space:]]*\*/ {
      if ($0 ~ ("(^|[^a-zA-Z0-9_])" iface "([^a-zA-Z0-9_]|$)") && $0 !~ /\(inactive\)/) {
        if_ok = 1
      }
    }
    END {
      if (in_best && dist_ok && if_ok) exit 0
      exit 1
    }
  ' <<< "$detail"
}

# Checks whether `show ip route <prefix>` also contains the standby route (non-best) via <standby_if> with <standby_dist>.
frr_standby_route_present() {
  local detail="$1"
  local standby_if="$2"
  local standby_dist="$3"

  awk -v iface="$standby_if" -v dist="$standby_dist" '
    BEGIN { in_standby = 0; dist_ok = 0; if_ok = 0 }
    /^Routing entry for / {
      if (in_standby && dist_ok && if_ok) exit 0
      in_standby = 0; dist_ok = 0; if_ok = 0
      next
    }
    /Known via / {
      if (in_standby && dist_ok && if_ok) exit 0
      in_standby = 0; dist_ok = 0; if_ok = 0
      if ($0 !~ /best/) in_standby = 1
      if ($0 ~ ("distance " dist "([^0-9]|$)")) dist_ok = 1
      next
    }
    {
      if (in_standby && $0 ~ ("(^|[^a-zA-Z0-9_])" iface "([^a-zA-Z0-9_]|$)") && $0 !~ /\(inactive\)/) {
        if_ok = 1
      }
    }
    END {
      if (in_standby && dist_ok && if_ok) exit 0
      exit 1
    }
  ' <<< "$detail"
}

# --- Readiness waiter ---
wait_for_lab_ready() {
  local timeout="$1"
  local start_ms
  start_ms="$(now_ms)"
  local deadline=$(( $(date +%s) + timeout ))

  info "Waiting up to ${timeout}s for both gateways' IKE/CHILD SAs and FRR primary routes..."
  while [[ "$(date +%s)" -le "$deadline" ]]; do
    local sas_a sas_b rt_a rt_b
    sas_a="$(get_sas "$GW_A")"
    sas_b="$(get_sas "$GW_B")"

    if ike_is_established "$sas_a" "$IKE_PRIMARY" \
      && ike_is_established "$sas_a" "$IKE_STANDBY" \
      && child_is_installed "$sas_a" "$CHILD_PRIMARY" \
      && child_is_installed "$sas_a" "$CHILD_STANDBY" \
      && ike_is_established "$sas_b" "$IKE_PRIMARY" \
      && ike_is_established "$sas_b" "$IKE_STANDBY" \
      && child_is_installed "$sas_b" "$CHILD_PRIMARY" \
      && child_is_installed "$sas_b" "$CHILD_STANDBY"; then

      rt_a="$(get_frr_route_detail "$GW_A" "$SITE_B_NET")"
      rt_b="$(get_frr_route_detail "$GW_B" "$SITE_A_NET")"
      if frr_active_route_is "$rt_a" "$IF_PRIMARY" "$DIST_PRIMARY" \
        && frr_standby_route_present "$rt_a" "$IF_STANDBY" "$DIST_STANDBY" \
        && frr_active_route_is "$rt_b" "$IF_PRIMARY" "$DIST_PRIMARY" \
        && frr_standby_route_present "$rt_b" "$IF_STANDBY" "$DIST_STANDBY" \
        && cexec "$HOST_B" curl -sf --max-time 2 http://127.0.0.1:8080/ >/dev/null 2>&1 \
        && cexec "$HOST_A" sh -c "ip route show default | grep -q '10\.10\.1\.1'" >/dev/null 2>&1; then
        local elapsed
        elapsed="$(elapsed_sec "$start_ms" "$(now_ms)")"
        info "Lab ready in ${elapsed}s."
        return 0
      fi
    fi
    sleep 1
  done

  echo "ERROR: Lab did not reach ready state within ${timeout}s." >&2
  return 1
}

ensure_stack_running() {
  local running
  running="$(docker compose ps --status running --services 2>/dev/null | wc -l | tr -d ' ')"
  if [[ "$running" -lt 4 ]]; then
    info "Stack not fully running (${running}/4 services up); running 'docker compose up -d'..."
    docker compose up -d
  fi
  wait_for_lab_ready "$READY_TIMEOUT"
}

# --- Hygiene check: zero published host ports ---
verify_no_host_ports() {
  section "Hygiene Check: No Published Host Ports"
  local published=""
  local cid ports
  for svc in "$GW_A" "$GW_B" "$HOST_A" "$HOST_B"; do
    cid="$(docker compose ps -q "$svc" 2>/dev/null || true)"
    if [[ -n "$cid" ]]; then
      ports="$(docker inspect -f '{{range $p, $conf := .HostConfig.PortBindings}}{{if $conf}}{{$p}}->{{json $conf}} {{end}}{{end}}' "$cid" 2>/dev/null || true)"
      if [[ -n "$ports" ]]; then
        published+="${svc}: ${ports}; "
      fi
    fi
  done

  if [[ -z "$published" ]]; then
    pass_check "Hygiene: Zero published host ports" "Verified across all 4 containers via docker inspect"
    return 0
  else
    fail_check "Hygiene: Zero published host ports" "Unexpected host port bindings: ${published}"
    return 1
  fi
}

# --- Reusable Check 1: Both Tunnels ESTABLISHED/INSTALLED + Zero Initial Counters ---
verify_check_1() {
  local label="${1:-Check 1: Tunnels ESTABLISHED + 0 counters}"
  section "$label"

  local sas_a sas_b
  sas_a="$(get_sas "$GW_A")"
  sas_b="$(get_sas "$GW_B")"

  echo "--- ${GW_A}: swanctl --list-sas ---"
  echo "$sas_a"
  echo "--- ${GW_B}: swanctl --list-sas ---"
  echo "$sas_b"

  local errors=()
  local gw sas c1 c2
  for gw in "$GW_A" "$GW_B"; do
    sas="$sas_a"
    [[ "$gw" == "$GW_B" ]] && sas="$sas_b"

    ike_is_established "$sas" "$IKE_PRIMARY" || errors+=("${gw}: ${IKE_PRIMARY} not ESTABLISHED")
    ike_is_established "$sas" "$IKE_STANDBY" || errors+=("${gw}: ${IKE_STANDBY} not ESTABLISHED")
    child_is_installed "$sas" "$CHILD_PRIMARY" || errors+=("${gw}: ${CHILD_PRIMARY} not INSTALLED")
    child_is_installed "$sas" "$CHILD_STANDBY" || errors+=("${gw}: ${CHILD_STANDBY} not INSTALLED")

    c1="$(get_child_counters "$sas" "$CHILD_PRIMARY")"
    c2="$(get_child_counters "$sas" "$CHILD_STANDBY")"
    info "${gw} ${CHILD_PRIMARY}: $(format_counters "$c1") | ${CHILD_STANDBY}: $(format_counters "$c2")"

    counters_are_zero "$c1" || errors+=("${gw}: ${CHILD_PRIMARY} initial counters not zero ($(format_counters "$c1"))")
    counters_are_zero "$c2" || errors+=("${gw}: ${CHILD_STANDBY} initial counters not zero ($(format_counters "$c2"))")
  done

  if [[ "${#errors[@]}" -eq 0 ]]; then
    pass_check "$label" "Both IKE/CHILD SAs UP on gw-a & gw-b with 0B/0pkts"
    return 0
  else
    fail_check "$label" "$(IFS='; '; echo "${errors[*]}")"
    return 1
  fi
}

# --- Reusable Check 2: FRR Preferred Routing (xfrm1 dist 10 active, xfrm2 dist 20 standby) ---
verify_check_2() {
  local label="${1:-Check 2: FRR preferred routing (xfrm1)}"
  section "$label"

  local det_a det_b tbl_a tbl_b
  det_a="$(get_frr_route_detail "$GW_A" "$SITE_B_NET")"
  det_b="$(get_frr_route_detail "$GW_B" "$SITE_A_NET")"
  tbl_a="$(get_frr_route_table "$GW_A")"
  tbl_b="$(get_frr_route_table "$GW_B")"

  echo "--- ${GW_A}: vtysh -c \"show ip route ${SITE_B_NET}\" ---"
  echo "$det_a"
  echo "--- ${GW_A}: vtysh -c \"show ip route\" (summary) ---"
  grep -E "(Codes:|${SITE_B_NET})" <<< "$tbl_a" || echo "$tbl_a"

  echo "--- ${GW_B}: vtysh -c \"show ip route ${SITE_A_NET}\" ---"
  echo "$det_b"
  echo "--- ${GW_B}: vtysh -c \"show ip route\" (summary) ---"
  grep -E "(Codes:|${SITE_A_NET})" <<< "$tbl_b" || echo "$tbl_b"

  local errors=()
  frr_active_route_is "$det_a" "$IF_PRIMARY" "$DIST_PRIMARY" \
    || errors+=("${GW_A}: active route for ${SITE_B_NET} is not ${IF_PRIMARY} (dist ${DIST_PRIMARY})")
  frr_standby_route_present "$det_a" "$IF_STANDBY" "$DIST_STANDBY" \
    || errors+=("${GW_A}: standby route via ${IF_STANDBY} (dist ${DIST_STANDBY}) missing")

  frr_active_route_is "$det_b" "$IF_PRIMARY" "$DIST_PRIMARY" \
    || errors+=("${GW_B}: active route for ${SITE_A_NET} is not ${IF_PRIMARY} (dist ${DIST_PRIMARY})")
  frr_standby_route_present "$det_b" "$IF_STANDBY" "$DIST_STANDBY" \
    || errors+=("${GW_B}: standby route via ${IF_STANDBY} (dist ${DIST_STANDBY}) missing")

  if [[ "${#errors[@]}" -eq 0 ]]; then
    pass_check "$label" "gw-a & gw-b active via ${IF_PRIMARY} (dist ${DIST_PRIMARY}), standby ${IF_STANDBY} (dist ${DIST_STANDBY})"
    return 0
  else
    fail_check "$label" "$(IFS='; '; echo "${errors[*]}")"
    return 1
  fi
}

# --- Reusable Check 3: Protected Traffic over Preferred Tunnel ---
verify_check_3() {
  local label="${1:-Check 3: Traffic over preferred tunnel}"
  section "$label"

  local pre_sas_a pre_sas_b pre_a1 pre_a2 pre_b1 pre_b2
  pre_sas_a="$(get_sas "$GW_A")"
  pre_sas_b="$(get_sas "$GW_B")"
  pre_a1="$(get_child_counters "$pre_sas_a" "$CHILD_PRIMARY")"
  pre_a2="$(get_child_counters "$pre_sas_a" "$CHILD_STANDBY")"
  pre_b1="$(get_child_counters "$pre_sas_b" "$CHILD_PRIMARY")"
  pre_b2="$(get_child_counters "$pre_sas_b" "$CHILD_STANDBY")"

  local errors=()

  info "Running ping -c 4 from ${HOST_A} (${HOST_A_IP}) to ${HOST_B} (${HOST_B_IP})..."
  local ping_out=""
  if ping_out="$(cexec "$HOST_A" ping -c 4 -W 2 "$HOST_B_IP" 2>&1)"; then
    echo "$ping_out"
  else
    echo "$ping_out"
    errors+=("ping -c 4 to ${HOST_B_IP} failed")
  fi

  info "Running curl -sf ${HOST_B_HTTP_URL} from ${HOST_A}..."
  local curl_out=""
  if curl_out="$(cexec "$HOST_A" curl -sf --max-time 5 "$HOST_B_HTTP_URL" 2>&1)"; then
    echo "HTTP response: ${curl_out}"
  else
    echo "HTTP error: ${curl_out}"
    errors+=("curl -sf ${HOST_B_HTTP_URL} failed")
  fi

  local post_sas_a post_sas_b post_a1 post_a2 post_b1 post_b2
  post_sas_a="$(get_sas "$GW_A")"
  post_sas_b="$(get_sas "$GW_B")"
  post_a1="$(get_child_counters "$post_sas_a" "$CHILD_PRIMARY")"
  post_a2="$(get_child_counters "$post_sas_a" "$CHILD_STANDBY")"
  post_b1="$(get_child_counters "$post_sas_b" "$CHILD_PRIMARY")"
  post_b2="$(get_child_counters "$post_sas_b" "$CHILD_STANDBY")"

  echo "--- ${GW_A}: swanctl --list-sas (post-traffic) ---"
  echo "$post_sas_a"
  echo "--- ${GW_B}: swanctl --list-sas (post-traffic) ---"
  echo "$post_sas_b"

  info "Counter summary:"
  info "  ${GW_A} ${CHILD_PRIMARY}: $(format_counters "$pre_a1") -> $(format_counters "$post_a1")"
  info "  ${GW_A} ${CHILD_STANDBY}: $(format_counters "$pre_a2") -> $(format_counters "$post_a2")"
  info "  ${GW_B} ${CHILD_PRIMARY}: $(format_counters "$pre_b1") -> $(format_counters "$post_b1")"
  info "  ${GW_B} ${CHILD_STANDBY}: $(format_counters "$pre_b2") -> $(format_counters "$post_b2")"

  counters_increased "$pre_a1" "$post_a1" || errors+=("${GW_A} ${CHILD_PRIMARY} counters did not increase")
  counters_increased "$pre_b1" "$post_b1" || errors+=("${GW_B} ${CHILD_PRIMARY} counters did not increase")
  counters_are_zero "$post_a2" || errors+=("${GW_A} ${CHILD_STANDBY} counters not zero ($(format_counters "$post_a2"))")
  counters_are_zero "$post_b2" || errors+=("${GW_B} ${CHILD_STANDBY} counters not zero ($(format_counters "$post_b2"))")

  if [[ "${#errors[@]}" -eq 0 ]]; then
    pass_check "$label" "ping+curl OK; ${CHILD_PRIMARY} incremented (gw-a: $(format_counters "$post_a1")); ${CHILD_STANDBY} stayed 0"
    return 0
  else
    fail_check "$label" "$(IFS='; '; echo "${errors[*]}")"
    return 1
  fi
}

# --- Check 4: Failover Proof + Measured Recovery Window ---
run_check_4() {
  local label="Check 4: Failover to xfrm2 + recovery"
  section "$label"

  local pre_sas_a pre_sas_b pre_a2 pre_b2
  pre_sas_a="$(get_sas "$GW_A")"
  pre_sas_b="$(get_sas "$GW_B")"
  pre_a2="$(get_child_counters "$pre_sas_a" "$CHILD_STANDBY")"
  pre_b2="$(get_child_counters "$pre_sas_b" "$CHILD_STANDBY")"
  info "Pre-failover ${CHILD_STANDBY} counters: ${GW_A}=$(format_counters "$pre_a2"), ${GW_B}=$(format_counters "$pre_b2")"

  local errors=()
  if ! inject_transit1_fault; then
    fail_check "$label" "Failed to inject transit_1 fault"
    return 1
  fi

  local fault_start_ms
  fault_start_ms="$(now_ms)"
  local deadline=$(( $(date +%s) + FAILOVER_TIMEOUT ))

  # Active 1Hz probe loop measuring packet loss window, traffic recovery time, and FRR convergence time.
  local probe_seq=0
  local lost_pings=0
  local first_loss_seq=0
  local recovered_seq=0
  local traffic_recovered=0
  local frr_converged=0
  local traffic_recovery_ms=0
  local frr_converge_ms=0

  info "Probing connectivity (1 ping/s) and FRR convergence (timeout: ${FAILOVER_TIMEOUT}s)..."
  while [[ "$(date +%s)" -le "$deadline" ]]; do
    probe_seq=$((probe_seq + 1))
    local tick_start_ms
    tick_start_ms="$(now_ms)"

    if cexec "$HOST_A" ping -c 1 -W 1 "$HOST_B_IP" >/dev/null 2>&1; then
      local t_now
      t_now="$(now_ms)"
      if [[ "$traffic_recovered" -eq 0 ]]; then
        # Only count as recovered if FRR has started switching or we already observed a loss.
        # (Prevents false 0s recovery if a packet snuck through before link-down settled.)
        local det_a_chk det_b_chk
        det_a_chk="$(get_frr_route_detail "$GW_A" "$SITE_B_NET")"
        det_b_chk="$(get_frr_route_detail "$GW_B" "$SITE_A_NET")"
        if frr_active_route_is "$det_a_chk" "$IF_STANDBY" "$DIST_STANDBY" \
          && frr_active_route_is "$det_b_chk" "$IF_STANDBY" "$DIST_STANDBY"; then
          traffic_recovered=1
          traffic_recovery_ms="$t_now"
          recovered_seq="$probe_seq"
          if [[ "$frr_converged" -eq 0 ]]; then
            frr_converged=1
            frr_converge_ms="$t_now"
          fi
          info "  probe #${probe_seq} (+$(elapsed_sec "$fault_start_ms" "$t_now")s): REPLY received (routed via ${IF_STANDBY})"
        else
          info "  probe #${probe_seq} (+$(elapsed_sec "$fault_start_ms" "$t_now")s): reply received before both gateways converged"
        fi
      fi
    else
      local t_now
      t_now="$(now_ms)"
      if [[ "$traffic_recovered" -eq 0 ]]; then
        lost_pings=$((lost_pings + 1))
        [[ "$first_loss_seq" -eq 0 ]] && first_loss_seq="$probe_seq"
        info "  probe #${probe_seq} (+$(elapsed_sec "$fault_start_ms" "$t_now")s): TIMEOUT (packet lost)"
      fi
    fi

    if [[ "$frr_converged" -eq 0 ]]; then
      local det_a_poll det_b_poll
      det_a_poll="$(get_frr_route_detail "$GW_A" "$SITE_B_NET")"
      det_b_poll="$(get_frr_route_detail "$GW_B" "$SITE_A_NET")"
      if frr_active_route_is "$det_a_poll" "$IF_STANDBY" "$DIST_STANDBY" \
        && frr_active_route_is "$det_b_poll" "$IF_STANDBY" "$DIST_STANDBY"; then
        frr_converged=1
        frr_converge_ms="$(now_ms)"
        info "  FRR converged to ${IF_STANDBY} on BOTH gateways at +$(elapsed_sec "$fault_start_ms" "$frr_converge_ms")s"
      fi
    fi

    if [[ "$frr_converged" -eq 1 && "$traffic_recovered" -eq 1 ]]; then
      break
    fi

    # Pace loop to ~1 probe per second without oversleeping when ping already waited 1s.
    local tick_elapsed_ms=$(( $(now_ms) - tick_start_ms ))
    if [[ "$tick_elapsed_ms" -lt 1000 ]]; then
      local sleep_ms=$(( 1000 - tick_elapsed_ms ))
      sleep "$(awk -v ms="$sleep_ms" 'BEGIN { printf "%.3f", ms / 1000.0 }')"
    fi
  done

  if [[ "$frr_converged" -eq 1 ]]; then
    FAILOVER_FRR_SEC="$(elapsed_sec "$fault_start_ms" "$frr_converge_ms")s"
  else
    FAILOVER_FRR_SEC=">${FAILOVER_TIMEOUT}s (TIMEOUT)"
    errors+=("FRR did not converge to ${IF_STANDBY} on both gateways within ${FAILOVER_TIMEOUT}s")
  fi

  if [[ "$traffic_recovered" -eq 1 ]]; then
    FAILOVER_TRAFFIC_SEC="$(elapsed_sec "$fault_start_ms" "$traffic_recovery_ms")s"
    FAILOVER_PING_LOSS="${lost_pings} lost (recovered on probe #${recovered_seq})"
  else
    FAILOVER_TRAFFIC_SEC=">${FAILOVER_TIMEOUT}s (TIMEOUT)"
    FAILOVER_PING_LOSS="${lost_pings}/${probe_seq} lost (no recovery)"
    errors+=("Traffic did not recover within ${FAILOVER_TIMEOUT}s")
  fi

  # Verify FRR routes on both gateways
  local det_a det_b tbl_a tbl_b
  det_a="$(get_frr_route_detail "$GW_A" "$SITE_B_NET")"
  det_b="$(get_frr_route_detail "$GW_B" "$SITE_A_NET")"
  tbl_a="$(get_frr_route_table "$GW_A")"
  tbl_b="$(get_frr_route_table "$GW_B")"

  echo "--- ${GW_A}: vtysh -c \"show ip route ${SITE_B_NET}\" (during fault) ---"
  echo "$det_a"
  grep -E "${SITE_B_NET}" <<< "$tbl_a" || true
  echo "--- ${GW_B}: vtysh -c \"show ip route ${SITE_A_NET}\" (during fault) ---"
  echo "$det_b"
  grep -E "${SITE_A_NET}" <<< "$tbl_b" || true

  frr_active_route_is "$det_a" "$IF_STANDBY" "$DIST_STANDBY" \
    || errors+=("${GW_A} active route is not ${IF_STANDBY} (dist ${DIST_STANDBY})")
  frr_active_route_is "$det_b" "$IF_STANDBY" "$DIST_STANDBY" \
    || errors+=("${GW_B} active route is not ${IF_STANDBY} (dist ${DIST_STANDBY})")

  # Verify post-failover ping + TCP curl
  info "Running post-failover ping -c 4 and curl from ${HOST_A}..."
  local ping_out="" curl_out=""
  if ping_out="$(cexec "$HOST_A" ping -c 4 -W 2 "$HOST_B_IP" 2>&1)"; then
    echo "$ping_out"
  else
    echo "$ping_out"
    errors+=("post-failover ping -c 4 failed")
  fi

  if curl_out="$(cexec "$HOST_A" curl -sf --max-time 5 "$HOST_B_HTTP_URL" 2>&1)"; then
    echo "HTTP response (via ${IF_STANDBY}): ${curl_out}"
  else
    echo "HTTP error: ${curl_out}"
    errors+=("post-failover curl -sf ${HOST_B_HTTP_URL} failed")
  fi

  local post_sas_a post_sas_b post_a2 post_b2
  post_sas_a="$(get_sas "$GW_A")"
  post_sas_b="$(get_sas "$GW_B")"
  post_a2="$(get_child_counters "$post_sas_a" "$CHILD_STANDBY")"
  post_b2="$(get_child_counters "$post_sas_b" "$CHILD_STANDBY")"

  echo "--- ${GW_A}: swanctl --list-sas (post-failover) ---"
  echo "$post_sas_a"
  echo "--- ${GW_B}: swanctl --list-sas (post-failover) ---"
  echo "$post_sas_b"

  info "Failover counter delta (${CHILD_STANDBY}):"
  info "  ${GW_A}: $(format_counters "$pre_a2") -> $(format_counters "$post_a2")"
  info "  ${GW_B}: $(format_counters "$pre_b2") -> $(format_counters "$post_b2")"

  counters_increased "$pre_a2" "$post_a2" || errors+=("${GW_A} ${CHILD_STANDBY} counters did not increase during failover")
  counters_increased "$pre_b2" "$post_b2" || errors+=("${GW_B} ${CHILD_STANDBY} counters did not increase during failover")

  if [[ "${#errors[@]}" -eq 0 ]]; then
    pass_check "$label" "FRR=${FAILOVER_FRR_SEC}, traffic=${FAILOVER_TRAFFIC_SEC}, pings=${FAILOVER_PING_LOSS}; ${CHILD_STANDBY} incremented"
    return 0
  else
    fail_check "$label" "$(IFS='; '; echo "${errors[*]}")"
    return 1
  fi
}

# --- Check 5: Path Restoration & Failback ---
run_check_5() {
  local label="Check 5: Path restoration & failback"
  section "$label"

  local errors=()
  if ! restore_transit1_path; then
    fail_check "$label" "Failed to restore transit_1 path"
    return 1
  fi

  local restore_start_ms
  restore_start_ms="$(now_ms)"
  local deadline=$(( $(date +%s) + FAILBACK_TIMEOUT ))
  local failback_done=0
  local failback_end_ms=0

  info "Waiting up to ${FAILBACK_TIMEOUT}s for ${IKE_PRIMARY}/${CHILD_PRIMARY} re-establishment and FRR failback to ${IF_PRIMARY}..."
  while [[ "$(date +%s)" -le "$deadline" ]]; do
    local sas_a sas_b det_a det_b
    sas_a="$(get_sas "$GW_A")"
    sas_b="$(get_sas "$GW_B")"

    if ike_is_established "$sas_a" "$IKE_PRIMARY" \
      && child_is_installed "$sas_a" "$CHILD_PRIMARY" \
      && ike_is_established "$sas_b" "$IKE_PRIMARY" \
      && child_is_installed "$sas_b" "$CHILD_PRIMARY"; then

      det_a="$(get_frr_route_detail "$GW_A" "$SITE_B_NET")"
      det_b="$(get_frr_route_detail "$GW_B" "$SITE_A_NET")"
      if frr_active_route_is "$det_a" "$IF_PRIMARY" "$DIST_PRIMARY" \
        && frr_active_route_is "$det_b" "$IF_PRIMARY" "$DIST_PRIMARY"; then
        failback_done=1
        failback_end_ms="$(now_ms)"
        break
      fi
    fi
    sleep 1
  done

  if [[ "$failback_done" -eq 1 ]]; then
    FAILBACK_SEC="$(elapsed_sec "$restore_start_ms" "$failback_end_ms")s"
    info "Failback complete on both gateways in ${FAILBACK_SEC}."
  else
    FAILBACK_SEC=">${FAILBACK_TIMEOUT}s (TIMEOUT)"
    errors+=("Failback to ${IF_PRIMARY} did not complete within ${FAILBACK_TIMEOUT}s")
  fi

  # Capture baselines right after failback, before sending post-failback traffic
  local pre_sas_a pre_sas_b pre_a1 pre_a2 pre_b1 pre_b2
  pre_sas_a="$(get_sas "$GW_A")"
  pre_sas_b="$(get_sas "$GW_B")"
  pre_a1="$(get_child_counters "$pre_sas_a" "$CHILD_PRIMARY")"
  pre_a2="$(get_child_counters "$pre_sas_a" "$CHILD_STANDBY")"
  pre_b1="$(get_child_counters "$pre_sas_b" "$CHILD_PRIMARY")"
  pre_b2="$(get_child_counters "$pre_sas_b" "$CHILD_STANDBY")"

  local det_a det_b tbl_a tbl_b
  det_a="$(get_frr_route_detail "$GW_A" "$SITE_B_NET")"
  det_b="$(get_frr_route_detail "$GW_B" "$SITE_A_NET")"
  tbl_a="$(get_frr_route_table "$GW_A")"
  tbl_b="$(get_frr_route_table "$GW_B")"

  echo "--- ${GW_A}: vtysh -c \"show ip route ${SITE_B_NET}\" (post-failback) ---"
  echo "$det_a"
  grep -E "${SITE_B_NET}" <<< "$tbl_a" || true
  echo "--- ${GW_B}: vtysh -c \"show ip route ${SITE_A_NET}\" (post-failback) ---"
  echo "$det_b"
  grep -E "${SITE_A_NET}" <<< "$tbl_b" || true

  frr_active_route_is "$det_a" "$IF_PRIMARY" "$DIST_PRIMARY" \
    || errors+=("${GW_A} active route did not return to ${IF_PRIMARY}")
  frr_active_route_is "$det_b" "$IF_PRIMARY" "$DIST_PRIMARY" \
    || errors+=("${GW_B} active route did not return to ${IF_PRIMARY}")

  info "Running post-failback ping -c 4 and curl from ${HOST_A}..."
  local ping_out="" curl_out=""
  if ping_out="$(cexec "$HOST_A" ping -c 4 -W 2 "$HOST_B_IP" 2>&1)"; then
    echo "$ping_out"
  else
    echo "$ping_out"
    errors+=("post-failback ping -c 4 failed")
  fi

  if curl_out="$(cexec "$HOST_A" curl -sf --max-time 5 "$HOST_B_HTTP_URL" 2>&1)"; then
    echo "HTTP response (via ${IF_PRIMARY}): ${curl_out}"
  else
    echo "HTTP error: ${curl_out}"
    errors+=("post-failback curl -sf ${HOST_B_HTTP_URL} failed")
  fi

  local post_sas_a post_sas_b post_a1 post_a2 post_b1 post_b2
  post_sas_a="$(get_sas "$GW_A")"
  post_sas_b="$(get_sas "$GW_B")"
  post_a1="$(get_child_counters "$post_sas_a" "$CHILD_PRIMARY")"
  post_a2="$(get_child_counters "$post_sas_a" "$CHILD_STANDBY")"
  post_b1="$(get_child_counters "$post_sas_b" "$CHILD_PRIMARY")"
  post_b2="$(get_child_counters "$post_sas_b" "$CHILD_STANDBY")"

  echo "--- ${GW_A}: swanctl --list-sas (post-failback traffic) ---"
  echo "$post_sas_a"
  echo "--- ${GW_B}: swanctl --list-sas (post-failback traffic) ---"
  echo "$post_sas_b"

  info "Post-failback counter deltas:"
  info "  ${GW_A} ${CHILD_PRIMARY}: $(format_counters "$pre_a1") -> $(format_counters "$post_a1")"
  info "  ${GW_A} ${CHILD_STANDBY}: $(format_counters "$pre_a2") -> $(format_counters "$post_a2")"
  info "  ${GW_B} ${CHILD_PRIMARY}: $(format_counters "$pre_b1") -> $(format_counters "$post_b1")"
  info "  ${GW_B} ${CHILD_STANDBY}: $(format_counters "$pre_b2") -> $(format_counters "$post_b2")"

  ike_is_established "$post_sas_a" "$IKE_PRIMARY" || errors+=("${GW_A} ${IKE_PRIMARY} not ESTABLISHED")
  child_is_installed "$post_sas_a" "$CHILD_PRIMARY" || errors+=("${GW_A} ${CHILD_PRIMARY} not INSTALLED")
  ike_is_established "$post_sas_b" "$IKE_PRIMARY" || errors+=("${GW_B} ${IKE_PRIMARY} not ESTABLISHED")
  child_is_installed "$post_sas_b" "$CHILD_PRIMARY" || errors+=("${GW_B} ${CHILD_PRIMARY} not INSTALLED")
  counters_increased "$pre_a1" "$post_a1" || errors+=("${GW_A} ${CHILD_PRIMARY} counters did not increase after failback")
  counters_increased "$pre_b1" "$post_b1" || errors+=("${GW_B} ${CHILD_PRIMARY} counters did not increase after failback")
  counters_unchanged "$pre_a2" "$post_a2" || errors+=("${GW_A} ${CHILD_STANDBY} unexpectedly carried traffic after failback")
  counters_unchanged "$pre_b2" "$post_b2" || errors+=("${GW_B} ${CHILD_STANDBY} unexpectedly carried traffic after failback")

  if [[ "${#errors[@]}" -eq 0 ]]; then
    pass_check "$label" "Failback=${FAILBACK_SEC}; ${CHILD_PRIMARY} active & incremented, ${CHILD_STANDBY} idle"
    return 0
  else
    fail_check "$label" "$(IFS='; '; echo "${errors[*]}")"
    return 1
  fi
}

# --- Check 6: Clean Teardown & Reproducibility ---
run_check_6() {
  local label="Check 6: Clean teardown & reproducibility"
  section "$label"

  local start_ms
  start_ms="$(now_ms)"

  info "Running: docker compose down -v --remove-orphans"
  docker compose down -v --remove-orphans

  info "Running: docker compose up -d"
  docker compose up -d

  if ! wait_for_lab_ready "$READY_TIMEOUT"; then
    fail_check "$label" "Clean bring-up did not become ready within ${READY_TIMEOUT}s"
    return 1
  fi
  CHECK6_READY_SEC="$(elapsed_sec "$start_ms" "$(now_ms)")s"

  local ok=1
  verify_check_1 "Check 6.1 (Repro): Tunnels UP + 0 counters" || ok=0
  verify_check_2 "Check 6.2 (Repro): FRR preferred routing" || ok=0
  verify_check_3 "Check 6.3 (Repro): Traffic over xfrm1" || ok=0

  if [[ "$ok" -eq 1 ]]; then
    pass_check "$label" "Clean down/up (${CHECK6_READY_SEC}) + Checks 1-3 all PASSED"
    return 0
  else
    fail_check "$label" "One or more reproducibility sub-checks (6.1-6.3) FAILED"
    return 1
  fi
}

# --- Summary Table ---
print_summary() {
  section "TEST SUMMARY"
  printf '%-44s | %-4s | %s\n' "Check" "Res" "Details"
  printf '%s\n' "---------------------------------------------+------+-------------------------------------------"
  local row
  for row in "${SUMMARY_ROWS[@]}"; do
    printf '%s\n' "$row"
  done
  printf '%s\n' "---------------------------------------------+------+-------------------------------------------"
  printf 'Measured Timings:\n'
  printf '  - Failover FRR reconvergence : %s (timeout: %ss)\n' "$FAILOVER_FRR_SEC" "$FAILOVER_TIMEOUT"
  printf '  - Failover traffic recovery  : %s\n' "$FAILOVER_TRAFFIC_SEC"
  printf '  - Failover ping loss window  : %s\n' "$FAILOVER_PING_LOSS"
  printf '  - Failback recovery          : %s (timeout: %ss)\n' "$FAILBACK_SEC" "$FAILBACK_TIMEOUT"
  printf '  - Clean bring-up readiness   : %s\n' "$CHECK6_READY_SEC"
  printf '\nTotals: PASS=%d  FAIL=%d\n' "$PASS_COUNT" "$FAIL_COUNT"
  hr
}

# --- Main ---
main() {
  section "strongSwan IPsec + FRR Dual-Tunnel Failover Lab Verification"
  info "Repository: ${REPO_ROOT}"

  ensure_stack_running

  verify_no_host_ports || true
  verify_check_1 "Check 1: Tunnels ESTABLISHED + 0 counters" || true
  verify_check_2 "Check 2: FRR preferred routing (xfrm1)" || true
  verify_check_3 "Check 3: Traffic over preferred tunnel" || true
  run_check_4 || true
  run_check_5 || true
  run_check_6 || true

  print_summary

  if [[ "$FAIL_COUNT" -eq 0 ]]; then
    echo "ALL CHECKS PASSED."
    exit 0
  else
    echo "SOME CHECKS FAILED (${FAIL_COUNT} failed)." >&2
    exit 1
  fi
}

main "$@"
