#!/usr/bin/env bash
# Shared light-theme-friendly terminal helpers for rita-zeek-qwen live demos.
# Strict light-background ANSI palette: dark blue, dark cyan/teal, dark green,
# dark magenta, dark red, bold default (NO light yellow, bright green, or white).

C_RESET=$'\033[0m'
C_BOLD=$'\033[1m'
C_BLUE=$'\033[0;34m'
C_TEAL=$'\033[0;36m'
C_GREEN=$'\033[0;32m'
C_MAGENTA=$'\033[0;35m'
C_RED=$'\033[0;31m'

LAB_DIR="${LAB_DIR:-$HOME/rita-lab}"
SSH_OPTS=(-o BatchMode=yes -o StrictHostKeyChecking=no -o ConnectTimeout=10)

safety_banner() {
  printf "\n%s======================================================================%s\n" "${C_BLUE}" "${C_RESET}"
  printf "%s[LAB SAFETY NOTICE]%s Isolated GNS3 lab only (RFC 1918 / RFC 5737).\n" "${C_MAGENTA}" "${C_RESET}"
  printf "All simulated beacon and triage traffic stays strictly inside this lab.\n"
  printf "No real malware is used and no external or public targets are contacted.\n"
  printf "%s======================================================================%s\n\n" "${C_BLUE}" "${C_RESET}"
}

banner() {
  printf "\n%s%s=== %s ===%s\n" "${C_BOLD}" "${C_BLUE}" "$1" "${C_RESET}"
}

step() {
  printf "\n%s[STEP]%s %s%s%s\n" "${C_TEAL}" "${C_RESET}" "${C_BOLD}" "$1" "${C_RESET}"
}

note() {
  printf "%s[INFO]%s %s\n" "${C_GREEN}" "${C_RESET}" "$1"
}

warn() {
  printf "%s[NOTE]%s %s\n" "${C_MAGENTA}" "${C_RESET}" "$1"
}

# Echo every command clearly before running it.
run_cmd() {
  printf "%s$ %s%s\n" "${C_BLUE}" "$*" "${C_RESET}"
  "$@"
}

run_shell() {
  local cmd="$1"
  printf "%s$ %s%s\n" "${C_BLUE}" "$cmd" "${C_RESET}"
  bash -c "$cmd"
}

is_sensor_host() {
  [[ "$(hostname -s 2>/dev/null || true)" == "sensor" ]]
}

get_sensor_ip() {
  if [[ -n "${SENSOR_IP:-}" ]]; then
    printf "%s\n" "$SENSOR_IP"
    return 0
  fi
  if [[ -f "${LAB_DIR}/sensor_ip.txt" ]]; then
    tr -d '[:space:]' < "${LAB_DIR}/sensor_ip.txt"
    printf "\n"
    return 0
  fi
  printf "%s[ERROR]%s Cannot find %s/sensor_ip.txt; set SENSOR_IP or run on sensor.\n" \
    "${C_RED}" "${C_RESET}" "${LAB_DIR}" >&2
  return 1
}

# Run a command locally if already on sensor, or via SSH from demo-lab.
# Echoes the exact command before execution.
run_on_sensor() {
  local cmd="$1"
  if is_sensor_host; then
    printf "%s[sensor]$ %s%s\n" "${C_TEAL}" "$cmd" "${C_RESET}"
    bash -lc "$cmd"
  else
    local sip
    sip="$(get_sensor_ip)"
    printf "%s[sensor via ssh]$ %s%s\n" "${C_TEAL}" "$cmd" "${C_RESET}"
    ssh "${SSH_OPTS[@]}" "netops@${sip}" "$cmd"
  fi
}

# Interactive TTY version for human approval prompts (triage.py apply).
run_on_sensor_tty() {
  local cmd="$1"
  if is_sensor_host; then
    printf "%s[sensor]$ %s%s\n" "${C_TEAL}" "$cmd" "${C_RESET}"
    bash -lc "$cmd"
  else
    local sip
    sip="$(get_sensor_ip)"
    printf "%s[sensor via ssh -t]$ %s%s\n" "${C_TEAL}" "$cmd" "${C_RESET}"
    ssh -t "${SSH_OPTS[@]}" "netops@${sip}" "$cmd"
  fi
}
