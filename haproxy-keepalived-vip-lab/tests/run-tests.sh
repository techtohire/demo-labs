#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

PROJECT_NAME="haproxy-keepalived-vip-lab"
VIP="10.88.10.100"
VIP_URL="http://${VIP}/"
HAPROXY_SOCK="/var/run/haproxy.sock"

CONVERGE_TIMEOUT=30
FAILOVER_TIMEOUT=15
FAILBACK_TIMEOUT=15

EXPECTED_SERVICES=("lb1" "lb2" "web1" "web2" "client")

# Shared state populated across checks
ACTIVE_LB=""
STANDBY_LB=""
LAST_HTTP_CODE=""
LAST_LB_NODE=""
LAST_BACKEND=""
LAST_BODY=""

# Summary table tracking
SUMMARY_CHECKS=()
SUMMARY_STATUS=()
SUMMARY_DETAILS=()

now_ms() {
  date +%s%3N
}

format_ms_to_sec() {
  awk -v ms="$1" 'BEGIN { printf "%.3f", ms / 1000 }'
}

print_header() {
  local title="$1"
  echo ""
  echo "======================================================================"
  echo "  ${title}"
  echo "======================================================================"
}

record_summary() {
  local name="$1"
  local status="$2"
  local detail="$3"
  SUMMARY_CHECKS+=("$name")
  SUMMARY_STATUS+=("$status")
  SUMMARY_DETAILS+=("$detail")
}

fail_check() {
  local label="$1"
  local reason="$2"
  echo "[FAIL] ${label}: ${reason}" >&2
  exit 1
}

node_has_vip() {
  local lb_node="$1"
  local addrs
  addrs="$(docker compose exec -T "$lb_node" ip -4 addr show 2>/dev/null || true)"
  grep -Fq "inet ${VIP}/" <<< "$addrs"
}

node_vip_line() {
  local lb_node="$1"
  local line
  line="$(docker compose exec -T "$lb_node" ip -4 addr show 2>/dev/null | grep -F "inet ${VIP}/" | sed 's/^[[:space:]]*//' || true)"
  if [[ -n "$line" ]]; then
    echo "$line"
  else
    echo "(no VIP ${VIP})"
  fi
}

get_haproxy_backend_status() {
  local lb_node="$1"
  local server_name="$2"
  local stats_csv
  if ! stats_csv="$(docker compose exec -T "$lb_node" sh -c "echo 'show stat' | socat stdio ${HAPROXY_SOCK}" 2>/dev/null)"; then
    return 1
  fi
  awk -F',' -v srv="$server_name" '
    NR == 1 {
      for (i = 1; i <= NF; i++) {
        if ($i == "status") { status_col = i; break }
      }
      next
    }
    $2 == srv && status_col > 0 {
      print $status_col
      found = 1
      exit
    }
    END {
      if (!found) exit 1
    }
  ' <<< "$stats_csv"
}

fetch_vip() {
  local connect_timeout="${1:-2}"
  local max_time="${2:-2}"
  local raw status_line

  LAST_HTTP_CODE=""
  LAST_LB_NODE=""
  LAST_BACKEND=""
  LAST_BODY=""

  if ! raw="$(docker compose exec -T client curl -fsS -i --connect-timeout "$connect_timeout" --max-time "$max_time" "$VIP_URL" 2>/dev/null)"; then
    return 1
  fi

  raw="$(tr -d '\r' <<< "$raw")"
  status_line="$(head -n 1 <<< "$raw")"
  LAST_HTTP_CODE="$(awk '{print $2}' <<< "$status_line")"
  LAST_LB_NODE="$(awk -F':' '
    /^$/ { exit }
    tolower($1) == "x-lb-node" {
      val = $2
      sub(/^[[:space:]]+/, "", val)
      sub(/[[:space:]]+$/, "", val)
      print val
      exit
    }
  ' <<< "$raw")"
  LAST_BODY="$(awk 'in_body { print } /^$/ && !in_body { in_body = 1 }' <<< "$raw")"
  LAST_BACKEND="$(grep -oE 'backend=web[12]' <<< "$LAST_BODY" | head -n 1 || true)"
  return 0
}

