#!/usr/bin/env bash
set -euo pipefail

# PowerDNS Authoritative + Secondary + Validating Recursor Lab Test Suite
# Self-contained, idempotent, assertion-based verification of all 7 required checks.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
COMPOSE_FILE="${REPO_ROOT}/docker-compose.yml"

ZONE="lab.example"
PRIMARY_CONTAINER="pdns-primary"
SECONDARY_CONTAINER="pdns-secondary"
RECURSOR_CONTAINER="pdns-recursor"
TOOLBOX_CONTAINER="dns-toolbox"

PRIMARY_IP="172.30.53.10"
SECONDARY_IP="172.30.53.11"
RECURSOR_IP="172.30.53.12"
TOOLBOX_IP="172.30.53.20"

TRUST_ANCHOR="/etc/dns/trust-anchor.delv"
TSIG_SECRET_FILE="/etc/dns/tsig-update.secret"
DYN_NAME="dyn.${ZONE}"
DYN_IP="198.51.100.42"
TRANSFER_TIMEOUT=30

PASS_COUNT=0
FAIL_COUNT=0
TOTAL_CHECKS=7

log_info() {
  printf '  [info] %s\n' "$*"
}

log_err() {
  printf '  [err]  %s\n' "$*" >&2
}

# ---------------------------------------------------------------------------
# DNS / dig / delv helpers
# ---------------------------------------------------------------------------

dig_query() {
  local server="$1"
  shift
  docker exec "$TOOLBOX_CONTAINER" dig "@${server}" +tries=2 +time=3 "$@"
}

dig_status() {
  local out="$1"
  printf '%s\n' "$out" | awk '
    /->>HEADER<<-/ {
      if (match($0, /status: [A-Z0-9]+/)) {
        print substr($0, RSTART + 8, RLENGTH - 8)
        exit
      }
    }
  '
}

dig_has_flag() {
  local out="$1"
  local flag="$2"
  local flags_line
  flags_line="$(printf '%s\n' "$out" | awk '
    /^;; flags:/ {
      sub(/^;; flags:[[:space:]]*/, "")
      sub(/;.*/, "")
      print
      exit
    }
  ')"
  printf ' %s ' "$flags_line" | grep -Fq " ${flag} "
}

dig_server_matches() {
  local out="$1"
  local expected_ip="$2"
  local escaped_ip="${expected_ip//./\\.}"
  printf '%s\n' "$out" | grep -Eq "^;; SERVER: ${escaped_ip}#53(\(|[[:space:]]|$)"
}

dig_section() {
  local out="$1"
  local section="$2"
  printf '%s\n' "$out" | awk -v sec=";; ${section} SECTION:" '
    $0 == sec { in_sec = 1; next }
    in_sec && (/^$/ || /^;;/) { in_sec = 0 }
    in_sec { print }
  '
}

section_has_rr() {
  local section="$1"
  local owner="$2"
  local rtype="$3"
  local expected="$4"
  printf '%s\n' "$section" | awk -v o="$owner" -v t="$rtype" -v e="$expected" '
    BEGIN { o = tolower(o); t = toupper(t); found = 0 }
    NF >= 5 {
      if (tolower($1) == o && toupper($3) == "IN" && toupper($4) == t) {
        rdata = $5
        for (i = 6; i <= NF; i++) {
          rdata = rdata " " $i
        }
        if (rdata == e || (t ~ /^(CNAME|NS|MX|PTR)$/ && tolower(rdata) == tolower(e))) {
          found = 1
          exit 0
        }
      }
    }
    END { exit(found ? 0 : 1) }
  '
}

section_has_type() {
  local section="$1"
  local rtype="$2"
  local covered="${3:-}"
  printf '%s\n' "$section" | awk -v t="$rtype" -v cov="$covered" '
    BEGIN { t = toupper(t); cov = toupper(cov); found = 0 }
    NF >= 5 {
      if (toupper($3) == "IN" && toupper($4) == t) {
        if (cov == "" || toupper($5) == cov) {
          found = 1
          exit 0
        }
      }
    }
    END { exit(found ? 0 : 1) }
  '
}

