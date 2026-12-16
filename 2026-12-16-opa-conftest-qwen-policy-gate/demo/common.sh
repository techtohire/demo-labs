#!/usr/bin/env bash
# Shared light-theme helpers for camera-ready OPA + Conftest + Qwen demo scripts.
# Uses high-contrast dark ANSI 256-color ink suitable for white/light terminals
# (navy, dark teal, forest green, crimson, charcoal — never yellow or bright white).

set -euo pipefail

export PATH="/usr/local/bin:/usr/bin:/bin:${PATH:-}"

# Light-theme ANSI color palette (dark ink on light background)
C_NAVY=$'\033[1;38;5;18m'
C_TEAL=$'\033[1;38;5;23m'
C_GREEN=$'\033[1;38;5;22m'
C_RED=$'\033[1;38;5;124m'
C_CHARCOAL=$'\033[0;38;5;236m'
C_RESET=$'\033[0m'

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB_DIR="${OPA_LAB_DIR:-$(cd "${SCRIPT_DIR}/.." && pwd)}"
WORK_DIR="${OPA_WORK_DIR:-/home/netops/netops-work}"
BARE_REPO="${OPA_REPO_DIR:-/srv/git/netops.git}"
SYSLOG_FILE="${OPA_SYSLOG_FILE:-/var/log/network-devices.log}"

banner() {
    local title="$1"
    printf "\n%s======================================================================%s\n" "${C_NAVY}" "${C_RESET}"
    printf "%s  %s%s\n" "${C_NAVY}" "${title}" "${C_RESET}"
    printf "%s======================================================================%s\n" "${C_NAVY}" "${C_RESET}"
}

step() {
    local msg="$1"
    printf "\n%s>>> %s%s\n" "${C_NAVY}" "${msg}" "${C_RESET}"
}

info() {
    printf "%s%s%s\n" "${C_CHARCOAL}" "$1" "${C_RESET}"
}

ok() {
    printf "%s[OK] %s%s\n" "${C_GREEN}" "$1" "${C_RESET}"
}

warn() {
    printf "%s[NOTE] %s%s\n" "${C_RED}" "$1" "${C_RESET}"
}

# Echo the exact command in dark teal, then run it (fails fast on error).
run_cmd() {
    printf "%s$ %s%s\n" "${C_TEAL}" "$*" "${C_RESET}"
    "$@"
}

# Echo the exact command and run it without aborting on expected non-zero exit.
# Sets LAST_RC with the command's real exit status.
run_cmd_allow_fail() {
    printf "%s$ %s%s\n" "${C_TEAL}" "$*" "${C_RESET}"
    set +e
    "$@"
    LAST_RC=$?
    set -e
    return 0
}

# Explicit human-in-the-loop approval gate (the ONLY read prompt in demo scripts).
# Pass --yes or set DEMO_AUTO_APPROVE=1 only for non-interactive verification.
confirm_gate() {
    local prompt="$1"
    if [[ "${DEMO_AUTO_APPROVE:-0}" == "1" ]]; then
        ok "Human approval gate auto-confirmed (DEMO_AUTO_APPROVE=1): ${prompt}"
        return 0
    fi
    printf "\n%s[HUMAN APPROVAL GATE] %s [y/N]: %s" "${C_NAVY}" "${prompt}" "${C_RESET}"
    local reply=""
    read -r reply
    case "${reply}" in
        y|Y|yes|YES)
            ok "Approved by human operator."
            return 0
            ;;
        *)
            warn "Not approved by human operator. Aborting without making changes."
            return 1
            ;;
    esac
}