all_services_running() {
  local running svc
  running="$(docker compose ps --status running --services 2>/dev/null || true)"
  for svc in "${EXPECTED_SERVICES[@]}"; do
    if ! grep -qx "$svc" <<< "$running"; then
      return 1
    fi
  done
  return 0
}

assert_zero_published_ports() {
  local label="$1"
  local cids cid cname net_ports host_ports count=0 violations=0

  cids="$(docker compose ps -a -q)"
  if [[ -z "$cids" ]]; then
    fail_check "$label" "No containers found for project ${PROJECT_NAME}"
  fi

  while IFS= read -r cid; do
    [[ -z "$cid" ]] && continue
    count=$((count + 1))
    cname="$(docker inspect --format '{{.Name}}' "$cid" | sed 's#^/##')"
    net_ports="$(docker inspect --format '{{range $p, $conf := .NetworkSettings.Ports}}{{if $conf}}{{range $conf}}{{if .HostPort}}{{$p}}->{{.HostIp}}:{{.HostPort}} {{end}}{{end}}{{end}}{{end}}' "$cid")"
    host_ports="$(docker inspect --format '{{range $p, $conf := .HostConfig.PortBindings}}{{if $conf}}{{range $conf}}{{if .HostPort}}{{$p}}->{{.HostIp}}:{{.HostPort}} {{end}}{{end}}{{end}}{{end}}' "$cid")"
    if [[ -n "$net_ports" || -n "$host_ports" ]]; then
      echo "  [ERROR] ${cname} exposes host ports: NetworkSettings.Ports='${net_ports}' HostConfig.PortBindings='${host_ports}'" >&2
      violations=$((violations + 1))
    else
      echo "  - ${cname}: 0 published host ports"
    fi
  done <<< "$cids"

  if (( count < ${#EXPECTED_SERVICES[@]} )); then
    fail_check "$label" "Expected at least ${#EXPECTED_SERVICES[@]} containers, found ${count}"
  fi
  if (( violations > 0 )); then
    fail_check "$label" "${violations} container(s) have published host ports (must be zero)"
  fi
}

# ----------------------------------------------------------------------
# Check 1 — Stack converges
# ----------------------------------------------------------------------
run_check_1() {
  local label="${1:-Check 1}"
  local record="${2:-1}"

  print_header "${label}: Stack converges (HAProxy backends UP + zero host ports)"

  if ! all_services_running; then
    echo "  Stack is not fully up; starting services with 'docker compose up -d'..."
    docker compose up -d
  fi

  local start_s deadline_s elapsed_s
  start_s="$(date +%s)"
  deadline_s=$((start_s + CONVERGE_TIMEOUT))

  local converged=0
  local stable_polls=0
  local prev_holder=""
  local vip_holder=""
  local standby=""
  local w1_status="" w2_status=""
  local sw1_status="" sw2_status=""

  echo "  Waiting up to ${CONVERGE_TIMEOUT}s for all 5 services, single VIP owner, and HAProxy backends UP..."
  while true; do
    if all_services_running; then
      local lb1_vip=0 lb2_vip=0
      if node_has_vip lb1; then lb1_vip=1; fi
      if node_has_vip lb2; then lb2_vip=1; fi

      if (( lb1_vip == 1 && lb2_vip == 0 )); then
        vip_holder="lb1"
        standby="lb2"

        w1_status="$(get_haproxy_backend_status "$vip_holder" "web1" || true)"
        w2_status="$(get_haproxy_backend_status "$vip_holder" "web2" || true)"
        sw1_status="$(get_haproxy_backend_status "$standby" "web1" || true)"
        sw2_status="$(get_haproxy_backend_status "$standby" "web2" || true)"

        if [[ "$w1_status" == "UP" && "$w2_status" == "UP" && "$sw1_status" == "UP" && "$sw2_status" == "UP" ]]; then
          if [[ "$vip_holder" == "$prev_holder" ]]; then
            stable_polls=$((stable_polls + 1))
          else
            prev_holder="$vip_holder"
            stable_polls=1
          fi
          if (( stable_polls >= 2 )); then
            converged=1
            break
          fi
        else
          stable_polls=0
        fi
      else
        stable_polls=0
      fi
    fi

    if (( $(date +%s) >= deadline_s )); then
      break
    fi
    sleep 1
  done

  elapsed_s=$(( $(date +%s) - start_s ))
  if (( converged != 1 )); then
    fail_check "$label" "Stack did not converge within ${CONVERGE_TIMEOUT}s (holder='${vip_holder}', web1='${w1_status}', web2='${w2_status}')"
  fi

  echo "  Converged in ${elapsed_s}s:"
  echo "  - VIP-holding LB (${vip_holder}) HAProxy stats: web1=${w1_status}, web2=${w2_status}"
  echo "  - Standby LB (${standby}) HAProxy stats: web1=${sw1_status}, web2=${sw2_status}"
  echo "  Verifying zero published host ports across all project containers:"
  assert_zero_published_ports "$label"

  local detail="web1=UP, web2=UP on ${vip_holder} (${elapsed_s}s); 0 host ports"
  echo "[PASS] ${label}: ${detail}"
  if (( record == 1 )); then
    record_summary "1. Stack converges" "PASS" "$detail"
  fi
}

# ----------------------------------------------------------------------
# Check 2 — VIP ownership
# ----------------------------------------------------------------------
run_check_2() {
  local label="${1:-Check 2}"
  local record="${2:-1}"

  print_header "${label}: VIP ownership (single holder, no split-brain, HTTP 200 via VIP)"

  local lb1_vip=0 lb2_vip=0 holders=0
  if node_has_vip lb1; then lb1_vip=1; fi
  if node_has_vip lb2; then lb2_vip=1; fi
  holders=$((lb1_vip + lb2_vip))

  echo "  lb1 VIP check: $(node_vip_line lb1)"
  echo "  lb2 VIP check: $(node_vip_line lb2)"

  if (( holders == 0 )); then
    fail_check "$label" "Neither lb1 nor lb2 holds VIP ${VIP}"
  elif (( holders > 1 )); then
    fail_check "$label" "SPLIT-BRAIN DETECTED: both lb1 and lb2 hold VIP ${VIP}"
  fi

  if (( lb1_vip == 1 )); then
    ACTIVE_LB="lb1"
    STANDBY_LB="lb2"
  else
    ACTIVE_LB="lb2"
    STANDBY_LB="lb1"
  fi
  echo "  Active VIP holder: ${ACTIVE_LB} (standby: ${STANDBY_LB})"

  if ! fetch_vip 2 2; then
    fail_check "$label" "Client request to ${VIP_URL} failed"
  fi
  if [[ "$LAST_HTTP_CODE" != "200" ]]; then
    fail_check "$label" "Expected HTTP 200 from ${VIP_URL}, got '${LAST_HTTP_CODE}'"
  fi
  if [[ "$LAST_BACKEND" != "backend=web1" && "$LAST_BACKEND" != "backend=web2" ]]; then
    fail_check "$label" "Expected backend=web1 or backend=web2 in body, got '${LAST_BODY}'"
  fi
  if [[ "$LAST_LB_NODE" != "$ACTIVE_LB" ]]; then
    fail_check "$label" "Expected X-LB-Node '${ACTIVE_LB}', got '${LAST_LB_NODE}'"
  fi

  local detail="VIP on ${ACTIVE_LB} only; HTTP 200 (${LAST_BACKEND}, X-LB-Node=${LAST_LB_NODE})"
  echo "  Client VIP probe: HTTP ${LAST_HTTP_CODE} | X-LB-Node=${LAST_LB_NODE} | ${LAST_BACKEND}"
  echo "[PASS] ${label}: ${detail}"
  if (( record == 1 )); then
    record_summary "2. VIP ownership" "PASS" "$detail"
  fi
}

# ----------------------------------------------------------------------
# Check 3 — Load balancing
# ----------------------------------------------------------------------
run_check_3() {
  local label="${1:-Check 3}"
  local record="${2:-1}"

  print_header "${label}: Load balancing (10 sequential VIP requests across web1 & web2)"

  local i web1_count=0 web2_count=0
  for i in $(seq 1 10); do
    if ! fetch_vip 2 2; then
      fail_check "$label" "Request ${i}/10 to ${VIP_URL} failed"
    fi
    if [[ "$LAST_HTTP_CODE" != "200" ]]; then
      fail_check "$label" "Request ${i}/10 returned HTTP '${LAST_HTTP_CODE}' (expected 200)"
    fi
    case "$LAST_BACKEND" in
      backend=web1) web1_count=$((web1_count + 1)) ;;
      backend=web2) web2_count=$((web2_count + 1)) ;;
      *) fail_check "$label" "Request ${i}/10 missing valid backend identity (body: '${LAST_BODY}')" ;;
    esac
    echo "  Request ${i}/10: HTTP ${LAST_HTTP_CODE} | X-LB-Node=${LAST_LB_NODE} | ${LAST_BACKEND}"
  done

  echo "  Backend counts: web1=${web1_count}, web2=${web2_count}"
  if (( web1_count == 0 || web2_count == 0 )); then
    fail_check "$label" "Expected traffic to hit both web1 and web2, got web1=${web1_count}, web2=${web2_count}"
  fi

  local detail="10/10 HTTP 200 (web1=${web1_count}, web2=${web2_count})"
  echo "[PASS] ${label}: ${detail}"
  if (( record == 1 )); then
    record_summary "3. Load balancing" "PASS" "$detail"
  fi
}