get_soa_serial() {
  local server="$1"
  local out ans serial
  out="$(dig_query "$server" "$ZONE" SOA)" || return 1
  [[ "$(dig_status "$out")" == "NOERROR" ]] || return 1
  ans="$(dig_section "$out" "ANSWER")"
  serial="$(printf '%s\n' "$ans" | awk -v z="${ZONE}." '
    BEGIN { z = tolower(z) }
    tolower($1) == z && toupper($3) == "IN" && toupper($4) == "SOA" && NF >= 7 {
      print $7
      exit
    }
  ')"
  [[ "$serial" =~ ^[0-9]+$ ]] || return 1
  printf '%s\n' "$serial"
}

assert_primary_rr() {
  local qname="$1"
  local qtype="$2"
  local expected="$3"
  local out status ans

  if ! out="$(dig_query "$PRIMARY_IP" "$qname" "$qtype")"; then
    log_err "dig @${PRIMARY_IP} ${qname} ${qtype} failed"
    return 1
  fi
  status="$(dig_status "$out")"
  if [[ "$status" != "NOERROR" ]]; then
    log_err "Primary ${qname} ${qtype}: expected NOERROR, got '${status}'"
    return 1
  fi
  if ! dig_has_flag "$out" "aa"; then
    log_err "Primary ${qname} ${qtype}: missing 'aa' flag"
    return 1
  fi
  ans="$(dig_section "$out" "ANSWER")"
  if ! section_has_rr "$ans" "${qname}." "$qtype" "$expected"; then
    log_err "Primary ${qname} ${qtype}: expected '${expected}', answer was:"
    printf '%s\n' "$ans" >&2
    return 1
  fi
  return 0
}

wait_for_secondary_serial() {
  local target_serial="$1"
  local deadline=$(( $(date +%s) + TRANSFER_TIMEOUT ))
  local attempt=0
  local sec_serial=""

  while (( $(date +%s) <= deadline )); do
    attempt=$((attempt + 1))
    sec_serial="$(get_soa_serial "$SECONDARY_IP" 2>/dev/null || true)"
    if [[ "$sec_serial" == "$target_serial" ]]; then
      log_info "Secondary converged to SOA serial ${sec_serial} (attempt ${attempt})"
      return 0
    fi
    if (( attempt == 1 || attempt % 3 == 0 )); then
      docker exec "$PRIMARY_CONTAINER" pdns_control notify "$ZONE" >/dev/null 2>&1 || true
      docker exec "$SECONDARY_CONTAINER" pdns_control retrieve "$ZONE" >/dev/null 2>&1 || true
    fi
    sleep 1
  done

  log_err "Timed out after ${TRANSFER_TIMEOUT}s waiting for secondary SOA serial ${target_serial} (last seen: '${sec_serial}')"
  return 1
}

# ---------------------------------------------------------------------------
# Check 1: Server health and configuration
# ---------------------------------------------------------------------------

