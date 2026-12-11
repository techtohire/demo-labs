#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
OUTPUT_DIR=""
export COMPOSE_PROGRESS=plain

usage() {
  cat <<'EOF'
Usage: tests/run_lab_tests.sh [--output-dir <dir>]

Runs full end-to-end automated verification of the Ansible + FRRouting OSPF lab:
  Step 1: Clean lab startup and FRR daemon readiness (zebra + ospfd)
  Step 2: Verify zero published host ports
  Step 3: Verify minimal hand-off state BEFORE Ansible runs
  Step 4: Run Ansible playbook syntax check
  Step 5: Apply Ansible playbook
  Step 6: Wait for OSPF FULL adjacencies and verify all neighbors
  Step 7: Verify routing tables and remote loopbacks via OSPF
  Step 8: Run end-to-end loopback pings (R1 <-> R3)
  Step 9: Re-run Ansible playbook (idempotency) and re-verify OSPF + pings

Options:
  --output-dir <dir>   Optional directory to also save verbatim step logs
  -h, --help           Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --output-dir)
      if [[ $# -lt 2 ]]; then
        echo "ERROR: --output-dir requires a directory argument" >&2
        exit 1
      fi
      OUTPUT_DIR="$2"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "ERROR: Unknown argument: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

cd "${PROJECT_DIR}"

if [[ -n "${OUTPUT_DIR}" ]]; then
  mkdir -p "${OUTPUT_DIR}"
  exec > >(tee "${OUTPUT_DIR}/run_lab_tests.log") 2>&1
fi

ROUTERS=(frr-r1 frr-r2 frr-r3)
ANSIBLE_RUN=(docker compose --profile tools run --rm -T ansible ansible-playbook -i inventory.yml playbooks/configure_ospf.yml)

section() {
  echo
  echo "========================================================================"
  echo "$1"
  echo "========================================================================"
}

run_cmd() {
  echo "+ $*"
  "$@"
}

run_cmd_capture() {
  local __var_name="$1"
  shift
  echo "+ $*"
  local __out
  __out="$("$@" 2>&1)"
  printf '%s\n' "${__out}"
  printf -v "${__var_name}" '%s' "${__out}"
}

fail() {
  echo "FAIL: $*" >&2
  exit 1
}

pass() {
  echo "PASS: $*"
}

check_ospf_neighbors_full() {
  local router expected_count expected_peers out full_count peer
  local -a expected_list

  for router in "${ROUTERS[@]}"; do
    case "${router}" in
      frr-r1) expected_count=1; expected_peers="198.51.100.2" ;;
      frr-r2) expected_count=2; expected_peers="198.51.100.1 198.51.100.3" ;;
      frr-r3) expected_count=1; expected_peers="198.51.100.2" ;;
    esac

    echo "--- ${router} ---"
    run_cmd_capture out docker exec "${router}" vtysh -c "show ip ospf neighbor"

    full_count="$(printf '%s\n' "${out}" | grep -cE '\bFull/' || true)"
    if [[ "${full_count}" -ne "${expected_count}" ]]; then
      fail "${router}: expected ${expected_count} Full OSPF neighbor(s), got ${full_count}"
    fi

    read -r -a expected_list <<< "${expected_peers}"
    for peer in "${expected_list[@]}"; do
      if ! printf '%s\n' "${out}" | grep -qE "^${peer}[[:space:]].*Full/"; then
        fail "${router}: expected OSPF neighbor ${peer} in Full state"
      fi
    done
    pass "${router}: ${full_count}/${expected_count} OSPF neighbor(s) in Full state (${expected_peers})"
  done
}

verify_end_to_end_pings() {
  local ping_r1_to_r3 ping_r3_to_r1

  echo "--- R1 (198.51.100.1) -> R3 (198.51.100.3) ---"
  run_cmd_capture ping_r1_to_r3 docker exec frr-r1 ping -c 4 -I 198.51.100.1 198.51.100.3
  if ! printf '%s\n' "${ping_r1_to_r3}" | grep -Fq "0% packet loss"; then
    fail "Ping R1 -> R3 did not achieve 0% packet loss"
  fi
  pass "Ping R1 (198.51.100.1) -> R3 (198.51.100.3) succeeded with 0% packet loss"

  echo "--- R3 (198.51.100.3) -> R1 (198.51.100.1) ---"
  run_cmd_capture ping_r3_to_r1 docker exec frr-r3 ping -c 4 -I 198.51.100.3 198.51.100.1
  if ! printf '%s\n' "${ping_r3_to_r1}" | grep -Fq "0% packet loss"; then
    fail "Ping R3 -> R1 did not achieve 0% packet loss"
  fi
  pass "Ping R3 (198.51.100.3) -> R1 (198.51.100.1) succeeded with 0% packet loss"
}

# ------------------------------------------------------------------------------
# Step 1: Clean lab startup and FRR daemon readiness
# ------------------------------------------------------------------------------
section "STEP 1: Clean lab startup & FRR daemon readiness"
run_cmd docker compose down -v --remove-orphans
run_cmd docker compose up -d