# ----------------------------------------------------------------------
# Check 4 — Failover (centerpiece)
# ----------------------------------------------------------------------
run_check_4() {
  local label="Check 4"

  print_header "${label}: Failover (kill ${ACTIVE_LB}, assert ${STANDBY_LB} takes VIP within ${FAILOVER_TIMEOUT}s)"

  if [[ -z "$ACTIVE_LB" || -z "$STANDBY_LB" ]]; then
    fail_check "$label" "ACTIVE_LB/STANDBY_LB not set (Check 2 must run first)"
  fi

  echo "  Killing VIP-holding container '${ACTIVE_LB}'..."
  local kill_ms deadline_ms
  kill_ms="$(now_ms)"
  deadline_ms=$((kill_ms + FAILOVER_TIMEOUT * 1000))
  docker compose kill "$ACTIVE_LB"

  local vip_seen=0
  local vip_takeover_ms=0
  local recovered=0
  local failover_ms=0

  while true; do
    if node_has_vip "$STANDBY_LB"; then
      if (( vip_seen == 0 )); then
        vip_seen=1
        vip_takeover_ms=$(( $(now_ms) - kill_ms ))
        echo "  VIP ${VIP} detected on ${STANDBY_LB} at +${vip_takeover_ms} ms ($(format_ms_to_sec "$vip_takeover_ms") s)"
      fi

      if fetch_vip 1 2 \
        && [[ "$LAST_HTTP_CODE" == "200" ]] \
        && [[ "$LAST_LB_NODE" == "$STANDBY_LB" ]] \
        && [[ "$LAST_BACKEND" == "backend=web1" || "$LAST_BACKEND" == "backend=web2" ]]; then
        failover_ms=$(( $(now_ms) - kill_ms ))
        recovered=1
        break
      fi
    fi

    if (( $(now_ms) >= deadline_ms )); then
      break
    fi
    sleep 0.2
  done

  if (( recovered != 1 )); then
    fail_check "$label" "Failover to ${STANDBY_LB} did not complete within ${FAILOVER_TIMEOUT}s (vip_seen=${vip_seen}, last_code='${LAST_HTTP_CODE}', last_lb='${LAST_LB_NODE}', last_backend='${LAST_BACKEND}')"
  fi
  if (( failover_ms > FAILOVER_TIMEOUT * 1000 )); then
    fail_check "$label" "Failover took ${failover_ms} ms, exceeding ${FAILOVER_TIMEOUT}s window"
  fi

  local failover_sec
  failover_sec="$(format_ms_to_sec "$failover_ms")"
  echo "  ${STANDBY_LB} VIP state: $(node_vip_line "$STANDBY_LB")"
  echo "  First post-failover response: HTTP ${LAST_HTTP_CODE} | X-LB-Node=${LAST_LB_NODE} | ${LAST_BACKEND}"
  echo "  Measured failover time: ${failover_ms} ms (${failover_sec} s) [limit: ${FAILOVER_TIMEOUT}s]"

  local detail="${ACTIVE_LB} -> ${STANDBY_LB} in ${failover_ms} ms (${failover_sec} s)"
  echo "[PASS] ${label}: ${detail}"
  record_summary "4. Failover" "PASS" "$detail"
}

