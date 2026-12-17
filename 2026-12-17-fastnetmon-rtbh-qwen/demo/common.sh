#!/usr/bin/env bash
# Shared light-palette formatting and bounded SSH helpers for demo/01..05.
# Light-palette ANSI colors ONLY (dark text, zero dark background codes).
# Never reads or prints ~/fn-lab/.env or host VM addresses.

set -euo pipefail

FN_LAB_DIR="${FN_LAB_DIR:-$HOME/fn-lab}"
DEMO_EVIDENCE_DIR="${DEMO_EVIDENCE_DIR:-$FN_LAB_DIR/demo/last_run_evidence}"

CI_IP="${CI_IP:-$(cat "$HOME/rf-lab/ci_ip.txt" 2>/dev/null || echo 192.168.122.66)}"
CLIENT1_IP="${CLIENT1_IP:-10.20.0.10}"
VYOS_R1_IP="${VYOS_R1_IP:-10.20.0.1}"
FRR_CORE_IP="${FRR_CORE_IP:-10.12.0.2}"
VYOS_R2_IP="${VYOS_R2_IP:-10.23.0.2}"
VICTIM_IP="${VICTIM_IP:-198.51.100.100}"
CANARY_IP="${CANARY_IP:-198.51.100.1}"

SSH_KEY="${SSH_KEY:-$HOME/.ssh/id_ed25519}"
SSH_OPTS=(-n -i "$SSH_KEY" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o BatchMode=yes -o ConnectTimeout=8)
INNER_SSH="ssh -n -i ~/.ssh/id_ed25519 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o BatchMode=yes -o ConnectTimeout=8"

# Light-theme ANSI palette (dark text only; NO dark backgrounds, NO bright yellow/white)
if [ "${NO_COLOR:-0}" = "1" ]; then
  C_BLUE=""
  C_GREEN=""
  C_RED=""
  C_DARK=""
  C_RESET=""
else
  C_BLUE=$'\033[1;34m'
  C_GREEN=$'\033[0;32m'
  C_RED=$'\033[0;31m'
  C_DARK=$'\033[1;30m'
  C_RESET=$'\033[0m'
fi

utc_now() { date -u +"%Y-%m-%dT%H:%M:%SZ"; }
epoch_now() { date -u +%s; }

banner() {
  local title="$1"
  echo ""
  printf "%s======================================================================%s\n" "$C_BLUE" "$C_RESET"
  printf "%s %s%s\n" "$C_BLUE" "$title" "$C_RESET"
  printf "%s Timestamp (UTC): %s%s\n" "$C_DARK" "$(utc_now)" "$C_RESET"
  printf "%s======================================================================%s\n" "$C_BLUE" "$C_RESET"
}

section() {
  local title="$1"
  echo ""
  printf "%s--- %s ---%s\n" "$C_DARK" "$title" "$C_RESET"
}

info() { printf "%s[INFO]%s %s\n" "$C_DARK" "$C_RESET" "$1"; }
pass() { printf "%s[PASS]%s %s\n" "$C_GREEN" "$C_RESET" "$1"; }
fail() { printf "%s[FAIL]%s %s\n" "$C_RED" "$C_RESET" "$1" >&2; }
warn() { printf "%s[WARN]%s %s\n" "$C_RED" "$C_RESET" "$1"; }

echo_cmd() {
  local target="$1"
  local cmd="$2"
  printf "%s$ [%s] %s%s\n" "$C_BLUE" "$target" "$cmd" "$C_RESET"
}

# Quiet remote runners (bounded with timeout)
q_ci() {
  timeout "${CMD_TIMEOUT:-25}" ssh "${SSH_OPTS[@]}" "netops@${CI_IP}" "$1"
}

q_frr() {
  local cmd="$1"
  timeout "${CMD_TIMEOUT:-25}" ssh "${SSH_OPTS[@]}" "netops@${CI_IP}" "${INNER_SSH} netops@${FRR_CORE_IP} $(printf '%q' "$cmd")"
}

q_vyos_r1() {
  local cmd="$1"
  timeout "${CMD_TIMEOUT:-25}" ssh "${SSH_OPTS[@]}" "netops@${CI_IP}" "${INNER_SSH} vyos@${VYOS_R1_IP} $(printf '%q' "$cmd")"
}

q_vyos_r2() {
  local cmd="$1"
  timeout "${CMD_TIMEOUT:-25}" ssh "${SSH_OPTS[@]}" "netops@${CI_IP}" "${INNER_SSH} vyos@${VYOS_R2_IP} $(printf '%q' "$cmd")"
}

q_client1() {
  local cmd="$1"
  timeout "${CMD_TIMEOUT:-25}" ssh "${SSH_OPTS[@]}" "netops@${CI_IP}" "${INNER_SSH} netops@${CLIENT1_IP} $(printf '%q' "$cmd")"
}

# Verbose runners that echo the exact command before executing
run_ci() {
  local cmd="$1"
  echo_cmd "ci" "$cmd"
  q_ci "$cmd"
}

run_frr() {
  local cmd="$1"
  echo_cmd "frr-core" "$cmd"
  q_frr "$cmd"
}

run_vyos_r1() {
  local cmd="$1"
  echo_cmd "vyos-r1" "$cmd"
  q_vyos_r1 "$cmd"
}

run_vyos_r2() {
  local cmd="$1"
  echo_cmd "vyos-r2" "$cmd"
  q_vyos_r2 "$cmd"
}

run_client1() {
  local cmd="$1"
  echo_cmd "client1" "$cmd"
  q_client1 "$cmd"
}

show_lab_file() {
  local rel_path="$1"
  local filter_comments="${2:-0}"
  local full_path="${FN_LAB_DIR}/${rel_path}"
  if [ "$rel_path" = ".env" ] || [[ "$rel_path" == */.env ]]; then
    fail "Refusing to display secret .env file."
    return 1
  fi
  if [ "$filter_comments" = "1" ]; then
    echo_cmd "demo-lab" "grep -Ev '^[[:space:]]*(#|\$)' ~/fn-lab/${rel_path}"
    grep -Ev '^[[:space:]]*(#|$)' "$full_path"
  else
    echo_cmd "demo-lab" "cat ~/fn-lab/${rel_path}"
    cat "$full_path"
  fi
}