check_1_health_and_config() {
  local containers=(
    "${PRIMARY_CONTAINER}:${PRIMARY_IP}"
    "${SECONDARY_CONTAINER}:${SECONDARY_IP}"
    "${RECURSOR_CONTAINER}:${RECURSOR_IP}"
    "${TOOLBOX_CONTAINER}:${TOOLBOX_IP}"
  )

  if [[ ! -f "$COMPOSE_FILE" ]]; then
    log_err "Missing compose file: ${COMPOSE_FILE}"
    return 1
  fi

  if grep -Eq '^[[:space:]]*ports[[:space:]]*:' "$COMPOSE_FILE"; then
    log_err "${COMPOSE_FILE} contains a 'ports:' directive (host ports are forbidden)"
    return 1
  fi
  if grep -Eq '^[[:space:]]*privileged[[:space:]]*:[[:space:]]*true' "$COMPOSE_FILE"; then
    log_err "${COMPOSE_FILE} contains 'privileged: true' (forbidden)"
    return 1
  fi

  local entry cname expected_ip running priv net_ports host_ports ips
  for entry in "${containers[@]}"; do
    cname="${entry%%:*}"
    expected_ip="${entry##*:}"

    if ! running="$(docker inspect --format '{{.State.Running}}' "$cname" 2>/dev/null)"; then
      log_err "Container '${cname}' does not exist"
      return 1
    fi
    if [[ "$running" != "true" ]]; then
      log_err "Container '${cname}' is not running (State.Running=${running})"
      return 1
    fi

    priv="$(docker inspect --format '{{.HostConfig.Privileged}}' "$cname")"
    if [[ "$priv" != "false" ]]; then
      log_err "Container '${cname}' has Privileged=${priv} (must be false)"
      return 1
    fi

    host_ports="$(docker inspect --format '{{range $p, $conf := .HostConfig.PortBindings}}{{if $conf}}{{$p}} {{end}}{{end}}' "$cname")"
    if [[ -n "$host_ports" ]]; then
      log_err "Container '${cname}' has HostConfig.PortBindings: ${host_ports}"
      return 1
    fi

    net_ports="$(docker inspect --format '{{range $p, $conf := .NetworkSettings.Ports}}{{if $conf}}{{$p}}->{{range $conf}}{{.HostIp}}:{{.HostPort}}{{end}} {{end}}{{end}}' "$cname")"
    if [[ -n "$net_ports" ]]; then
      log_err "Container '${cname}' has published NetworkSettings.Ports: ${net_ports}"
      return 1
    fi

    ips="$(docker inspect --format '{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}' "$cname")"
    if ! printf ' %s ' "$ips" | grep -Fq " ${expected_ip} "; then
      log_err "Container '${cname}' expected IP ${expected_ip}, got: ${ips}"
      return 1
    fi
  done
  log_info "All 4 containers running with expected IPs, zero published host ports, non-privileged"

  local check_out check_rc=0
  check_out="$(docker exec "$PRIMARY_CONTAINER" pdnsutil check-zone "$ZONE" 2>&1)" || check_rc=$?
  if (( check_rc != 0 )); then
    log_err "pdnsutil check-zone ${ZONE} exited with ${check_rc}: ${check_out}"
    return 1
  fi
  if ! printf '%s\n' "$check_out" | grep -Eq '0 errors' || printf '%s\n' "$check_out" | grep -Eiq '\[Error\]'; then
    log_err "pdnsutil check-zone ${ZONE} reported errors: ${check_out}"
    return 1
  fi
  log_info "pdnsutil check-zone ${ZONE} passed with 0 errors"
  return 0
}

# ---------------------------------------------------------------------------
# Check 2: Primary authoritative answers
# ---------------------------------------------------------------------------

check_2_primary_authoritative() {
  assert_primary_rr "www.${ZONE}" "A" "192.0.2.80" || return 1
  assert_primary_rr "www.${ZONE}" "AAAA" "2001:db8:53::80" || return 1
  assert_primary_rr "web.${ZONE}" "CNAME" "www.${ZONE}." || return 1
  assert_primary_rr "${ZONE}" "MX" "10 mail.${ZONE}." || return 1
  assert_primary_rr "${ZONE}" "TXT" '"v=spf1 ip4:192.0.2.0/24 -all"' || return 1

  local nx_out nx_status
  if ! nx_out="$(dig_query "$PRIMARY_IP" "nonexistent.${ZONE}" A)"; then
    log_err "dig @${PRIMARY_IP} nonexistent.${ZONE} A failed"
    return 1
  fi
  nx_status="$(dig_status "$nx_out")"
  if [[ "$nx_status" != "NXDOMAIN" ]]; then
    log_err "Primary nonexistent.${ZONE}: expected NXDOMAIN, got '${nx_status}'"
    return 1
  fi
  if ! dig_has_flag "$nx_out" "aa"; then
    log_err "Primary nonexistent.${ZONE}: missing 'aa' flag"
    return 1
  fi

  log_info "Primary returned exact A, AAAA, CNAME, MX, TXT and NXDOMAIN with 'aa' flag"
  return 0
}