# ----------------------------------------------------------------------
# Check 5 — Service continuity
# ----------------------------------------------------------------------
run_check_5() {
  local label="Check 5"

  print_header "${label}: Service continuity (10 requests via ${STANDBY_LB}, zero manual steps)"

  local i web1_count=0 web2_count=0
  for i in $(seq 1 10); do
    if ! fetch_vip 2 2; then
      fail_check "$label" "Post-failover request ${i}/10 to ${VIP_URL} failed"
    fi
    if [[ "$LAST_HTTP_CODE" != "200" ]]; then
      fail_check "$label" "Post-failover request ${i}/10 returned HTTP '${LAST_HTTP_CODE}' (expected 200)"
    fi
    if [[ "$LAST_LB_NODE" != "$STANDBY_LB" ]]; then
      fail_check "$label" "Post-failover request ${i}/10 served by '${LAST_LB_NODE}' (expected '${STANDBY_LB}')"
    fi
    case "$LAST_BACKEND" in
      backend=web1) web1_count=$((web1_count + 1)) ;;
      backend=web2) web2_count=$((web2_count + 1)) ;;
      *) fail_check "$label" "Post-failover request ${i}/10 missing valid backend identity (body: '${LAST_BODY}')" ;;
    esac
    echo "  Request ${i}/10: HTTP ${LAST_HTTP_CODE} | X-LB-Node=${LAST_LB_NODE} | ${LAST_BACKEND}"
  done

  echo "  Post-failover backend counts: web1=${web1_count}, web2=${web2_count} (all served by ${STANDBY_LB})"
  if (( web1_count == 0 || web2_count == 0 )); then
    fail_check "$label" "Expected post-failover traffic to hit both web1 and web2, got web1=${web1_count}, web2=${web2_count}"
  fi

  local detail="10/10 HTTP 200 via ${STANDBY_LB} (web1=${web1_count}, web2=${web2_count})"
  echo "[PASS] ${label}: ${detail}"
  record_summary "5. Service continuity" "PASS" "$detail"
}

