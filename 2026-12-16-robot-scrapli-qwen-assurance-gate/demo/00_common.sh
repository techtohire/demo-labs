#!/usr/bin/env bash
# Shared light-theme helpers for the Robot Framework + Scrapli + Local LLM demo.
# Designed for light terminal backgrounds (white/off-white): dark foreground ANSI
# colors ONLY, zero dark background escapes, zero interactive pauses.

set -euo pipefail

# Light-theme ANSI foreground palette (readable on white backgrounds; no dark bg codes)
C_RESET=$'\033[0m'
C_BOLD=$'\033[1m'
C_BLUE=$'\033[1;34m'
C_CYAN=$'\033[0;36m'
C_GREEN=$'\033[0;32m'
C_RED=$'\033[1;31m'
C_AMBER=$'\033[0;33m'
C_SLATE=$'\033[1;30m'

export LAB_DIR="${RF_LAB_DIR:-$HOME/rf-lab}"
export CI_IP_FILE="${LAB_DIR}/ci_ip.txt"
export SSH_KEY="${HOME}/.ssh/id_ed25519"
export CI_LAB_DIR="/home/netops/rf-lab"
export CI_VENV="${CI_LAB_DIR}/.venv"
export CI_WORK="/home/netops/netops-work"
export DEMO_REPORTS_DIR="/tmp/rf-demo-reports"

SSH_OPTS=(
    -i "${SSH_KEY}"
    -o StrictHostKeyChecking=no
    -o UserKnownHostsFile=/dev/null
    -o LogLevel=ERROR
    -o BatchMode=yes
)

require_ci_ip() {
    if [[ ! -f "${CI_IP_FILE}" ]]; then
        printf '%sERROR: %s not found. Run topology/build_gns3.py first.%s\n' \
            "${C_RED}" "${CI_IP_FILE}" "${C_RESET}" >&2
        exit 1
    fi
    CI_IP="$(tr -d ' \r\n' < "${CI_IP_FILE}")"
    export CI_IP
}

banner() {
    printf '\n%s========================================================================%s\n' "${C_SLATE}" "${C_RESET}"
    printf '%s%s%s\n' "${C_BLUE}" "$1" "${C_RESET}"
    printf '%s========================================================================%s\n' "${C_SLATE}" "${C_RESET}"
}

step() {
    printf '\n%s--- %s ---%s\n' "${C_AMBER}" "$1" "${C_RESET}"
}

ok() {
    printf '%s[OK] %s%s\n' "${C_GREEN}" "$1" "${C_RESET}"
}

warn() {
    printf '%s[NOTE] %s%s\n' "${C_AMBER}" "$1" "${C_RESET}"
}

run_cmd() {
    printf '%s$ %s%s\n' "${C_CYAN}" "$*" "${C_RESET}"
    "$@"
}

ci_ssh() {
    ssh "${SSH_OPTS[@]}" "netops@${CI_IP}" "$@"
}

ci_ssh_tty() {
    ssh -t "${SSH_OPTS[@]}" "netops@${CI_IP}" "$@"
}

ci_run() {
    local cmd="$1"
    printf '%s[ci] $ %s%s\n' "${C_CYAN}" "${cmd}" "${C_RESET}"
    ci_ssh "${cmd}"
}

ci_scp_from() {
    local remote_path="$1"
    local local_path="$2"
    mkdir -p "$(dirname "${local_path}")"
    scp "${SSH_OPTS[@]}" "netops@${CI_IP}:${remote_path}" "${local_path}" >/dev/null
}