# ---------------------------------------------------------------------------
# Check 3: Secondary transfer (AXFR / NOTIFY)
# ---------------------------------------------------------------------------

check_3_secondary_transfer() {
  local pri_serial sec_soa_out sec_a_out sec_a_ans

  if ! pri_serial="$(get_soa_serial "$PRIMARY_IP")"; then
    log_err "Failed to read primary SOA serial for ${ZONE}"
    return 1
  fi
  log_info "Primary SOA serial for ${ZONE}: ${pri_serial}"

  wait_for_secondary_serial "$pri_serial" || return 1

  if ! sec_soa_out="$(dig_query "$SECONDARY_IP" "$ZONE" SOA)"; then
    log_err "dig @${SECONDARY_IP} ${ZONE} SOA failed"
    return 1
  fi
  if [[ "$(dig_status "$sec_soa_out")" != "NOERROR" ]] || ! dig_has_flag "$sec_soa_out" "aa"; then
    log_err "Secondary SOA response missing NOERROR or 'aa' flag"
    return 1
  fi

  if ! sec_a_out="$(dig_query "$SECONDARY_IP" "www.${ZONE}" A)"; then
    log_err "dig @${SECONDARY_IP} www.${ZONE} A failed"
    return 1
  fi
  if [[ "$(dig_status "$sec_a_out")" != "NOERROR" ]]; then
    log_err "Secondary www.${ZONE} A: expected NOERROR, got '$(dig_status "$sec_a_out")'"
    return 1
  fi
  if ! dig_has_flag "$sec_a_out" "aa"; then
    log_err "Secondary www.${ZONE} A: missing 'aa' flag"
    return 1
  fi
  sec_a_ans="$(dig_section "$sec_a_out" "ANSWER")"
  if ! section_has_rr "$sec_a_ans" "www.${ZONE}." "A" "192.0.2.80"; then
    log_err "Secondary www.${ZONE} A: expected 192.0.2.80, got:"
    printf '%s\n' "$sec_a_ans" >&2
    return 1
  fi

  log_info "Secondary matches primary serial ${pri_serial} and serves www.${ZONE} A 192.0.2.80 (aa)"
  return 0
}

# ---------------------------------------------------------------------------
# Check 4: Recursor path
# ---------------------------------------------------------------------------

check_4_recursor_path() {
  local a_out a_ans mx_out mx_ans

  if ! a_out="$(dig_query "$RECURSOR_IP" "www.${ZONE}" A)"; then
    log_err "dig @${RECURSOR_IP} www.${ZONE} A failed"
    return 1
  fi
  if [[ "$(dig_status "$a_out")" != "NOERROR" ]]; then
    log_err "Recursor www.${ZONE} A: expected NOERROR, got '$(dig_status "$a_out")'"
    return 1
  fi
  if ! dig_server_matches "$a_out" "$RECURSOR_IP"; then
    log_err "Recursor www.${ZONE} A: SERVER line did not match ${RECURSOR_IP}#53"
    return 1
  fi
  if ! dig_has_flag "$a_out" "ra"; then
    log_err "Recursor www.${ZONE} A: missing 'ra' flag"
    return 1
  fi
  if dig_has_flag "$a_out" "aa"; then
    log_err "Recursor www.${ZONE} A: unexpected 'aa' flag (must not be direct authoritative answer)"
    return 1
  fi
  a_ans="$(dig_section "$a_out" "ANSWER")"
  if ! section_has_rr "$a_ans" "www.${ZONE}." "A" "192.0.2.80"; then
    log_err "Recursor www.${ZONE} A: expected 192.0.2.80, got:"
    printf '%s\n' "$a_ans" >&2
    return 1
  fi

  if ! mx_out="$(dig_query "$RECURSOR_IP" "$ZONE" MX)"; then
    log_err "dig @${RECURSOR_IP} ${ZONE} MX failed"
    return 1
  fi
  if [[ "$(dig_status "$mx_out")" != "NOERROR" ]]; then
    log_err "Recursor ${ZONE} MX: expected NOERROR, got '$(dig_status "$mx_out")'"
    return 1
  fi
  if ! dig_server_matches "$mx_out" "$RECURSOR_IP"; then
    log_err "Recursor ${ZONE} MX: SERVER line did not match ${RECURSOR_IP}#53"
    return 1
  fi
  if ! dig_has_flag "$mx_out" "ra"; then
    log_err "Recursor ${ZONE} MX: missing 'ra' flag"
    return 1
  fi
  if dig_has_flag "$mx_out" "aa"; then
    log_err "Recursor ${ZONE} MX: unexpected 'aa' flag"
    return 1
  fi
  mx_ans="$(dig_section "$mx_out" "ANSWER")"
  if ! section_has_rr "$mx_ans" "${ZONE}." "MX" "10 mail.${ZONE}."; then
    log_err "Recursor ${ZONE} MX: expected '10 mail.${ZONE}.', got:"
    printf '%s\n' "$mx_ans" >&2
    return 1
  fi

  log_info "Recursor (${RECURSOR_IP}#53) resolved www.${ZONE} A and ${ZONE} MX with ra=1, aa=0"
  return 0
}

