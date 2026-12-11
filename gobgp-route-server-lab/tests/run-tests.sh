#!/usr/bin/env bash
set -euo pipefail

# GoBGP Route Server Lab automated verification suite.
# Runs all checks via `docker exec` (no host ports bound).

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${REPO_ROOT}"

RS_CONTAINER="gobgp-rs"
C1_CONTAINER="frr-client1"
C2_CONTAINER="frr-client2"

RS_IP="172.30.10.10"
C1_IP="172.30.10.11"
C2_IP="172.30.10.12"

RS_ASN="65000"
C1_ASN="65001"
C2_ASN="65002"

C1_ALLOWED_PREFIX="10.101.0.0/24"
C1_FILTERED_PREFIX="10.199.0.0/24"
C2_ALLOWED_PREFIX="10.102.0.0/24"

CONVERGE_TIMEOUT="${CONVERGE_TIMEOUT:-60}"

PASS_COUNT=0
FAIL_COUNT=0

record_pass() {
  local label="$1"
  local detail="${2:-}"
  PASS_COUNT=$((PASS_COUNT + 1))
  if [[ -n "${detail}" ]]; then
    printf '[PASS] %s — %s\n' "${label}" "${detail}"
  else
    printf '[PASS] %s\n' "${label}"
  fi
}

record_fail() {
  local label="$1"
  local detail="${2:-}"
  FAIL_COUNT=$((FAIL_COUNT + 1))
  if [[ -n "${detail}" ]]; then
    printf '[FAIL] %s — %s\n' "${label}" "${detail}" >&2
  else
    printf '[FAIL] %s\n' "${label}" >&2
  fi
}

wait_for_convergence() {
  local deadline=$((SECONDS + CONVERGE_TIMEOUT))
  printf 'Waiting up to %ss for BGP sessions and routes to converge...\n' "${CONVERGE_TIMEOUT}"

  while (( SECONDS < deadline )); do
    local rs_out c1_json c2_json
    rs_out="$(docker exec "${RS_CONTAINER}" gobgp neighbor 2>/dev/null || true)"
    c1_json="$(docker exec "${C1_CONTAINER}" vtysh -c 'show bgp ipv4 unicast json' 2>/dev/null || true)"
    c2_json="$(docker exec "${C2_CONTAINER}" vtysh -c 'show bgp ipv4 unicast json' 2>/dev/null || true)"

    if grep -qE "^${C1_IP}[[:space:]]+${C1_ASN}[[:space:]].*Establ" <<<"${rs_out}" \
      && grep -qE "^${C2_IP}[[:space:]]+${C2_ASN}[[:space:]].*Establ" <<<"${rs_out}" \
      && grep -q "\"${C2_ALLOWED_PREFIX}\"" <<<"${c1_json}" \
      && grep -q "\"${C1_ALLOWED_PREFIX}\"" <<<"${c2_json}"; then
      # Brief settle pause so any concurrent updates finish propagating.
      sleep 1
      return 0
    fi
    sleep 1
  done

  printf 'Warning: timed out after %ss waiting for full BGP convergence; running checks anyway.\n' "${CONVERGE_TIMEOUT}" >&2
  return 0
}

# Check 1: Both route-server sessions Established (gobgp neighbor output).
check_1_rs_sessions() {
  local prefix_label="${1:-Check 1}"
  local out
  if ! out="$(docker exec "${RS_CONTAINER}" gobgp neighbor 2>&1)"; then
    record_fail "${prefix_label}: RS sessions Established" "gobgp neighbor failed: ${out}"
    return 1
  fi

  local c1_ok=0 c2_ok=0
  if grep -qE "^${C1_IP}[[:space:]]+${C1_ASN}[[:space:]].*Establ" <<<"${out}"; then
    c1_ok=1
  fi
  if grep -qE "^${C2_IP}[[:space:]]+${C2_ASN}[[:space:]].*Establ" <<<"${out}"; then
    c2_ok=1
  fi

  if [[ "${c1_ok}" -eq 1 && "${c2_ok}" -eq 1 ]]; then
    record_pass "${prefix_label}: RS sessions Established" "${C1_IP} (AS ${C1_ASN}) and ${C2_IP} (AS ${C2_ASN}) both Establ on ${RS_CONTAINER}"
    return 0
  else
    record_fail "${prefix_label}: RS sessions Established" "Expected both ${C1_IP} (AS ${C1_ASN}) and ${C2_IP} (AS ${C2_ASN}) Establ. Output: ${out}"
    return 1
  fi
}

