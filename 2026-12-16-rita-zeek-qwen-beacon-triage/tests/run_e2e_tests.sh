#!/usr/bin/env bash
# run_e2e_tests.sh
# Master end-to-end test runner for the rita-zeek-qwen live GNS3 lab.
# Execute inside demo-lab: bash ~/rita-lab/tests/run_e2e_tests.sh
# Writes redacted, timestamped logs under ~/rita-lab/tests/logs/e2e_<UTC_TS>/.

set -uo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib_common.sh
source "$SCRIPT_DIR/lib_common.sh"

RUN_TS="$(date -u +%Y%m%dT%H%M%SZ)"
LOG_DIR="${LOG_DIR:-$SCRIPT_DIR/logs/e2e_${RUN_TS}}"
mkdir -p "$LOG_DIR"
SUMMARY_LOG="$LOG_DIR/e2e_summary.log"

TESTS=(
  "test_01_topology.sh"
  "test_02_mirror_zeek.sh"
  "test_03_rita_scoring.sh"
  "test_04_triage_apply_verify_rollback.sh"
)

declare -A RESULTS
OVERALL_RC=0

{
  printf "============================================================\n"
  printf " rita-zeek-qwen End-to-End Test Suite\n"
  printf " Timestamp (UTC): %s\n" "$RUN_TS"
  printf " Log Directory:   %s\n" "$LOG_DIR"
  printf "============================================================\n"
} | tee "$SUMMARY_LOG"

for t in "${TESTS[@]}"; do
  t_path="$SCRIPT_DIR/$t"
  t_log="$LOG_DIR/${t%.sh}.log"
  if [[ ! -f "$t_path" ]]; then
    printf "${C_RED}[ERROR]${C_RESET} Missing test script: %s\n" "$t_path" | tee -a "$SUMMARY_LOG"
    RESULTS["$t"]="MISSING"
    OVERALL_RC=1
    continue
  fi

  printf "\n${C_BOLD}${C_BLUE}>>> Running %s ...${C_RESET}\n" "$t" | tee -a "$SUMMARY_LOG"
  start_s=$(date +%s)
  bash "$t_path" 2>&1 | redact_stream | tee "$t_log"
  rc=${PIPESTATUS[0]}
  end_s=$(date +%s)
  dur=$((end_s - start_s))

  if [[ $rc -eq 0 ]]; then
    RESULTS["$t"]="PASS (${dur}s)"
    printf "${C_GREEN}<<< %s: PASS (%ds)${C_RESET}\n" "$t" "$dur" | tee -a "$SUMMARY_LOG"
  else
    RESULTS["$t"]="FAIL rc=${rc} (${dur}s)"
    printf "${C_RED}<<< %s: FAIL (rc=%d, %ds)${C_RESET}\n" "$t" "$rc" "$dur" | tee -a "$SUMMARY_LOG"
    OVERALL_RC=1
  fi
done

{
  printf "\n============================================================\n"
  printf " End-to-End Summary (%s)\n" "$RUN_TS"
  printf "============================================================\n"
  for t in "${TESTS[@]}"; do
    printf "  %-42s %s\n" "$t" "${RESULTS[$t]}"
  done
  printf "============================================================\n"
  printf " Logs saved to: %s\n" "$LOG_DIR"
} | tee -a "$SUMMARY_LOG"

exit "$OVERALL_RC"