# ---------------------------------------------------------------------------
# Check 5: DNSSEC validation
# ---------------------------------------------------------------------------

check_5_dnssec_validation() {
  local pri_dk_out pri_dk_ans pri_a_out pri_a_ans
  local rec_a_out rec_a_ans delv_pos_out
  local rec_nx_out rec_nx_auth delv_neg_out

  # 5a. Primary serves DNSKEY + RRSIG
  if ! pri_dk_out="$(dig_query "$PRIMARY_IP" +dnssec "$ZONE" DNSKEY)"; then
    log_err "Primary DNSKEY query failed"
    return 1
  fi
  if [[ "$(dig_status "$pri_dk_out")" != "NOERROR" ]] || ! dig_has_flag "$pri_dk_out" "aa"; then
    log_err "Primary DNSKEY query missing NOERROR or 'aa' flag"
    return 1
  fi
  pri_dk_ans="$(dig_section "$pri_dk_out" "ANSWER")"
  if ! section_has_type "$pri_dk_ans" "DNSKEY"; then
    log_err "Primary ${ZONE} DNSKEY response missing DNSKEY RR"
    return 1
  fi
  if ! section_has_type "$pri_dk_ans" "RRSIG" "DNSKEY"; then
    log_err "Primary ${ZONE} DNSKEY response missing RRSIG(DNSKEY)"
    return 1
  fi

  if ! pri_a_out="$(dig_query "$PRIMARY_IP" +dnssec "www.${ZONE}" A)"; then
    log_err "Primary www.${ZONE} A +dnssec query failed"
    return 1
  fi
  pri_a_ans="$(dig_section "$pri_a_out" "ANSWER")"
  if ! section_has_rr "$pri_a_ans" "www.${ZONE}." "A" "192.0.2.80"; then
    log_err "Primary www.${ZONE} A +dnssec missing 192.0.2.80"
    return 1
  fi
  if ! section_has_type "$pri_a_ans" "RRSIG" "A"; then
    log_err "Primary www.${ZONE} A +dnssec missing RRSIG(A)"
    return 1
  fi

  # 5b. Recursor returns AD flag for www.lab.example A
  if ! rec_a_out="$(dig_query "$RECURSOR_IP" +dnssec "www.${ZONE}" A)"; then
    log_err "Recursor www.${ZONE} A +dnssec query failed"
    return 1
  fi
  if [[ "$(dig_status "$rec_a_out")" != "NOERROR" ]]; then
    log_err "Recursor www.${ZONE} A +dnssec: expected NOERROR, got '$(dig_status "$rec_a_out")'"
    return 1
  fi
  if ! dig_server_matches "$rec_a_out" "$RECURSOR_IP"; then
    log_err "Recursor www.${ZONE} A +dnssec: SERVER did not match ${RECURSOR_IP}#53"
    return 1
  fi
  if ! dig_has_flag "$rec_a_out" "ad"; then
    log_err "Recursor www.${ZONE} A +dnssec: missing 'ad' flag"
    return 1
  fi
  rec_a_ans="$(dig_section "$rec_a_out" "ANSWER")"
  if ! section_has_rr "$rec_a_ans" "www.${ZONE}." "A" "192.0.2.80"; then
    log_err "Recursor www.${ZONE} A +dnssec missing 192.0.2.80"
    return 1
  fi

  # 5c. delv positive validation
  if ! delv_pos_out="$(docker exec "$TOOLBOX_CONTAINER" delv "@${RECURSOR_IP}" -a "$TRUST_ANCHOR" "+root=${ZONE}" "www.${ZONE}" A 2>&1)"; then
    log_err "delv positive validation failed: ${delv_pos_out}"
    return 1
  fi
  if ! printf '%s\n' "$delv_pos_out" | grep -Fq '; fully validated'; then
    log_err "delv positive output missing '; fully validated': ${delv_pos_out}"
    return 1
  fi
  if ! section_has_rr "$delv_pos_out" "www.${ZONE}." "A" "192.0.2.80"; then
    log_err "delv positive output missing www.${ZONE}. A 192.0.2.80: ${delv_pos_out}"
    return 1
  fi

  # 5d. Authenticated denial of existence (NXDOMAIN + AD + NSEC + RRSIG)
  if ! rec_nx_out="$(dig_query "$RECURSOR_IP" +dnssec "doesnotexist.${ZONE}" A)"; then
    log_err "Recursor doesnotexist.${ZONE} A +dnssec query failed"
    return 1
  fi
  if [[ "$(dig_status "$rec_nx_out")" != "NXDOMAIN" ]]; then
    log_err "Recursor doesnotexist.${ZONE}: expected NXDOMAIN, got '$(dig_status "$rec_nx_out")'"
    return 1
  fi
  if ! dig_has_flag "$rec_nx_out" "ad"; then
    log_err "Recursor doesnotexist.${ZONE}: missing 'ad' flag"
    return 1
  fi
  rec_nx_auth="$(dig_section "$rec_nx_out" "AUTHORITY")"
  if ! section_has_type "$rec_nx_auth" "NSEC"; then
    log_err "Recursor doesnotexist.${ZONE}: missing NSEC in AUTHORITY section"
    return 1
  fi
  if ! section_has_type "$rec_nx_auth" "RRSIG"; then
    log_err "Recursor doesnotexist.${ZONE}: missing RRSIG in AUTHORITY section"
    return 1
  fi

  # 5e. delv negative validation
  if ! delv_neg_out="$(docker exec "$TOOLBOX_CONTAINER" delv "@${RECURSOR_IP}" -a "$TRUST_ANCHOR" "+root=${ZONE}" "doesnotexist.${ZONE}" A 2>&1)"; then
    log_err "delv negative validation failed: ${delv_neg_out}"
    return 1
  fi
  if ! printf '%s\n' "$delv_neg_out" | grep -Fq '; negative response, fully validated'; then
    log_err "delv negative output missing '; negative response, fully validated': ${delv_neg_out}"
    return 1
  fi

  log_info "DNSSEC validated: primary DNSKEY/RRSIG, recursor AD (pos & NSEC neg), delv fully validated (pos & neg)"
  return 0
}