# Helper to verify a received route in an FRR container's BGP IPv4 unicast table.
verify_frr_route() {
  local container="$1"
  local prefix="$2"
  local expected_aspath="$3"
  local forbidden_asn="$4"
  local expected_nexthop="$5"
  local expected_peer="$6"

  local raw_json
  if ! raw_json="$(docker exec "${container}" vtysh -c "show bgp ipv4 unicast ${prefix} json" 2>/dev/null)"; then
    printf 'vtysh command failed on %s' "${container}"
    return 1
  fi

  python3 - "${raw_json}" "${prefix}" "${expected_aspath}" "${forbidden_asn}" "${expected_nexthop}" "${expected_peer}" <<'PY'
import json
import sys

raw, prefix, expected_aspath, forbidden_asn, expected_nh, expected_peer = sys.argv[1:7]
try:
    data = json.loads(raw)
except json.JSONDecodeError as exc:
    print(f"invalid JSON from vtysh: {exc}")
    sys.exit(1)

paths = data.get("paths") or []
if not paths:
    print(f"prefix {prefix} not found in BGP table")
    sys.exit(1)

errors = []
for p in paths:
    aspath_obj = p.get("aspath")
    if isinstance(aspath_obj, dict):
        aspath = str(aspath_obj.get("string", "")).strip()
    else:
        aspath = str(aspath_obj or "").strip()

    valid = bool(p.get("valid", False))
    nexthops = [nh.get("ip", "") for nh in (p.get("nexthops") or []) if isinstance(nh, dict)]
    peer_id = (p.get("peer") or {}).get("peerId", "")
    tokens = aspath.split()

    if (
        valid
        and aspath == expected_aspath
        and forbidden_asn not in tokens
        and expected_nh in nexthops
        and peer_id == expected_peer
    ):
        print(f"prefix={prefix} valid=true aspath='{aspath}' (no {forbidden_asn}) nexthop={expected_nh} via_peer={peer_id}")
        sys.exit(0)
    errors.append(f"valid={valid} aspath='{aspath}' nexthops={nexthops} peer={peer_id}")

print(
    f"no matching path for {prefix} "
    f"(want valid=true, aspath='{expected_aspath}', no {forbidden_asn}, nh={expected_nh}, peer={expected_peer}); "
    f"saw: {'; '.join(errors)}"
)
sys.exit(1)
PY
}

# Check 2: client2 has 10.101.0.0/24 with AS path 65001 only (no 65000) and next hop 172.30.10.11.
check_2_client2_receives_c1() {
  local prefix_label="${1:-Check 2}"
  local detail
  if detail="$(verify_frr_route "${C2_CONTAINER}" "${C1_ALLOWED_PREFIX}" "${C1_ASN}" "${RS_ASN}" "${C1_IP}" "${RS_IP}")"; then
    record_pass "${prefix_label}: client2 receives ${C1_ALLOWED_PREFIX} transparently" "${detail}"
    return 0
  else
    record_fail "${prefix_label}: client2 receives ${C1_ALLOWED_PREFIX} transparently" "${detail}"
    return 1
  fi
}

# Check 3: client1 has 10.102.0.0/24 with AS path 65002 only (no 65000) and next hop 172.30.10.12.
check_3_client1_receives_c2() {
  local prefix_label="${1:-Check 3}"
  local detail
  if detail="$(verify_frr_route "${C1_CONTAINER}" "${C2_ALLOWED_PREFIX}" "${C2_ASN}" "${RS_ASN}" "${C2_IP}" "${RS_IP}")"; then
    record_pass "${prefix_label}: client1 receives ${C2_ALLOWED_PREFIX} transparently" "${detail}"
    return 0
  else
    record_fail "${prefix_label}: client1 receives ${C2_ALLOWED_PREFIX} transparently" "${detail}"
    return 1
  fi
}