echo "Waiting up to 30s for zebra and ospfd to be ready on ${ROUTERS[*]}..."
for router in "${ROUTERS[@]}"; do
  ready=0
  for _ in $(seq 1 30); do
    daemons_out="$(docker exec "${router}" vtysh -c "show daemons" 2>/dev/null || true)"
    if printf '%s\n' "${daemons_out}" | grep -qw "zebra" && printf '%s\n' "${daemons_out}" | grep -qw "ospfd"; then
      ready=1
      break
    fi
    sleep 1
  done
  if [[ "${ready}" -ne 1 ]]; then
    fail "${router}: FRR daemons zebra + ospfd did not become ready within 30s"
  fi
  echo "--- ${router} daemons ---"
  run_cmd docker exec "${router}" vtysh -c "show daemons"
done
pass "All 3 routers are running with zebra and ospfd ready"

# ------------------------------------------------------------------------------
# Step 2: Verify zero published host ports
# ------------------------------------------------------------------------------
section "STEP 2: Verify zero published host ports"
run_cmd docker compose ps
run_cmd docker ps --filter name=frr- --format "table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}"

ports_check="$(docker ps --filter name=frr- --format "{{.Names}}|{{.Ports}}")"
found_count=0
while IFS='|' read -r cname cports; do
  [[ -z "${cname}" ]] && continue
  found_count=$((found_count + 1))
  if [[ -n "${cports}" ]]; then
    fail "Container ${cname} has published host ports: ${cports}"
  fi
done <<< "${ports_check}"

if [[ "${found_count}" -ne 3 ]]; then
  fail "Expected 3 running frr-* containers, found ${found_count}"
fi
pass "Zero published host ports across all 3 FRR containers"

# ------------------------------------------------------------------------------
# Step 3: Verify minimal hand-off state BEFORE Ansible runs
# ------------------------------------------------------------------------------
section "STEP 3: Verify minimal hand-off state BEFORE Ansible runs"
for router in "${ROUTERS[@]}"; do
  echo "--- ${router} pre-Ansible state ---"
  run_cmd_capture pre_cfg docker exec "${router}" vtysh -c "show running-config"
  run_cmd_capture pre_nbr docker exec "${router}" vtysh -c "show ip ospf neighbor"
  run_cmd_capture pre_rte docker exec "${router}" vtysh -c "show ip route"

  if printf '%s\n' "${pre_cfg}" | grep -qE '^router ospf'; then
    fail "${router}: unexpected 'router ospf' config before Ansible runs"
  fi
  if printf '%s\n' "${pre_cfg}" | grep -Fq "198.51.100."; then
    fail "${router}: unexpected 198.51.100.x loopback config before Ansible runs"
  fi
  if printf '%s\n' "${pre_nbr}" | grep -qE '([0-9]+\.){3}[0-9]+|Full'; then
    fail "${router}: unexpected OSPF neighbors before Ansible runs"
  fi
  if printf '%s\n' "${pre_rte}" | grep -Fq "198.51.100."; then
    fail "${router}: unexpected 198.51.100.x route before Ansible runs"
  fi
done
pass "All 3 routers verified in minimal hand-off state before Ansible"

# ------------------------------------------------------------------------------
# Step 4: Run Ansible playbook syntax check
# ------------------------------------------------------------------------------
section "STEP 4: Ansible playbook syntax check"
run_cmd "${ANSIBLE_RUN[@]}" --syntax-check
pass "Ansible playbook syntax check passed"

# ------------------------------------------------------------------------------
# Step 5: Apply the Ansible playbook
# ------------------------------------------------------------------------------
section "STEP 5: Apply Ansible playbook"
run_cmd_capture apply_out "${ANSIBLE_RUN[@]}"
if printf '%s\n' "${apply_out}" | grep -qE 'unreachable=[1-9]|failed=[1-9]'; then
  fail "Ansible playbook apply reported failed or unreachable hosts"
fi
pass "Ansible playbook applied cleanly to all 3 routers"

# ------------------------------------------------------------------------------
# Step 6: Wait up to 30s for OSPF FULL adjacencies and assert states
# ------------------------------------------------------------------------------
section "STEP 6: OSPF FULL adjacency convergence & verification"
echo "Polling up to 30s for all OSPF adjacencies to reach Full (R1:1, R2:2, R3:1)..."
converged=0
for attempt in $(seq 1 30); do
  r1_full="$(docker exec frr-r1 vtysh -c "show ip ospf neighbor" 2>/dev/null | grep -cE '\bFull/' || true)"
  r2_full="$(docker exec frr-r2 vtysh -c "show ip ospf neighbor" 2>/dev/null | grep -cE '\bFull/' || true)"
  r3_full="$(docker exec frr-r3 vtysh -c "show ip ospf neighbor" 2>/dev/null | grep -cE '\bFull/' || true)"
  if [[ "${r1_full}" -eq 1 && "${r2_full}" -eq 2 && "${r3_full}" -eq 1 ]]; then
    echo "Converged to Full on all routers after ${attempt}s."
    converged=1
    break
  fi
  sleep 1