# ---------------------------------------------------------------------------
# Check 6: Dynamic update (RFC 2136)
# ---------------------------------------------------------------------------

check_6_dynamic_update() {
  local old_serial new_serial delv_dyn_out rec_dyn_out rec_dyn_ans sec_dyn_out sec_dyn_ans

  if ! old_serial="$(get_soa_serial "$PRIMARY_IP")"; then
    log_err "Failed to read initial primary SOA serial before nsupdate"
    return 1
  fi
  log_info "Primary SOA serial before RFC 2136 update: ${old_serial}"

  if ! docker exec -i "$TOOLBOX_CONTAINER" sh -eu -c '
    tsig="$(tr -d "\r\n" < "$1")"
    nsupdate -v -y "$tsig"
  ' -- "$TSIG_SECRET_FILE" <<EOF
server ${PRIMARY_IP}
zone ${ZONE}.
update delete ${DYN_NAME}. A
update add ${DYN_NAME}. 60 IN A ${DYN_IP}
send
EOF
  then
    log_err "RFC 2136 nsupdate for ${DYN_NAME} failed"
    return 1
  fi

  # Ensure NSEC/ordername chain is rectified after dynamic update
  if ! docker exec "$PRIMARY_CONTAINER" pdnsutil rectify-zone "$ZONE" >/dev/null; then
    log_err "pdnsutil rectify-zone ${ZONE} failed after dynamic update"
    return 1
  fi

  assert_primary_rr "$DYN_NAME" "A" "$DYN_IP" || return 1

  if ! new_serial="$(get_soa_serial "$PRIMARY_IP")"; then
    log_err "Failed to read primary SOA serial after nsupdate"
    return 1
  fi
  if (( new_serial <= old_serial )); then
    log_err "Expected primary SOA serial to increase: old=${old_serial}, new=${new_serial}"
    return 1
  fi
  log_info "Primary serves ${DYN_NAME} -> ${DYN_IP}; SOA serial increased ${old_serial} -> ${new_serial}"

  # Flush recursor cache for dyn.lab.example and lab.example subtree (clears aggressive NSEC cache too)
  if ! docker exec "$RECURSOR_CONTAINER" rec_control wipe-cache "$DYN_NAME" >/dev/null; then
    log_err "rec_control wipe-cache ${DYN_NAME} failed"
    return 1
  fi
  if ! docker exec "$RECURSOR_CONTAINER" rec_control wipe-cache "${ZONE}\$" >/dev/null; then
    log_err "rec_control wipe-cache ${ZONE}\$ failed"
    return 1
  fi

  # Verify DNSSEC validation via recursor (delv + dig AD)
  if ! delv_dyn_out="$(docker exec "$TOOLBOX_CONTAINER" delv "@${RECURSOR_IP}" -a "$TRUST_ANCHOR" "+root=${ZONE}" "$DYN_NAME" A 2>&1)"; then
    log_err "delv validation of ${DYN_NAME} failed: ${delv_dyn_out}"
    return 1
  fi
  if ! printf '%s\n' "$delv_dyn_out" | grep -Fq '; fully validated'; then
    log_err "delv ${DYN_NAME} missing '; fully validated': ${delv_dyn_out}"
    return 1
  fi
  if ! section_has_rr "$delv_dyn_out" "${DYN_NAME}." "A" "$DYN_IP"; then
    log_err "delv ${DYN_NAME} missing ${DYN_IP}: ${delv_dyn_out}"
    return 1
  fi

  if ! rec_dyn_out="$(dig_query "$RECURSOR_IP" +dnssec "$DYN_NAME" A)"; then
    log_err "Recursor dig +dnssec ${DYN_NAME} A failed"
    return 1
  fi
  if [[ "$(dig_status "$rec_dyn_out")" != "NOERROR" ]] || ! dig_has_flag "$rec_dyn_out" "ad"; then
    log_err "Recursor ${DYN_NAME} A +dnssec missing NOERROR or 'ad' flag"
    return 1
  fi
  rec_dyn_ans="$(dig_section "$rec_dyn_out" "ANSWER")"
  if ! section_has_rr "$rec_dyn_ans" "${DYN_NAME}." "A" "$DYN_IP"; then
    log_err "Recursor ${DYN_NAME} A missing ${DYN_IP}"
    return 1
  fi

  # Wait for secondary convergence to new_serial and dyn.lab.example
  wait_for_secondary_serial "$new_serial" || return 1

  if ! sec_dyn_out="$(dig_query "$SECONDARY_IP" "$DYN_NAME" A)"; then
    log_err "Secondary dig ${DYN_NAME} A failed"
    return 1
  fi
  if [[ "$(dig_status "$sec_dyn_out")" != "NOERROR" ]] || ! dig_has_flag "$sec_dyn_out" "aa"; then
    log_err "Secondary ${DYN_NAME} A missing NOERROR or 'aa' flag"
    return 1
  fi
  sec_dyn_ans="$(dig_section "$sec_dyn_out" "ANSWER")"
  if ! section_has_rr "$sec_dyn_ans" "${DYN_NAME}." "A" "$DYN_IP"; then
    log_err "Secondary ${DYN_NAME} A expected ${DYN_IP}, got:"
    printf '%s\n' "$sec_dyn_ans" >&2
    return 1
  fi

  log_info "RFC 2136 update validated via delv/AD and converged on secondary at serial ${new_serial}"
  return 0
}

