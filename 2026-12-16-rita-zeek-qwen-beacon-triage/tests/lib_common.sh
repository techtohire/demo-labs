#!/usr/bin/env bash
# Shared helper library for rita-zeek-qwen end-to-end tests.
# Designed to run inside demo-lab (~/rita-lab/tests/).
# NEVER prints, echoes, cats, or logs .env values (LLM_BASE_URL or LLM_API_KEY).

set -uo pipefail

LAB_DIR="${LAB_DIR:-$HOME/rita-lab}"
TESTS_DIR="${TESTS_DIR:-$LAB_DIR/tests}"
SENSOR_IP_FILE="${SENSOR_IP_FILE:-$LAB_DIR/sensor_ip.txt}"
SENSOR_USER="${SENSOR_USER:-netops}"
GNS3_PROJECT_NAME="${GNS3_PROJECT_NAME:-rita-zeek-qwen}"
LAB_DEVICE_PASSWORD="${LAB_DEVICE_PASSWORD:-ChangeMe-Lab-Passw0rd}"
RITA_DATASET="${RITA_DATASET:-branch_lab}"

# Light-theme-friendly ANSI colors (readable on white backgrounds; no light yellow/white)
if [[ -t 1 ]]; then
  C_BLUE='\033[0;34m'
  C_TEAL='\033[0;36m'
  C_GREEN='\033[0;32m'
  C_RED='\033[0;31m'
  C_MAGENTA='\033[0;35m'
  C_BOLD='\033[1m'
  C_RESET='\033[0m'
else
  C_BLUE='' C_TEAL='' C_GREEN='' C_RED='' C_MAGENTA='' C_BOLD='' C_RESET=''
fi

PASS_COUNT=0
FAIL_COUNT=0

section() {
  printf "\n${C_BOLD}${C_BLUE}=== %s ===${C_RESET}\n" "$1"
}

info() {
  printf "${C_TEAL}[INFO]${C_RESET} %s\n" "$1"
}

pass() {
  PASS_COUNT=$((PASS_COUNT + 1))
  printf "${C_GREEN}[PASS]${C_RESET} %s\n" "$1"
}

fail() {
  FAIL_COUNT=$((FAIL_COUNT + 1))
  printf "${C_RED}[FAIL]${C_RESET} %s\n" "$1"
}

load_sensor_ip() {
  if [[ -n "${SENSOR_IP:-}" ]]; then
    return 0
  fi
  if [[ ! -f "$SENSOR_IP_FILE" ]]; then
    fail "Sensor IP file not found: $SENSOR_IP_FILE"
    return 1
  fi
  SENSOR_IP="$(tr -d ' \t\r\n' < "$SENSOR_IP_FILE")"
  if [[ -z "$SENSOR_IP" ]]; then
    fail "Sensor IP file is empty: $SENSOR_IP_FILE"
    return 1
  fi
  export SENSOR_IP
  return 0
}

SSH_OPTS=(
  -o StrictHostKeyChecking=no
  -o UserKnownHostsFile=/dev/null
  -o BatchMode=yes
  -o ConnectTimeout=10
  -o LogLevel=ERROR
)

ssh_sensor() {
  load_sensor_ip || return 1
  ssh "${SSH_OPTS[@]}" "${SENSOR_USER}@${SENSOR_IP}" "$@"
}

# Redact any secrets/URLs loaded from ~/rita-lab/.env from stdin -> stdout.
# Uses python3 -u -c (never a heredoc) so stdin stays attached to the pipe.
# Never prints the secret values themselves.
redact_stream() {
  python3 -u -c '
import os, re, sys

env_path = sys.argv[1]
secrets = []
if os.path.isfile(env_path):
    with open(env_path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip("\"").strip("\x27")
            if k in ("LLM_BASE_URL", "LLM_API_KEY", "OPENAI_API_KEY", "OPENAI_BASE_URL") and len(v) >= 6:
                secrets.append((k, v))

cf_re = re.compile(r"https?://[A-Za-z0-9._-]+\.tunnel\.invalid(?:/[^\s\"\x27]*)?")
bearer_re = re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._~+/-]{8,}=*")

for chunk in sys.stdin:
    for k, v in secrets:
        tag = "[REDACTED_LLM_URL]" if "URL" in k else "[REDACTED_LLM_KEY]"
        chunk = chunk.replace(v, tag)
        if "URL" in k:
            m = re.match(r"https?://([^/]+)", v)
            if m:
                chunk = chunk.replace(m.group(1), "[REDACTED_LLM_HOST]")
    chunk = cf_re.sub("[REDACTED_LLM_URL]", chunk)
    chunk = bearer_re.sub(r"\1[REDACTED_LLM_KEY]", chunk)
    sys.stdout.write(chunk)
    sys.stdout.flush()
' "$LAB_DIR/.env"
}

print_summary() {
  local test_name="$1"
  printf "\n${C_BOLD}${C_MAGENTA}--- %s Summary: %d passed, %d failed ---${C_RESET}\n" \
    "$test_name" "$PASS_COUNT" "$FAIL_COUNT"
  if [[ "$FAIL_COUNT" -gt 0 ]]; then
    return 1
  fi
  return 0
}
