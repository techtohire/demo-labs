#!/usr/bin/env bash
set -uo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LAB_SH="${ROOT_DIR}/scripts/lab.sh"

ALL_CONTAINERS=(
  kea-lab-bind9
  kea-lab-kea
  kea-lab-kea-ddns
  kea-lab-client-dynamic
  kea-lab-client-reserved
)
SERVER_CONTAINERS=(
  kea-lab-bind9
  kea-lab-kea
  kea-lab-kea-ddns
)

DNS_SERVER_IP="10.200.60.10"
DYNAMIC_POOL_MIN=100
DYNAMIC_POOL_MAX=150
RESERVED_IP="10.200.60.50"
RESERVED_MAC="02:42:0a:c8:3c:50"
POLL_TIMEOUT="${LAB_DNS_POLL_TIMEOUT:-20}"

PASS_COUNT=0
FAIL_COUNT=0
DYNAMIC_LEASE_IP=""

section() {
  printf '\n====================================================================\n'
  printf '%s\n' "$*"
  printf '====================================================================\n'
}

info() {
  printf '  %s\n' "$*"
}

record_pass() {
  PASS_COUNT=$((PASS_COUNT + 1))
  printf '[PASS] %s\n' "$*"
}

record_fail() {
  FAIL_COUNT=$((FAIL_COUNT + 1))
  printf '[FAIL] %s\n' "$*"
}

stack_is_ready() {
  local c status health
  for c in "${ALL_CONTAINERS[@]}"; do
    status="$(docker inspect -f '{{.State.Status}}' "$c" 2>/dev/null || echo "missing")"
    if [ "$status" != "running" ]; then
      return 1
    fi
  done
  for c in "${SERVER_CONTAINERS[@]}"; do
    health="$(docker inspect -f '{{.State.Health.Status}}' "$c" 2>/dev/null || echo "none")"
    if [ "$health" != "healthy" ]; then
      return 1
    fi
  done
  return 0
}

ensure_stack_up() {
  if stack_is_ready; then
    info "Lab stack is already running and healthy."
  else
    info "Lab stack is not fully up; starting via ./scripts/lab.sh up..."
    if ! "$LAB_SH" up; then
      echo "ERROR: Failed to start lab stack via ${LAB_SH} up" >&2
      exit 1
    fi
  fi
}

parse_env_var() {
  local content="$1"
  local key="$2"
  printf '%s\n' "$content" | awk -F= -v k="$key" '$1 == k { sub(/^[^=]*=/, ""); print; exit }' | tr -d '\r'
}