# ----------------------------------------------------------------------
# Check 6 — Failback behavior (VRRP preemption to lb1)
# ----------------------------------------------------------------------
run_check_6() {
  local label="Check 6"

  print_header "${label}: Failback behavior (restart ${ACTIVE_LB}, assert VRRP preemption to lb1)"

  echo "  Restarting killed container '${ACTIVE_LB}'..."
  local start_ms deadline_ms
  start_ms="$(now_ms)"
  deadline_ms=$((start_ms + FAILBACK_TIMEOUT * 1000))
  docker compose start "$ACTIVE_LB"

  local failback_ok=0
  local failback_ms=0

  while true; do
    if node_has_vip lb1 && ! node_has_vip lb2; then
      if fetch_vip 1 2 \
        && [[ "$LAST_HTTP_CODE" == "200" ]] \
        && [[ "$LAST_LB_NODE" == "lb1" ]] \
        && [[ "$LAST_BACKEND" == "backend=web1" || "$LAST_BACKEND" == "backend=web2" ]]; then
        failback_ms=$(( $(now_ms) - start_ms ))
        failback_ok=1
        break
      fi
    fi

    if (( $(now_ms) >= deadline_ms )); then
      break
    fi
    sleep 0.2
  done

  if (( failback_ok != 1 )); then
    fail_check "$label" "Failback to lb1 did not complete within ${FAILBACK_TIMEOUT}s (lb1='$(node_vip_line lb1)', lb2='$(node_vip_line lb2)', last_lb='${LAST_LB_NODE}')"
  fi
  if (( failback_ms > FAILBACK_TIMEOUT * 1000 )); then
    fail_check "$label" "Failback took ${failback_ms} ms, exceeding ${FAILBACK_TIMEOUT}s window"
  fi

  # Re-verify strictly 1 VIP holder (no split-brain)
  local lb1_vip=0 lb2_vip=0
  if node_has_vip lb1; then lb1_vip=1; fi
  if node_has_vip lb2; then lb2_vip=1; fi
  if (( lb1_vip != 1 || lb2_vip != 0 )); then
    fail_check "$label" "Post-failback VIP ownership invalid (lb1=${lb1_vip}, lb2=${lb2_vip})"
  fi

  local failback_sec
  failback_sec="$(format_ms_to_sec "$failback_ms")"
  echo "  lb1 VIP check: $(node_vip_line lb1)"
  echo "  lb2 VIP check: $(node_vip_line lb2)"
  echo "  Client VIP probe: HTTP ${LAST_HTTP_CODE} | X-LB-Node=${LAST_LB_NODE} | ${LAST_BACKEND}"
  echo "  Measured failback time: ${failback_ms} ms (${failback_sec} s) [limit: ${FAILBACK_TIMEOUT}s]"

  local detail="lb1 reclaimed VIP in ${failback_ms} ms (${failback_sec} s); lb2 released; HTTP 200 via lb1"
  echo "[PASS] ${label}: ${detail}"
  record_summary "6. Failback behavior" "PASS" "$detail"
}