# ---------------------------------------------------------------------------
# Check 7: Clean teardown and reproducibility
# ---------------------------------------------------------------------------

check_7_clean_reproducibility() {
  log_info "Running 'make clean && make up' in ${REPO_ROOT}..."
  if ! (cd "$REPO_ROOT" && make clean && make up); then
    log_err "'make clean && make up' failed"
    return 1
  fi

  # Verify dynamic record from Check 6 was genuinely wiped by make clean
  local dyn_out dyn_status
  if ! dyn_out="$(dig_query "$PRIMARY_IP" "$DYN_NAME" A)"; then
    log_err "Post-clean query for ${DYN_NAME} failed"
    return 1
  fi
  dyn_status="$(dig_status "$dyn_out")"
  if [[ "$dyn_status" != "NXDOMAIN" ]]; then
    log_err "Expected ${DYN_NAME} to be NXDOMAIN after make clean && make up, got '${dyn_status}'"
    return 1
  fi
  log_info "Confirmed clean state: ${DYN_NAME} is NXDOMAIN on fresh stack"

  log_info "Re-running Check 2 (Primary authoritative answers) on fresh stack..."
  check_2_primary_authoritative || return 1

  log_info "Re-running Check 3 (Secondary transfer) on fresh stack..."
  check_3_secondary_transfer || return 1

  log_info "Re-running Check 5 (DNSSEC validation with fresh keys/trust anchor) on fresh stack..."
  check_5_dnssec_validation || return 1

  log_info "Clean teardown and reproducibility verified (Checks 2, 3, and 5 passed on fresh stack)"
  return 0
}

# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

run_check() {
  local num="$1"
  local label="$2"
  local func="$3"

  printf '\n=== Check %s: %s ===\n' "$num" "$label"
  if "$func"; then
    printf 'PASS: Check %s - %s\n' "$num" "$label"
    PASS_COUNT=$((PASS_COUNT + 1))
  else
    printf 'FAIL: Check %s - %s\n' "$num" "$label"
    FAIL_COUNT=$((FAIL_COUNT + 1))
  fi
}

main() {
  printf 'Running PowerDNS Lab Test Suite (%s)\n' "$REPO_ROOT"

  run_check 1 "Server health and configuration" check_1_health_and_config
  run_check 2 "Primary authoritative answers" check_2_primary_authoritative
  run_check 3 "Secondary transfer" check_3_secondary_transfer
  run_check 4 "Recursor path" check_4_recursor_path
  run_check 5 "DNSSEC validation" check_5_dnssec_validation
  run_check 6 "Dynamic update (RFC 2136)" check_6_dynamic_update
  run_check 7 "Clean teardown and reproducibility" check_7_clean_reproducibility

  printf '\n========================================\n'
  if (( FAIL_COUNT == 0 && PASS_COUNT == TOTAL_CHECKS )); then
    printf 'ALL %d CHECKS PASSED (%d/%d)\n' "$TOTAL_CHECKS" "$PASS_COUNT" "$TOTAL_CHECKS"
    printf '========================================\n'
    exit 0
  else
    printf 'FAILED: %d/%d checks failed (%d/%d passed)\n' "$FAIL_COUNT" "$TOTAL_CHECKS" "$PASS_COUNT" "$TOTAL_CHECKS"
    printf '========================================\n'
    exit 1
  fi
}

main "$@"