is_in_dynamic_pool() {
  local ip="$1"
  if [[ "$ip" =~ ^10\.200\.60\.([0-9]{1,3})$ ]]; then
    local last_octet="${BASH_REMATCH[1]}"
    if (( 10#$last_octet >= DYNAMIC_POOL_MIN && 10#$last_octet <= DYNAMIC_POOL_MAX )); then
      return 0
    fi
  fi
  return 1
}

poll_dig_short() {
  local container="$1"
  local expected="$2"
  shift 2
  local i=0
  local out=""
  while [ "$i" -le "$POLL_TIMEOUT" ]; do
    out="$(docker exec "$container" dig +short +time=2 +tries=1 "$@" 2>/dev/null | tr -d '\r' | sed '/^$/d')"
    if [ "$out" = "$expected" ]; then
      printf '%s\n' "$out"
      return 0
    fi
    sleep 1
    i=$((i + 1))
  done
  printf '%s\n' "$out"
  return 1
}

poll_dig_nxdomain() {
  local container="$1"
  shift
  local i=0
  local full=""
  local short=""
  while [ "$i" -le "$POLL_TIMEOUT" ]; do
    full="$(docker exec "$container" dig +time=2 +tries=1 "$@" 2>/dev/null | tr -d '\r')"
    short="$(docker exec "$container" dig +short +time=2 +tries=1 "$@" 2>/dev/null | tr -d '\r' | sed '/^$/d')"
    if printf '%s\n' "$full" | grep -q 'status: NXDOMAIN' && [ -z "$short" ]; then
      printf '%s\n' "$full" | grep -E 'status:|;; QUESTION SECTION:' -A 1 | head -n 4
      return 0
    fi
    sleep 1
    i=$((i + 1))
  done
  printf '%s\n' "$full" | grep -E 'status:|;; ANSWER SECTION:' -A 2 | head -n 6
  return 1
}

verify_kea_active_lease() {
  local expected_ip="$1"
  local expected_mac="${2:-}"
  local csv header latest valid_lifetime state hwaddr

  csv="$(docker exec kea-lab-kea cat /var/lib/kea/kea-leases4.csv 2>/dev/null | tr -d '\r')"
  if [ -z "$csv" ]; then
    info "ERROR: /var/lib/kea/kea-leases4.csv is empty or unreadable"
    return 1
  fi

  header="$(printf '%s\n' "$csv" | head -n 1)"
  latest="$(printf '%s\n' "$csv" | awk -F, -v ip="$expected_ip" 'NR > 1 && $1 == ip { line = $0 } END { print line }')"

  info "Kea lease CSV header: ${header}"
  if [ -z "$latest" ]; then
    info "ERROR: No lease record found for ${expected_ip} in /var/lib/kea/kea-leases4.csv"
    return 1
  fi
  info "Kea lease CSV latest: ${latest}"

  hwaddr="$(printf '%s\n' "$latest" | awk -F, '{ print tolower($2) }')"
  valid_lifetime="$(printf '%s\n' "$latest" | awk -F, '{ print $4 }')"
  state="$(printf '%s\n' "$latest" | awk -F, '{ print $10 }')"

  if ! [[ "$valid_lifetime" =~ ^[0-9]+$ ]] || (( valid_lifetime <= 0 )); then
    info "ERROR: Lease for ${expected_ip} is not active (valid_lifetime=${valid_lifetime})"
    return 1
  fi
  if [ "$state" != "0" ]; then
    info "ERROR: Lease for ${expected_ip} has non-active state=${state}"
    return 1
  fi
  if [ -n "$expected_mac" ] && [ "$hwaddr" != "${expected_mac,,}" ]; then
    info "ERROR: Lease MAC mismatch for ${expected_ip}: got ${hwaddr}, expected ${expected_mac}"
    return 1
  fi
  return 0
}

# ---------------------------------------------------------------------------
# Reusable verification steps (used by Checks 2-4 and re-run cleanly in Check 6)
# ---------------------------------------------------------------------------

verify_dynamic_lease_step() {
  local ok=0
  local acquire_out lease_env resolv_conf lease_ip lease_dns

  info "Running 'lab-dhcp acquire' in kea-lab-client-dynamic..."
  if ! acquire_out="$(docker exec kea-lab-client-dynamic lab-dhcp acquire 2>&1)"; then
    info "ERROR: lab-dhcp acquire failed:"
    printf '%s\n' "$acquire_out" | sed 's/^/    /'
    return 1
  fi
  info "lab-dhcp acquire output:"
  printf '%s\n' "$acquire_out" | sed 's/^/    /'

  lease_env="$(docker exec kea-lab-client-dynamic cat /tmp/lease.env 2>/dev/null || true)"
  resolv_conf="$(docker exec kea-lab-client-dynamic cat /etc/resolv.conf 2>/dev/null || true)"

  lease_ip="$(parse_env_var "$lease_env" "LEASE_IP")"
  lease_dns="$(parse_env_var "$lease_env" "LEASE_DNS")"
  DYNAMIC_LEASE_IP="$lease_ip"

  info "/etc/resolv.conf in kea-lab-client-dynamic:"
  printf '%s\n' "$resolv_conf" | sed 's/^/    /'

  if is_in_dynamic_pool "$lease_ip"; then
    info "Verified LEASE_IP=${lease_ip} is inside dynamic pool 10.200.60.${DYNAMIC_POOL_MIN}-10.200.60.${DYNAMIC_POOL_MAX}."
  else
    info "ERROR: LEASE_IP='${lease_ip}' is NOT inside 10.200.60.${DYNAMIC_POOL_MIN}-10.200.60.${DYNAMIC_POOL_MAX}"
    ok=1
  fi

  if [ "$lease_dns" = "$DNS_SERVER_IP" ]; then
    info "Verified /tmp/lease.env LEASE_DNS=${lease_dns}."
  else
    info "ERROR: /tmp/lease.env LEASE_DNS='${lease_dns}' (expected ${DNS_SERVER_IP})"
    ok=1
  fi

  if printf '%s\n' "$resolv_conf" | grep -Eq "^nameserver[[:space:]]+${DNS_SERVER_IP//./\\.}$"; then
    info "Verified /etc/resolv.conf contains nameserver ${DNS_SERVER_IP}."
  else
    info "ERROR: /etc/resolv.conf missing 'nameserver ${DNS_SERVER_IP}'"
    ok=1
  fi

  if ! verify_kea_active_lease "$lease_ip"; then
    ok=1
  fi

  return "$ok"
}

verify_dynamic_dns_step() {
  local ok=0
  local fwd_auth fwd_default rev_ptr fwd_answer rev_answer

  if [ -z "$DYNAMIC_LEASE_IP" ]; then
    info "ERROR: No dynamic leased IP recorded from Check 2."
    return 1
  fi

  info "Polling BIND9 (${DNS_SERVER_IP}) for forward A record client-dynamic.lab.example -> ${DYNAMIC_LEASE_IP} (timeout ${POLL_TIMEOUT}s)..."
  if fwd_auth="$(poll_dig_short kea-lab-client-dynamic "$DYNAMIC_LEASE_IP" "@${DNS_SERVER_IP}" client-dynamic.lab.example A)"; then
    info "Authoritative dig +short @${DNS_SERVER_IP} client-dynamic.lab.example A -> ${fwd_auth}"
  else
    info "ERROR: Forward A record did not resolve to ${DYNAMIC_LEASE_IP} (got '${fwd_auth}')"
    ok=1
  fi

  if fwd_default="$(poll_dig_short kea-lab-client-dynamic "$DYNAMIC_LEASE_IP" client-dynamic.lab.example A)"; then
    info "Default resolver dig +short client-dynamic.lab.example A -> ${fwd_default}"
  else
    info "ERROR: Default resolver did not resolve client-dynamic.lab.example to ${DYNAMIC_LEASE_IP} (got '${fwd_default}')"
    ok=1
  fi

  info "Polling BIND9 (${DNS_SERVER_IP}) for reverse PTR -x ${DYNAMIC_LEASE_IP} -> client-dynamic.lab.example. (timeout ${POLL_TIMEOUT}s)..."
  if rev_ptr="$(poll_dig_short kea-lab-client-dynamic "client-dynamic.lab.example." "@${DNS_SERVER_IP}" -x "$DYNAMIC_LEASE_IP")"; then
    info "Authoritative dig +short @${DNS_SERVER_IP} -x ${DYNAMIC_LEASE_IP} -> ${rev_ptr}"
  else
    info "ERROR: Reverse PTR for ${DYNAMIC_LEASE_IP} did not resolve to client-dynamic.lab.example. (got '${rev_ptr}')"
    ok=1
  fi

  fwd_answer="$(docker exec kea-lab-client-dynamic dig +noall +answer "@${DNS_SERVER_IP}" client-dynamic.lab.example A 2>/dev/null | tr -d '\r')"
  rev_answer="$(docker exec kea-lab-client-dynamic dig +noall +answer "@${DNS_SERVER_IP}" -x "$DYNAMIC_LEASE_IP" 2>/dev/null | tr -d '\r')"
  info "Full dig answer (forward A):  ${fwd_answer:-<empty>}"
  info "Full dig answer (reverse PTR): ${rev_answer:-<empty>}"

  return "$ok"
}

verify_reserved_lease_dns_and_acl_step() {
  local ok=0
  local acquire_out lease_env resolv_conf lease_ip lease_dns lease_mac
  local fwd_auth fwd_default rev_ptr fwd_answer rev_answer
  local nsupdate_out nsupdate_rc rogue_dig

  info "Running 'lab-dhcp acquire' in kea-lab-client-reserved (MAC ${RESERVED_MAC})..."
  if ! acquire_out="$(docker exec kea-lab-client-reserved lab-dhcp acquire 2>&1)"; then
    info "ERROR: lab-dhcp acquire failed on kea-lab-client-reserved:"
    printf '%s\n' "$acquire_out" | sed 's/^/    /'
    return 1
  fi
  info "lab-dhcp acquire output:"
  printf '%s\n' "$acquire_out" | sed 's/^/    /'

  lease_env="$(docker exec kea-lab-client-reserved cat /tmp/lease.env 2>/dev/null || true)"
  resolv_conf="$(docker exec kea-lab-client-reserved cat /etc/resolv.conf 2>/dev/null || true)"

  lease_ip="$(parse_env_var "$lease_env" "LEASE_IP")"
  lease_dns="$(parse_env_var "$lease_env" "LEASE_DNS")"
  lease_mac="$(parse_env_var "$lease_env" "LEASE_MAC")"

  if [ "${lease_mac,,}" = "${RESERVED_MAC,,}" ]; then
    info "Verified reserved client MAC=${lease_mac}."
  else
    info "ERROR: Reserved client MAC='${lease_mac}' (expected ${RESERVED_MAC})"
    ok=1
  fi

  if [ "$lease_ip" = "$RESERVED_IP" ] && ! is_in_dynamic_pool "$lease_ip"; then
    info "Verified LEASE_IP=${lease_ip} matches exact reservation (outside dynamic pool 100-150)."
  else
    info "ERROR: LEASE_IP='${lease_ip}' (expected exact ${RESERVED_IP})"
    ok=1
  fi

  if [ "$lease_dns" = "$DNS_SERVER_IP" ] && printf '%s\n' "$resolv_conf" | grep -Eq "^nameserver[[:space:]]+${DNS_SERVER_IP//./\\.}$"; then
    info "Verified DHCP DNS option ${DNS_SERVER_IP} in /tmp/lease.env and /etc/resolv.conf."
  else
    info "ERROR: DNS option mismatch on reserved client (LEASE_DNS='${lease_dns}')"
    ok=1
  fi

  if ! verify_kea_active_lease "$RESERVED_IP" "$RESERVED_MAC"; then
    ok=1
  fi

  info "Polling BIND9 (${DNS_SERVER_IP}) for forward A client-reserved.lab.example -> ${RESERVED_IP} (timeout ${POLL_TIMEOUT}s)..."
  if fwd_auth="$(poll_dig_short kea-lab-client-reserved "$RESERVED_IP" "@${DNS_SERVER_IP}" client-reserved.lab.example A)"; then
    info "Authoritative dig +short @${DNS_SERVER_IP} client-reserved.lab.example A -> ${fwd_auth}"
  else
    info "ERROR: Forward A for client-reserved.lab.example did not resolve to ${RESERVED_IP} (got '${fwd_auth}')"
    ok=1
  fi

  if fwd_default="$(poll_dig_short kea-lab-client-reserved "$RESERVED_IP" client-reserved.lab.example A)"; then
    info "Default resolver dig +short client-reserved.lab.example A -> ${fwd_default}"
  else
    info "ERROR: Default resolver did not resolve client-reserved.lab.example to ${RESERVED_IP} (got '${fwd_default}')"
    ok=1
  fi

  info "Polling BIND9 (${DNS_SERVER_IP}) for reverse PTR -x ${RESERVED_IP} -> client-reserved.lab.example. (timeout ${POLL_TIMEOUT}s)..."
  if rev_ptr="$(poll_dig_short kea-lab-client-reserved "client-reserved.lab.example." "@${DNS_SERVER_IP}" -x "$RESERVED_IP")"; then
    info "Authoritative dig +short @${DNS_SERVER_IP} -x ${RESERVED_IP} -> ${rev_ptr}"
  else
    info "ERROR: Reverse PTR for ${RESERVED_IP} did not resolve to client-reserved.lab.example. (got '${rev_ptr}')"
    ok=1
  fi

  fwd_answer="$(docker exec kea-lab-client-reserved dig +noall +answer "@${DNS_SERVER_IP}" client-reserved.lab.example A 2>/dev/null | tr -d '\r')"
  rev_answer="$(docker exec kea-lab-client-reserved dig +noall +answer "@${DNS_SERVER_IP}" -x "$RESERVED_IP" 2>/dev/null | tr -d '\r')"
  info "Full dig answer (forward A):  ${fwd_answer:-<empty>}"
  info "Full dig answer (reverse PTR): ${rev_answer:-<empty>}"

  info "Security check: attempting unauthorized DDNS update from kea-lab-client-reserved (${RESERVED_IP})..."
  nsupdate_out="$(docker exec -i kea-lab-client-reserved nsupdate 2>&1 <<EOF
server ${DNS_SERVER_IP}
zone lab.example
update add unauthorized-test.lab.example 60 A 10.200.60.99
send
EOF
)"
  nsupdate_rc=$?
  info "Unauthorized nsupdate exit=${nsupdate_rc}, output: ${nsupdate_out:-<empty>}"

  rogue_dig="$(docker exec kea-lab-client-reserved dig +short "@${DNS_SERVER_IP}" unauthorized-test.lab.example A 2>/dev/null | tr -d '\r' | sed '/^$/d')"
  if [ "$nsupdate_rc" -ne 0 ] && printf '%s\n' "$nsupdate_out" | grep -qi 'REFUSED' && [ -z "$rogue_dig" ]; then
    info "Verified BIND9 REFUSED unauthorized DDNS update from non-Kea client (${RESERVED_IP}); unauthorized-test.lab.example remains absent."
  else
    info "ERROR: Unauthorized DDNS update was NOT properly refused (rc=${nsupdate_rc}, out='${nsupdate_out}', dig='${rogue_dig}')"
    ok=1
  fi

  return "$ok"
}

# ---------------------------------------------------------------------------
# Checks 1 through 6
# ---------------------------------------------------------------------------

run_check_1() {
  section "Check 1: Containers running/healthy, configs valid, zero host ports"
  local ok=0
  local c status health ports bind_out kea4_out d2_out

  for c in "${ALL_CONTAINERS[@]}"; do
    status="$(docker inspect -f '{{.State.Status}}' "$c" 2>/dev/null || echo "missing")"
    health="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}n/a{{end}}' "$c" 2>/dev/null || echo "unknown")"
    ports="$(docker inspect -f '{{json .HostConfig.PortBindings}}' "$c" 2>/dev/null || echo "error")"
    info "Container ${c}: status=${status}, health=${health}, HostConfig.PortBindings=${ports}"

    if [ "$status" != "running" ]; then
      info "ERROR: ${c} is not running (${status})"
      ok=1
    fi
    if [ "$ports" != "{}" ] && [ "$ports" != "null" ]; then
      info "ERROR: ${c} has unexpected host port bindings: ${ports}"
      ok=1
    fi
  done

  for c in "${SERVER_CONTAINERS[@]}"; do
    health="$(docker inspect -f '{{.State.Health.Status}}' "$c" 2>/dev/null || echo "missing")"
    if [ "$health" != "healthy" ]; then
      info "ERROR: server ${c} is not healthy (${health})"
      ok=1
    fi
  done

  info "Validating BIND9 config (named-checkconf -z /etc/bind/named.conf)..."
  if bind_out="$(docker exec kea-lab-bind9 named-checkconf -z /etc/bind/named.conf 2>&1)"; then
    printf '%s\n' "$bind_out" | sed 's/^/    /'
  else
    info "ERROR: named-checkconf failed:"
    printf '%s\n' "$bind_out" | sed 's/^/    /'
    ok=1
  fi

  info "Validating Kea DHCPv4 config (kea-dhcp4 -t /etc/kea/kea-dhcp4.conf)..."
  if kea4_out="$(docker exec kea-lab-kea kea-dhcp4 -t /etc/kea/kea-dhcp4.conf 2>&1)"; then
    printf '%s\n' "$kea4_out" | tail -n 3 | sed 's/^/    /'
  else
    info "ERROR: kea-dhcp4 -t failed:"
    printf '%s\n' "$kea4_out" | sed 's/^/    /'
    ok=1
  fi

  info "Validating Kea DHCP-DDNS config (kea-dhcp-ddns -t /etc/kea/kea-dhcp-ddns.conf)..."
  if d2_out="$(docker exec kea-lab-kea-ddns kea-dhcp-ddns -t /etc/kea/kea-dhcp-ddns.conf 2>&1)"; then
    printf '%s\n' "$d2_out" | tail -n 3 | sed 's/^/    /'
  else
    info "ERROR: kea-dhcp-ddns -t failed:"
    printf '%s\n' "$d2_out" | sed 's/^/    /'
    ok=1
  fi

  if [ "$ok" -eq 0 ]; then
    record_pass "Check 1: All 5 containers up, 3 servers healthy, all configs valid, zero host ports bound"
  else
    record_fail "Check 1: Container health, config validation, or zero-host-ports check failed"
  fi
}

run_check_2() {
  section "Check 2: Dynamic client lease & DNS option"
  if verify_dynamic_lease_step; then
    record_pass "Check 2: Dynamic client leased ${DYNAMIC_LEASE_IP} (in 10.200.60.100-150), DNS=${DNS_SERVER_IP}, active in Kea lease CSV"
  else
    record_fail "Check 2: Dynamic client lease or DNS option verification failed"
  fi
}

run_check_3() {
  section "Check 3: Dynamic client forward A & reverse PTR in DNS"
  if verify_dynamic_dns_step; then
    record_pass "Check 3: client-dynamic.lab.example A -> ${DYNAMIC_LEASE_IP} (authoritative + default resolver) and PTR -> client-dynamic.lab.example."
  else
    record_fail "Check 3: Dynamic client forward/reverse DNS verification failed"
  fi
}

run_check_4() {
  section "Check 4: Reserved client fixed MAC lease, forward/reverse DNS, and unauthorized DDNS refusal"
  if verify_reserved_lease_dns_and_acl_step; then
    record_pass "Check 4: Reserved MAC ${RESERVED_MAC} leased ${RESERVED_IP}, A/PTR verified, and unauthorized DDNS update REFUSED"
  else
    record_fail "Check 4: Reserved client lease, DNS, or unauthorized DDNS refusal check failed"
  fi
}

run_check_5() {
  section "Check 5: Dynamic lease release withdraws DNS records"
  local ok=0
  local prev_ip="$DYNAMIC_LEASE_IP"
  local release_out fwd_nx rev_nx reserved_fwd reserved_rev

  if [ -z "$prev_ip" ]; then
    info "ERROR: No previous dynamic leased IP available to verify withdrawal."
    record_fail "Check 5: Missing dynamic leased IP from Check 2"
    return
  fi

  info "Running 'lab-dhcp release' in kea-lab-client-dynamic (releasing ${prev_ip})..."
  if release_out="$(docker exec kea-lab-client-dynamic lab-dhcp release 2>&1)"; then
    printf '%s\n' "$release_out" | sed 's/^/    /'
  else
    info "ERROR: lab-dhcp release failed:"
    printf '%s\n' "$release_out" | sed 's/^/    /'
    ok=1
  fi

  # Query from kea-lab-client-reserved since kea-lab-client-dynamic flushed its IPv4 address.
  info "Polling BIND9 (${DNS_SERVER_IP}) for NXDOMAIN on client-dynamic.lab.example A (timeout ${POLL_TIMEOUT}s)..."
  if fwd_nx="$(poll_dig_nxdomain kea-lab-client-reserved "@${DNS_SERVER_IP}" client-dynamic.lab.example A)"; then
    info "Forward A withdrawal confirmed (NXDOMAIN, +short empty):"
    printf '%s\n' "$fwd_nx" | sed 's/^/    /'
  else
    info "ERROR: client-dynamic.lab.example A did not return NXDOMAIN:"
    printf '%s\n' "$fwd_nx" | sed 's/^/    /'
    ok=1
  fi

  info "Polling BIND9 (${DNS_SERVER_IP}) for NXDOMAIN on reverse PTR -x ${prev_ip} (timeout ${POLL_TIMEOUT}s)..."
  if rev_nx="$(poll_dig_nxdomain kea-lab-client-reserved "@${DNS_SERVER_IP}" -x "$prev_ip")"; then
    info "Reverse PTR withdrawal confirmed (NXDOMAIN, +short empty):"
    printf '%s\n' "$rev_nx" | sed 's/^/    /'
  else
    info "ERROR: Reverse PTR for ${prev_ip} did not return NXDOMAIN:"
    printf '%s\n' "$rev_nx" | sed 's/^/    /'
    ok=1
  fi

  info "Confirming client-reserved.lab.example (${RESERVED_IP}) remains untouched..."
  reserved_fwd="$(docker exec kea-lab-client-reserved dig +short "@${DNS_SERVER_IP}" client-reserved.lab.example A 2>/dev/null | tr -d '\r' | sed '/^$/d')"
  reserved_rev="$(docker exec kea-lab-client-reserved dig +short "@${DNS_SERVER_IP}" -x "$RESERVED_IP" 2>/dev/null | tr -d '\r' | sed '/^$/d')"
  info "client-reserved.lab.example A -> ${reserved_fwd:-<empty>}"
  info "-x ${RESERVED_IP} PTR -> ${reserved_rev:-<empty>}"
  if [ "$reserved_fwd" != "$RESERVED_IP" ] || [ "$reserved_rev" != "client-reserved.lab.example." ]; then
    info "ERROR: Reserved client DNS records were unexpectedly altered!"
    ok=1
  fi

  info "Kea lease CSV after release:"
  docker exec kea-lab-kea cat /var/lib/kea/kea-leases4.csv 2>/dev/null | sed 's/^/    /' || true

  if [ "$ok" -eq 0 ]; then
    record_pass "Check 5: Dynamic release withdrew client-dynamic A & PTR (${prev_ip}) to NXDOMAIN while client-reserved (${RESERVED_IP}) remained intact"
  else
    record_fail "Check 5: Dynamic lease release DNS withdrawal verification failed"
  fi
}

run_check_6() {
  section "Check 6: Reproducibility from clean state (down -> up -> re-run Checks 2, 3, 4)"
  local ok=0
  local pre_dyn pre_res

  info "Tearing down stack cleanly via ./scripts/lab.sh down..."
  if ! "$LAB_SH" down; then
    info "ERROR: ./scripts/lab.sh down failed"
    record_fail "Check 6: Clean teardown failed"
    return
  fi

  info "Bringing stack up cleanly via ./scripts/lab.sh up..."
  if ! "$LAB_SH" up; then
    info "ERROR: ./scripts/lab.sh up failed"
    record_fail "Check 6: Clean startup failed"
    return
  fi

  info "Verifying fresh BIND9 zone has no leftover dynamic/reserved host records before acquire..."
  pre_dyn="$(docker exec kea-lab-bind9 dig +short @127.0.0.1 client-dynamic.lab.example A 2>/dev/null | tr -d '\r' | sed '/^$/d')"
  pre_res="$(docker exec kea-lab-bind9 dig +short @127.0.0.1 client-reserved.lab.example A 2>/dev/null | tr -d '\r' | sed '/^$/d')"
  info "Pre-acquire DNS check: client-dynamic='${pre_dyn:-<empty>}', client-reserved='${pre_res:-<empty>}'"
  if [ -n "$pre_dyn" ] || [ -n "$pre_res" ]; then
    info "ERROR: Leftover DNS records present after clean down/up!"
    ok=1
  fi

  DYNAMIC_LEASE_IP=""
  info "--- Re-running Check 2 from clean state ---"
  if ! verify_dynamic_lease_step; then
    info "ERROR: Reproducibility Check 2 failed"
    ok=1
  fi

  info "--- Re-running Check 3 from clean state ---"
  if ! verify_dynamic_dns_step; then
    info "ERROR: Reproducibility Check 3 failed"
    ok=1
  fi

  info "--- Re-running Check 4 from clean state ---"
  if ! verify_reserved_lease_dns_and_acl_step; then
    info "ERROR: Reproducibility Check 4 failed"
    ok=1
  fi

  if [ "$ok" -eq 0 ]; then
    record_pass "Check 6: Clean teardown/rebuild succeeded and Checks 2, 3, and 4 all passed from scratch"
  else
    record_fail "Check 6: Reproducibility check failed"
  fi
}

main() {
  section "Kea DHCPv4 + BIND9 DDNS Lab — Automated Verification Suite"
  ensure_stack_up

  run_check_1
  run_check_2
  run_check_3
  run_check_4
  run_check_5
  run_check_6

  section "Verification Summary"
  printf 'Passed: %d / 6\n' "$PASS_COUNT"
  printf 'Failed: %d / 6\n' "$FAIL_COUNT"

  if [ "$FAIL_COUNT" -eq 0 ] && [ "$PASS_COUNT" -eq 6 ]; then
    printf 'OVERALL RESULT: PASS\n'
    exit 0
  else
    printf 'OVERALL RESULT: FAIL\n'
    exit 1
  fi
}

main "$@"
