#!/usr/bin/env bash
# Shared light-theme-friendly helper library for live operator demo scripts.
# Runs inside the control node (ctrl) at ~/copilot-lab.

set -euo pipefail

LAB_DIR="${LAB_DIR:-$HOME/copilot-lab}"
VENV_PY="${VENV_PY:-$LAB_DIR/.venv/bin/python}"
ENV_FILE="${ENV_FILE:-$LAB_DIR/.env}"
DEMO_PAUSE="${DEMO_PAUSE:-0}"
DEMO_PROMPT="${DEMO_PROMPT:-netops@ctrl:~/copilot-lab\$ }"

# Light-theme safe ANSI palette (high contrast on white/light backgrounds; no bright yellow/white).
if [[ -t 1 && -z "${NO_COLOR:-}" ]]; then
  C_RESET=$'\033[0m'
  C_BOLD=$'\033[1m'
  C_HEADER=$'\033[1;34m'   # Bold dark blue
  C_CMD=$'\033[1;30m'      # Bold charcoal/black
  C_OK=$'\033[0;32m'       # Dark green
  C_ERR=$'\033[0;31m'      # Dark red
  C_INFO=$'\033[0;34m'     # Dark blue
else
  C_RESET=""
  C_BOLD=""
  C_HEADER=""
  C_CMD=""
  C_OK=""
  C_ERR=""
  C_INFO=""
fi

banner() {
  local title="$1"
  echo
  printf '%s========================================================================%s\n' "$C_HEADER" "$C_RESET"
  printf '%s  %s%s\n' "$C_HEADER" "$title" "$C_RESET"
  printf '%s========================================================================%s\n' "$C_HEADER" "$C_RESET"
}

note() {
  printf '%s[INFO]%s %s\n' "$C_INFO" "$C_RESET" "$1"
}

pass_msg() {
  printf '%s[PASS]%s %s\n' "$C_OK" "$C_RESET" "$1"
}

fail_msg() {
  printf '%s[FAIL]%s %s\n' "$C_ERR" "$C_RESET" "$1"
}

pause_step() {
  if [[ "$DEMO_PAUSE" == "1" && -t 0 ]]; then
    local msg="${1:-Press Enter to continue...}"
    printf '\n%s%s%s ' "$C_INFO" "$msg" "$C_RESET"
    read -r _
  fi
}

# Print a command cleanly with the lab prompt and execute it.
run_cmd() {
  local cmd="$*"
  echo
  printf '%s%s%s%s\n' "$C_BOLD" "$DEMO_PROMPT" "$C_CMD" "$cmd"
  printf '%s' "$C_RESET"
  eval "$cmd"
}

require_ctrl_env() {
  if [[ ! -d "$LAB_DIR" ]]; then
    fail_msg "Lab directory not found: $LAB_DIR"
    exit 1
  fi
  cd "$LAB_DIR"
  if [[ ! -x "$VENV_PY" ]]; then
    fail_msg "Python venv not found at $VENV_PY"
    exit 1
  fi
}