run_make_clean() {
  if command -v make >/dev/null 2>&1; then
    echo "  Running 'make clean'..."
    make clean
  else
    echo "  'make' not installed on host; running Makefile 'clean' recipe: docker compose down -v --remove-orphans"
    docker compose down -v --remove-orphans
  fi
}

run_make_up() {
  if command -v make >/dev/null 2>&1; then
    echo "  Running 'make up'..."
    make up
  else
    echo "  'make' not installed on host; running Makefile 'up' recipe: docker compose up -d --build"
    docker compose up -d --build
  fi
}

# ----------------------------------------------------------------------
# Check 7 — Clean teardown and reproducibility
# ----------------------------------------------------------------------
run_check_7() {
  local label="Check 7"

  print_header "${label}: Clean teardown (make clean) and fresh reproducibility (make up + Checks 1-3)"

  run_make_clean

  local remaining_label remaining_compose
  remaining_label="$(docker ps -aq --filter "label=com.docker.compose.project=${PROJECT_NAME}")"
  remaining_compose="$(docker compose ps -a -q)"
  if [[ -n "$remaining_label" || -n "$remaining_compose" ]]; then
    fail_check "$label" "Containers remain after clean teardown: label='${remaining_label}' compose='${remaining_compose}'"
  fi
  echo "  Verified: 0 containers remain for project ${PROJECT_NAME}."

  run_make_up

  echo "  Re-running Checks 1, 2, and 3 fresh..."
  run_check_1 "Check 7 -> Re-run Check 1" 0
  run_check_2 "Check 7 -> Re-run Check 2" 0
  run_check_3 "Check 7 -> Re-run Check 3" 0

  local detail="0 containers after clean teardown; fresh up + Checks 1-3 all passed"
  echo ""
  echo "[PASS] ${label}: ${detail}"
  record_summary "7. Clean teardown & repro" "PASS" "$detail"
}

print_summary_table() {
  local i
  echo ""
  echo "======================================================================"
  echo "  TEST SUMMARY"
  echo "======================================================================"
  printf "  %-28s | %-6s | %s\n" "CHECK" "STATUS" "DETAILS"
  echo "  -----------------------------+--------+---------------------------------------------"
  for i in "${!SUMMARY_CHECKS[@]}"; do
    printf "  %-28s | %-6s | %s\n" "${SUMMARY_CHECKS[$i]}" "${SUMMARY_STATUS[$i]}" "${SUMMARY_DETAILS[$i]}"
  done
  echo "======================================================================"
  echo "  ALL 7 CHECKS PASSED"
  echo "======================================================================"
}

main() {
  echo "HAProxy + Keepalived VIP Failover Lab — Automated Verification Suite"
  echo "Project: ${PROJECT_NAME} | VIP: ${VIP} | Timestamp: $(date -u '+%Y-%m-%dT%H:%M:%SZ')"

  run_check_1 "Check 1" 1
  run_check_2 "Check 2" 1
  run_check_3 "Check 3" 1
  run_check_4
  run_check_5
  run_check_6
  run_check_7

  print_summary_table
}

main "$@"