# Check 4: client2 does NOT contain 10.199.0.0/24 AND route server gobgp output proves policy effect.
# On GoBGP 2.11.0 route-server mode:
#   - 10.199.0.0/24 is received in client1's adj-in (proving client1 advertised it).
#   - Import policy `reject-blocked-prefixes` (matching prefix-set `blocked-prefixes` = 10.199.0.0/24 -> reject)
#     suppresses 10.199.0.0/24 from client2's per-client RIB (`local`) and `adj-out`,
#     while 10.101.0.0/24 passes through both.
check_4_policy_filters_prefix() {
  local prefix_label="${1:-Check 4}"

  local c2_json c2_check
  if ! c2_json="$(docker exec "${C2_CONTAINER}" vtysh -c 'show bgp ipv4 unicast json' 2>/dev/null)"; then
    record_fail "${prefix_label}: RS policy filters ${C1_FILTERED_PREFIX}" "vtysh on ${C2_CONTAINER} failed"
    return 1
  fi

  if ! c2_check="$(python3 - "${c2_json}" "${C1_FILTERED_PREFIX}" <<'PY'
import json
import sys

raw, prefix = sys.argv[1:3]
data = json.loads(raw)
routes = data.get("routes") or {}
if prefix in routes:
    print(f"UNEXPECTED: {prefix} present in client2 BGP table")
    sys.exit(1)
print(f"{prefix} absent from client2 BGP table")
PY
  )"; then
    record_fail "${prefix_label}: RS policy filters ${C1_FILTERED_PREFIX}" "${c2_check}"
    return 1
  fi

  local rs_prefix_set rs_c1_policy rs_c1_adj_in rs_c2_local rs_c2_adj_out
  rs_prefix_set="$(docker exec "${RS_CONTAINER}" gobgp policy prefix 2>&1 || true)"
  rs_c1_policy="$(docker exec "${RS_CONTAINER}" gobgp neighbor "${C1_IP}" policy 2>&1 || true)"
  rs_c1_adj_in="$(docker exec "${RS_CONTAINER}" gobgp neighbor "${C1_IP}" adj-in 2>&1 || true)"
  rs_c2_local="$(docker exec "${RS_CONTAINER}" gobgp neighbor "${C2_IP}" local 2>&1 || true)"
  rs_c2_adj_out="$(docker exec "${RS_CONTAINER}" gobgp neighbor "${C2_IP}" adj-out 2>&1 || true)"

  local reasons=()

  if ! grep -q "blocked-prefixes.*${C1_FILTERED_PREFIX}" <<<"${rs_prefix_set}"; then
    reasons+=("gobgp policy prefix missing blocked-prefixes=${C1_FILTERED_PREFIX}")
  fi
  if ! grep -q "reject-blocked-prefixes" <<<"${rs_c1_policy}" || ! grep -q "reject" <<<"${rs_c1_policy}"; then
    reasons+=("gobgp neighbor ${C1_IP} policy missing reject-blocked-prefixes reject rule")
  fi
  if ! grep -q "${C1_FILTERED_PREFIX}" <<<"${rs_c1_adj_in}"; then
    reasons+=("${C1_FILTERED_PREFIX} not found in RS ${C1_IP} adj-in (client1 must advertise it)")
  fi
  if grep -q "${C1_FILTERED_PREFIX}" <<<"${rs_c2_local}"; then
    reasons+=("${C1_FILTERED_PREFIX} unexpectedly present in RS ${C2_IP} local RIB")
  fi
  if ! grep -q "${C1_ALLOWED_PREFIX}" <<<"${rs_c2_local}"; then
    reasons+=("${C1_ALLOWED_PREFIX} missing from RS ${C2_IP} local RIB")
  fi
  if grep -q "${C1_FILTERED_PREFIX}" <<<"${rs_c2_adj_out}"; then
    reasons+=("${C1_FILTERED_PREFIX} unexpectedly present in RS ${C2_IP} adj-out")
  fi
  if ! grep -q "${C1_ALLOWED_PREFIX}" <<<"${rs_c2_adj_out}"; then
    reasons+=("${C1_ALLOWED_PREFIX} missing from RS ${C2_IP} adj-out")
  fi

  if [[ "${#reasons[@]}" -eq 0 ]]; then
    record_pass "${prefix_label}: RS policy filters ${C1_FILTERED_PREFIX}" \
      "${c2_check}; RS received ${C1_FILTERED_PREFIX} in ${C1_IP} adj-in, rejected via import policy reject-blocked-prefixes, absent from ${C2_IP} local & adj-out (while ${C1_ALLOWED_PREFIX} is present)"
    return 0
  else
    local joined
    joined="$(IFS='; '; echo "${reasons[*]}")"
    record_fail "${prefix_label}: RS policy filters ${C1_FILTERED_PREFIX}" "${joined}"
    return 1
  fi
}