done

if [[ "${converged}" -ne 1 ]]; then
  echo "Current neighbor state on timeout:"
  for router in "${ROUTERS[@]}"; do
    echo "--- ${router} ---"
    docker exec "${router}" vtysh -c "show ip ospf neighbor" || true
  done
  fail "OSPF adjacencies did not reach Full on all routers within 30s"
fi

check_ospf_neighbors_full

# ------------------------------------------------------------------------------
# Step 7: Verify routing tables and remote loopbacks via OSPF
# ------------------------------------------------------------------------------
section "STEP 7: Routing table & OSPF remote loopback verification"
echo "Waiting up to 30s for OSPF SPF to install all remote /32 loopbacks..."
routes_ready=0
for attempt in $(seq 1 30); do
  r1_ospf="$(docker exec frr-r1 vtysh -c "show ip route ospf" 2>/dev/null || true)"
  r2_ospf="$(docker exec frr-r2 vtysh -c "show ip route ospf" 2>/dev/null || true)"
  r3_ospf="$(docker exec frr-r3 vtysh -c "show ip route ospf" 2>/dev/null || true)"
  if printf '%s\n' "${r1_ospf}" | grep -Fq "198.51.100.2/32" && \
     printf '%s\n' "${r1_ospf}" | grep -Fq "198.51.100.3/32" && \
     printf '%s\n' "${r2_ospf}" | grep -Fq "198.51.100.1/32" && \
     printf '%s\n' "${r2_ospf}" | grep -Fq "198.51.100.3/32" && \
     printf '%s\n' "${r3_ospf}" | grep -Fq "198.51.100.1/32" && \
     printf '%s\n' "${r3_ospf}" | grep -Fq "198.51.100.2/32"; then
    echo "All remote OSPF /32 loopback routes installed after ${attempt}s."
    routes_ready=1
    break
  fi
  sleep 1
done

if [[ "${routes_ready}" -ne 1 ]]; then
  echo "Current OSPF routing tables on timeout:"
  for router in "${ROUTERS[@]}"; do
    echo "--- ${router} ---"
    docker exec "${router}" vtysh -c "show ip route ospf" || true
  done
  fail "Remote OSPF /32 loopback routes were not installed on all routers within 30s"
fi

for router in "${ROUTERS[@]}"; do
  echo "--- ${router} routing tables ---"
  run_cmd_capture rte_all docker exec "${router}" vtysh -c "show ip route"
  run_cmd_capture rte_ospf docker exec "${router}" vtysh -c "show ip route ospf"

  for lo_cidr in 198.51.100.1/32 198.51.100.2/32 198.51.100.3/32; do
    if ! printf '%s\n' "${rte_all}" | grep -Fq "${lo_cidr}"; then
      fail "${router}: loopback ${lo_cidr} missing from 'show ip route'"
    fi
  done

  case "${router}" in
    frr-r1) remote_los=(198.51.100.2/32 198.51.100.3/32) ;;
    frr-r2) remote_los=(198.51.100.1/32 198.51.100.3/32) ;;
    frr-r3) remote_los=(198.51.100.1/32 198.51.100.2/32) ;;
  esac

  for remote_lo in "${remote_los[@]}"; do
    if ! printf '%s\n' "${rte_ospf}" | grep -Fq "${remote_lo}"; then
      fail "${router}: remote loopback ${remote_lo} missing from 'show ip route ospf'"
    fi
  done
  pass "${router}: all 3 loopbacks present in routing table; remote loopbacks (${remote_los[*]}) learned via OSPF"
done

# ------------------------------------------------------------------------------
# Step 8: End-to-end ping between far routers' loopbacks
# ------------------------------------------------------------------------------
section "STEP 8: End-to-end loopback ping verification (R1 <-> R3)"
verify_end_to_end_pings

# ------------------------------------------------------------------------------
# Step 9: Idempotency re-run of Ansible playbook & re-verification
# ------------------------------------------------------------------------------
section "STEP 9: Idempotency re-run & post-rerun verification"
run_cmd_capture idemp_out "${ANSIBLE_RUN[@]}"
if printf '%s\n' "${idemp_out}" | grep -qE 'unreachable=[1-9]|failed=[1-9]'; then
  fail "Idempotency Ansible run reported failed or unreachable hosts"
fi
if printf '%s\n' "${idemp_out}" | grep -qE 'changed=[1-9]'; then
  fail "Idempotency Ansible run expected changed=0 across all hosts"
fi
pass "Idempotency Ansible run reported 0 changes across all 3 routers"

echo "Re-verifying OSPF neighbors after idempotency apply..."
check_ospf_neighbors_full

echo "Re-verifying end-to-end pings after idempotency apply..."
verify_end_to_end_pings

section "ALL LAB TESTS PASSED"
echo "Lab stack remains running cleanly (frr-r1, frr-r2, frr-r3)."