# Check 5: Neither client has a direct BGP session to the other (only 172.30.10.10).
check_5_no_direct_client_peering() {
  local prefix_label="${1:-Check 5}"
  local c1_sum c2_sum detail

  if ! c1_sum="$(docker exec "${C1_CONTAINER}" vtysh -c 'show bgp summary json' 2>/dev/null)"; then
    record_fail "${prefix_label}: no direct client-to-client BGP session" "vtysh on ${C1_CONTAINER} failed"
    return 1
  fi
  if ! c2_sum="$(docker exec "${C2_CONTAINER}" vtysh -c 'show bgp summary json' 2>/dev/null)"; then
    record_fail "${prefix_label}: no direct client-to-client BGP session" "vtysh on ${C2_CONTAINER} failed"
    return 1
  fi

  if detail="$(python3 - "${c1_sum}" "${c2_sum}" "${RS_IP}" <<'PY'
import json
import sys

c1_raw, c2_raw, expected_peer = sys.argv[1:4]
c1 = json.loads(c1_raw)
c2 = json.loads(c2_raw)

def extract_peers(doc):
    peers = {}
    for afi_val in doc.values():
        if isinstance(afi_val, dict) and isinstance(afi_val.get("peers"), dict):
            for ip, info in afi_val["peers"].items():
                peers[ip] = info.get("state", "unknown") if isinstance(info, dict) else "unknown"
    return peers

p1 = extract_peers(c1)
p2 = extract_peers(c2)

if sorted(p1.keys()) != [expected_peer] or sorted(p2.keys()) != [expected_peer]:
    print(f"unexpected peers: client1={sorted(p1.keys())}, client2={sorted(p2.keys())} (expected only [{expected_peer}])")
    sys.exit(1)

if p1[expected_peer] != "Established" or p2[expected_peer] != "Established":
    print(f"peer state not Established: client1->{expected_peer}={p1[expected_peer]}, client2->{expected_peer}={p2[expected_peer]}")
    sys.exit(1)

print(f"client1 peers=[{expected_peer} (Established)], client2 peers=[{expected_peer} (Established)]")
PY
  )"; then
    record_pass "${prefix_label}: no direct client-to-client BGP session" "${detail}"
    return 0
  else
    record_fail "${prefix_label}: no direct client-to-client BGP session" "${detail}"
    return 1
  fi
}

# Check 6: Clean down + up reproducibility and re-verify checks 1-4.
check_6_clean_reproducibility() {
  printf '\n--- Check 6: Clean bring-up reproducibility (down --remove-orphans -> up -d) ---\n'
  if ! docker compose --progress plain down --remove-orphans; then
    record_fail "Check 6: clean bring-up reproducibility" "docker compose down --remove-orphans failed"
    return 1
  fi
  if ! docker compose --progress plain up -d; then
    record_fail "Check 6: clean bring-up reproducibility" "docker compose up -d failed"
    return 1
  fi

  wait_for_convergence

  local sub_failures=0
  check_1_rs_sessions "Check 6.1" || sub_failures=$((sub_failures + 1))
  check_2_client2_receives_c1 "Check 6.2" || sub_failures=$((sub_failures + 1))
  check_3_client1_receives_c2 "Check 6.3" || sub_failures=$((sub_failures + 1))
  check_4_policy_filters_prefix "Check 6.4" || sub_failures=$((sub_failures + 1))

  if [[ "${sub_failures}" -eq 0 ]]; then
    record_pass "Check 6: clean bring-up reproducibility" "All post-restart checks (6.1-6.4) passed after clean down+up"
    return 0
  else
    record_fail "Check 6: clean bring-up reproducibility" "${sub_failures} sub-check(s) failed after clean restart"
    return 1
  fi
}

main() {
  printf '=== GoBGP Route Server Lab Test Suite ===\n'
  wait_for_convergence

  check_1_rs_sessions "Check 1" || true
  check_2_client2_receives_c1 "Check 2" || true
  check_3_client1_receives_c2 "Check 3" || true
  check_4_policy_filters_prefix "Check 4" || true
  check_5_no_direct_client_peering "Check 5" || true
  check_6_clean_reproducibility || true

  printf '\n=== Summary: %d passed, %d failed ===\n' "${PASS_COUNT}" "${FAIL_COUNT}"
  if [[ "${FAIL_COUNT}" -ne 0 ]]; then
    exit 1
  fi
  exit 0
}

main "$@"
