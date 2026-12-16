#!/usr/bin/env bash
# End-to-end live verification runner for the OPA + Conftest + Qwen NetOps lab.
#
# Designed to run directly on the `ci` node (/home/netops/opa-lab/tests/run_e2e.sh).
# Exercises every stage against the REAL GNS3 routers (vyos-r1, frr-core, vyos-r2),
# real client1 host, real bare Git repo + hooks, real OPA/Conftest binaries, and
# the live qwen4-35b-a3b LLM endpoint (with strict secret redaction).
set -euo pipefail

export PATH="/usr/local/bin:/usr/bin:/bin:${PATH:-}"

LAB_DIR="${OPA_LAB_DIR:-/home/netops/opa-lab}"
REPO_DIR="${OPA_REPO_DIR:-/srv/git/netops.git}"
WORK_DIR="${OPA_WORK_DIR:-/home/netops/netops-work}"
OUT_DIR="${LAB_DIR}/tests/out"
LOG_FILE="${1:-${LAB_DIR}/tests/observed_run.log}"

mkdir -p "${OUT_DIR}/live_baseline" "${OUT_DIR}/audit" "${OUT_DIR}/live_compliant" "${OUT_DIR}/live_rollback"
rm -f "${OUT_DIR}/stage_results.jsonl"

ts() {
    date -u +"%Y-%m-%dT%H:%M:%SZ"
}

banner() {
    echo ""
    echo "========================================================================"
    echo "[$(ts)] $1"
    echo "========================================================================"
}

log_cmd() {
    echo ""
    echo "\$ $*"
}

record_stage() {
    local stage="$1"
    local status="$2"
    local detail="$3"
    python3 - "${OUT_DIR}/stage_results.jsonl" "${stage}" "${status}" "${detail}" <<'PYEOF'
import json, sys, datetime
path, stage, status, detail = sys.argv[1:5]
rec = {
    "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "stage": stage,
    "status": status,
    "detail": detail,
}
with open(path, "a", encoding="utf-8") as fh:
    fh.write(json.dumps(rec) + "\n")
PYEOF
}

fail() {
    echo "[E2E FAIL] $1" >&2
    record_stage "${CURRENT_STAGE:-unknown}" "FAIL" "$1"
    exit 1
}

run_main() {
    cd "${LAB_DIR}"

    banner "E2E TEST SUITE START (host=$(hostname), user=$(whoami), lab=${LAB_DIR})"
    echo "Date (UTC): $(ts)"
    echo "NOTE: .env secrets (LLM_BASE_URL, LLM_API_KEY) are never printed or logged."

    # -------------------------------------------------------------------------
    # STAGE 0: Reset routers to seeded baseline & reset CI bare repo
    # -------------------------------------------------------------------------
    CURRENT_STAGE="stage_0_reset"
    banner "STAGE 0: Reset routers to seeded baseline & reset bare git repo"

    if [[ ! -f "${LAB_DIR}/.env" ]]; then
        fail "Missing ${LAB_DIR}/.env"
    fi
    ENV_MODE="$(stat -c '%a' "${LAB_DIR}/.env")"
    echo "Verified .env exists with permissions: ${ENV_MODE}"
    if [[ "${ENV_MODE}" != "600" ]]; then
        fail "Expected .env permissions 600, got ${ENV_MODE}"
    fi

    log_cmd "python3 devices/rollback.py --target baseline"
    python3 "${LAB_DIR}/devices/rollback.py" --target baseline
    echo "[exit_code=0]"

    log_cmd "bash ci/setup_ci_repo.sh --force"
    bash "${LAB_DIR}/ci/setup_ci_repo.sh" --force
    echo "[exit_code=0]"

    record_stage "${CURRENT_STAGE}" "PASS" "Routers restored to baseline and CI repo cleanly reset"

    # -------------------------------------------------------------------------
    # STAGE 1: Live Export of Baseline Configs
    # -------------------------------------------------------------------------
    CURRENT_STAGE="stage_1_live_export"
    banner "STAGE 1: Live SSH export from vyos-r1, frr-core, vyos-r2"

    log_cmd "python3 devices/export_configs.py --out-dir ${OUT_DIR}/live_baseline"
    python3 "${LAB_DIR}/devices/export_configs.py" --out-dir "${OUT_DIR}/live_baseline"
    echo "[exit_code=0]"

    log_cmd "ls -la ${OUT_DIR}/live_baseline"
    ls -la "${OUT_DIR}/live_baseline"

    for dev in vyos-r1 frr-core vyos-r2; do
        if [[ ! -s "${OUT_DIR}/live_baseline/${dev}.json" ]]; then
            fail "Missing or empty exported JSON for ${dev}"
        fi
    done

    python3 - "${OUT_DIR}/live_baseline" <<'PYEOF'
import json, sys
from pathlib import Path
out = Path(sys.argv[1])
for dev in ("vyos-r1", "frr-core", "vyos-r2"):
    d = json.loads((out / f"{dev}.json").read_text(encoding="utf-8"))
    assert d["schema_version"] == "1.0", f"{dev}: bad schema_version"
    assert d["device"] == dev, f"{dev}: bad device field"
    print(f"  [OK] {dev}: schema={d['schema_version']} platform={d['platform']} role={d['role']} mgmt={d['management_ip']} ssh_listen={d['ssh']['listen_addresses']} syslog={d['logging']['remote_syslog_hosts']} ntp={d['ntp']['servers']}")
PYEOF

    record_stage "${CURRENT_STAGE}" "PASS" "All 3 live routers exported valid schema v1.0 baseline JSON"

    # -------------------------------------------------------------------------
    # STAGE 2: Policy Toolchain, Unit Tests, PolicyGen Log & Live LLM Health
    # -------------------------------------------------------------------------
    CURRENT_STAGE="stage_2_policy_llm_health"
    banner "STAGE 2: OPA/Conftest versions, policy checks/tests, policygen log & LLM ping"

    log_cmd "opa version"
    opa version
    echo "[exit_code=0]"

    log_cmd "conftest --version"
    conftest --version
    echo "[exit_code=0]"

    log_cmd "opa fmt --diff policy/*.rego"
    FMT_DIFF="$(opa fmt --diff "${LAB_DIR}"/policy/*.rego)"
    if [[ -n "${FMT_DIFF}" ]]; then
        echo "${FMT_DIFF}"
        fail "opa fmt --diff returned formatting differences"
    fi
    echo "(no formatting diffs)"
    echo "[exit_code=0]"

    log_cmd "opa check policy/*.rego"
    opa check "${LAB_DIR}"/policy/*.rego
    echo "[exit_code=0]"

    log_cmd "opa test -v policy/*.rego"
    OPA_TEST_OUT="$(opa test -v "${LAB_DIR}"/policy/*.rego 2>&1)"
    echo "${OPA_TEST_OUT}"
    echo "[exit_code=0]"
    if ! grep -q "PASS: 26/26" <<< "${OPA_TEST_OUT}"; then
        fail "Expected PASS: 26/26 from opa test -v policy/*.rego"
    fi

    log_cmd "python3 -c '<verify policy/policygen_log.json 3-round loop>'"
    python3 - "${LAB_DIR}/policy/policygen_log.json" <<'PYEOF'
import json, sys
log = json.loads(open(sys.argv[1], encoding="utf-8").read())
assert log["rounds_executed"] == 3, f"expected 3 rounds, got {log['rounds_executed']}"
assert log["succeeded"] is True, "expected succeeded=True"
assert log["final_verification"]["pass_count"] == 26
assert log["final_verification"]["test_count"] == 26
for r in log["rounds"]:
    print(f"  Round {r['round']}: all_passed={r['all_passed']} errors={r['errors_summary']} latency={r['llm']['latency_seconds']}s tokens={r['llm']['total_tokens']}")
assert log["rounds"][0]["all_passed"] is False
assert log["rounds"][1]["all_passed"] is False
assert log["rounds"][2]["all_passed"] is True
print("  [OK] Verified real 3-round OPA error-catching loop in policy/policygen_log.json")
PYEOF
    echo "[exit_code=0]"

    log_cmd "python3 policy/llm_client.py --check --ping"
    LLM_PING_OUT="$(python3 "${LAB_DIR}/policy/llm_client.py" --check --ping 2>&1)"
    echo "${LLM_PING_OUT}"
    echo "[exit_code=0]"
    if ! grep -q "\[OK\] Chat completion succeeded" <<< "${LLM_PING_OUT}"; then
        fail "LLM ping did not report success"
    fi

    record_stage "${CURRENT_STAGE}" "PASS" "OPA 26/26 pass, 3-round policygen log verified, LLM live ping OK"

    # -------------------------------------------------------------------------
    # STAGE 3: Live Baseline Conftest Audit + Live LLM Explanations
    # -------------------------------------------------------------------------
    CURRENT_STAGE="stage_3_baseline_audit_llm"
    banner "STAGE 3: Live baseline Conftest audit (expect 20 failures) + LLM explanation"

    log_cmd "conftest test --no-color -p policy/ ${OUT_DIR}/live_baseline/vyos-r1.json ${OUT_DIR}/live_baseline/frr-core.json ${OUT_DIR}/live_baseline/vyos-r2.json"
    set +e
    CT_BASE_OUT="$(conftest test --no-color -p "${LAB_DIR}/policy/" \
        "${OUT_DIR}/live_baseline/vyos-r1.json" \
        "${OUT_DIR}/live_baseline/frr-core.json" \
        "${OUT_DIR}/live_baseline/vyos-r2.json" 2>&1)"
    CT_BASE_RC=$?
    set -e
    echo "${CT_BASE_OUT}"
    echo "[exit_code=${CT_BASE_RC}]"

    if [[ "${CT_BASE_RC}" -eq 0 ]]; then
        fail "Expected non-zero exit from baseline conftest test, got 0"
    fi
    if ! grep -q "20 failures" <<< "${CT_BASE_OUT}"; then
        fail "Expected 20 failures on baseline configs"
    fi

    log_cmd "python3 policy/audit.py --policy-dir policy --configs ${OUT_DIR}/live_baseline/vyos-r1.json ${OUT_DIR}/live_baseline/frr-core.json ${OUT_DIR}/live_baseline/vyos-r2.json --report-json ${OUT_DIR}/audit/audit_report.json --report-md ${OUT_DIR}/audit/audit_report.md"
    python3 "${LAB_DIR}/policy/audit.py" \
        --policy-dir "${LAB_DIR}/policy" \
        --configs \
            "${OUT_DIR}/live_baseline/vyos-r1.json" \
            "${OUT_DIR}/live_baseline/frr-core.json" \
            "${OUT_DIR}/live_baseline/vyos-r2.json" \
        --report-json "${OUT_DIR}/audit/audit_report.json" \
        --report-md "${OUT_DIR}/audit/audit_report.md"
    echo "[exit_code=0]"

    python3 - "${OUT_DIR}/audit/audit_report.json" <<'PYEOF'
import json, sys
rep = json.loads(open(sys.argv[1], encoding="utf-8").read())
assert rep["applied_changes"] is False, "audit.py must never apply changes"
assert rep["total_violations"] == 20, f"expected 20 violations, got {rep['total_violations']}"
expected_per_dev = {"vyos-r1": 6, "frr-core": 7, "vyos-r2": 7}
seen = {}
total_findings = 0
for dev in rep["devices"]:
    name = dev["device"]
    seen[name] = dev["violation_count"]
    fc = len(dev.get("findings", []))
    total_findings += fc
    print(f"  [OK] {name}: violations={dev['violation_count']}, findings_explained={fc}, validation={dev.get('validation_summary')}")
    assert fc == dev["violation_count"], f"{name}: expected {dev['violation_count']} findings, got {fc}"
assert seen == expected_per_dev, f"per-device violation mismatch: {seen} != {expected_per_dev}"
assert total_findings == 20
print(f"  [OK] All {total_findings}/20 violations explained with validator flags recorded.")
PYEOF

    record_stage "${CURRENT_STAGE}" "PASS" "Baseline conftest reported 20 failures (6+7+7); LLM explained all 20 with validator flags"

    # -------------------------------------------------------------------------
    # STAGE 4: CI Gate Reject (non-compliant candidate)
    # -------------------------------------------------------------------------
    CURRENT_STAGE="stage_4_ci_gate_reject"
    banner "STAGE 4: CI Gate REJECT test (push noncompliant_candidate -> expect BLOCKED)"

    BEFORE_REJECT_HEAD="$(git --git-dir="${REPO_DIR}" rev-parse refs/heads/main)"
    echo "Bare repo refs/heads/main BEFORE push: ${BEFORE_REJECT_HEAD}"

    log_cmd "cp devices/noncompliant_candidate/* -> ${WORK_DIR}/devices/ && git commit && git push origin main"
    cp "${LAB_DIR}/devices/noncompliant_candidate/vyos-r1.set" "${WORK_DIR}/devices/vyos-r1.set"
    cp "${LAB_DIR}/devices/noncompliant_candidate/vyos-r2.set" "${WORK_DIR}/devices/vyos-r2.set"
    cp "${LAB_DIR}/devices/noncompliant_candidate/frr-core/frr.conf" "${WORK_DIR}/devices/frr-core/frr.conf"
    cp "${LAB_DIR}/devices/noncompliant_candidate/frr-core/host.json" "${WORK_DIR}/devices/frr-core/host.json"
    if [[ -f "${LAB_DIR}/devices/noncompliant_candidate/frr-core/daemons" ]]; then
        cp "${LAB_DIR}/devices/noncompliant_candidate/frr-core/daemons" "${WORK_DIR}/devices/frr-core/daemons"
    fi

    (
        cd "${WORK_DIR}"
        git add -A
        git status --short
        git commit -m "Test non-compliant candidate change (should be rejected by CI gate)"
    )

    set +e
    PUSH_REJECT_OUT="$(cd "${WORK_DIR}" && git push origin main 2>&1)"
    PUSH_REJECT_RC=$?
    set -e
    echo "${PUSH_REJECT_OUT}"
    echo "[exit_code=${PUSH_REJECT_RC}]"

    if [[ "${PUSH_REJECT_RC}" -eq 0 ]]; then
        fail "Expected non-zero exit from non-compliant git push, got 0"
    fi
    if ! grep -q "\[CI GATE REJECTED\]" <<< "${PUSH_REJECT_OUT}"; then
        fail "Rejected push output missing [CI GATE REJECTED]"
    fi
    if ! grep -q "5 failures" <<< "${PUSH_REJECT_OUT}"; then
        fail "Rejected push output missing expected '5 failures' summary"
    fi

    AFTER_REJECT_HEAD="$(git --git-dir="${REPO_DIR}" rev-parse refs/heads/main)"
    echo "Bare repo refs/heads/main AFTER rejected push: ${AFTER_REJECT_HEAD}"
    if [[ "${BEFORE_REJECT_HEAD}" != "${AFTER_REJECT_HEAD}" ]]; then
        fail "Bare repo HEAD advanced despite pre-receive rejection!"
    fi
    echo "[OK] Bare repo HEAD unchanged (${AFTER_REJECT_HEAD})."

    log_cmd "git -C ${WORK_DIR} reset --hard origin/main"
    git -C "${WORK_DIR}" reset --hard origin/main
    echo "[exit_code=0]"

    record_stage "${CURRENT_STAGE}" "PASS" "Non-compliant push rejected with 5 failures; bare repo HEAD unchanged"

    # -------------------------------------------------------------------------
    # STAGE 5: CI Gate Accept + Live Deploy + Post-Checks + Live Compliance + Syslog
    # -------------------------------------------------------------------------
    CURRENT_STAGE="stage_5_ci_gate_accept_deploy"
    banner "STAGE 5: CI Gate ACCEPT + Live Deploy + Post-Checks + Live Conftest + Syslog"

    BEFORE_ACCEPT_HEAD="$(git --git-dir="${REPO_DIR}" rev-parse refs/heads/main)"
    echo "Bare repo refs/heads/main BEFORE compliant push: ${BEFORE_ACCEPT_HEAD}"

    log_cmd "cp devices/compliant/* -> ${WORK_DIR}/devices/ && git commit && git push origin main"
    cp "${LAB_DIR}/devices/compliant/vyos-r1.set" "${WORK_DIR}/devices/vyos-r1.set"
    cp "${LAB_DIR}/devices/compliant/vyos-r2.set" "${WORK_DIR}/devices/vyos-r2.set"
    cp "${LAB_DIR}/devices/compliant/frr-core/frr.conf" "${WORK_DIR}/devices/frr-core/frr.conf"
    cp "${LAB_DIR}/devices/compliant/frr-core/host.json" "${WORK_DIR}/devices/frr-core/host.json"
    if [[ -f "${LAB_DIR}/devices/compliant/frr-core/daemons" ]]; then
        cp "${LAB_DIR}/devices/compliant/frr-core/daemons" "${WORK_DIR}/devices/frr-core/daemons"
    fi

    (
        cd "${WORK_DIR}"
        git add -A
        git status --short
        git commit -m "Apply compliant security baseline across vyos-r1, frr-core, vyos-r2"
    )

    set +e
    PUSH_ACCEPT_OUT="$(cd "${WORK_DIR}" && git push origin main 2>&1)"
    PUSH_ACCEPT_RC=$?
    set -e
    echo "${PUSH_ACCEPT_OUT}"
    echo "[exit_code=${PUSH_ACCEPT_RC}]"

    if [[ "${PUSH_ACCEPT_RC}" -ne 0 ]]; then
        fail "Expected exit 0 from compliant git push, got ${PUSH_ACCEPT_RC}"
    fi
    if ! grep -q "\[CI GATE PASSED\]" <<< "${PUSH_ACCEPT_OUT}"; then
        fail "Compliant push output missing [CI GATE PASSED]"
    fi
    if ! grep -q "\[CI DEPLOY PASSED\]" <<< "${PUSH_ACCEPT_OUT}"; then
        fail "Compliant push output missing [CI DEPLOY PASSED]"
    fi
    if ! grep -q "\[POST-CHECKS PASSED\] 8/8" <<< "${PUSH_ACCEPT_OUT}"; then
        fail "Compliant push output missing [POST-CHECKS PASSED] 8/8"
    fi

    AFTER_ACCEPT_HEAD="$(git --git-dir="${REPO_DIR}" rev-parse refs/heads/main)"
    echo "Bare repo refs/heads/main AFTER compliant push: ${AFTER_ACCEPT_HEAD}"
    if [[ "${BEFORE_ACCEPT_HEAD}" == "${AFTER_ACCEPT_HEAD}" ]]; then
        fail "Bare repo HEAD did not advance on compliant push!"
    fi
    echo "[OK] Bare repo HEAD advanced (${BEFORE_ACCEPT_HEAD:0:8} -> ${AFTER_ACCEPT_HEAD:0:8})."

    log_cmd "python3 ci/post_checks.py"
    POST_OUT="$(python3 "${LAB_DIR}/ci/post_checks.py" 2>&1)"
    echo "${POST_OUT}"
    echo "[exit_code=0]"
    if ! grep -q "\[POST-CHECKS PASSED\] 8/8" <<< "${POST_OUT}"; then
        fail "Standalone post_checks.py did not report 8/8 PASS"
    fi

    log_cmd "python3 devices/export_configs.py --out-dir ${OUT_DIR}/live_compliant"
    python3 "${LAB_DIR}/devices/export_configs.py" --out-dir "${OUT_DIR}/live_compliant"
    echo "[exit_code=0]"

    log_cmd "conftest test --no-color -p policy/ ${OUT_DIR}/live_compliant/vyos-r1.json ${OUT_DIR}/live_compliant/frr-core.json ${OUT_DIR}/live_compliant/vyos-r2.json"
    CT_COMP_OUT="$(conftest test --no-color -p "${LAB_DIR}/policy/" \
        "${OUT_DIR}/live_compliant/vyos-r1.json" \
        "${OUT_DIR}/live_compliant/frr-core.json" \
        "${OUT_DIR}/live_compliant/vyos-r2.json" 2>&1)"
    echo "${CT_COMP_OUT}"
    echo "[exit_code=0]"
    if ! grep -q "57 tests, 57 passed, 0 warnings, 0 failures" <<< "${CT_COMP_OUT}"; then
        fail "Expected 57/57 passing Conftest checks on compliant live configs"
    fi

    log_cmd "Verify remote syslog entries in /var/log/network-devices.log"
    if [[ ! -s /var/log/network-devices.log ]]; then
        fail "/var/log/network-devices.log is missing or empty"
    fi
    echo "Syslog file size: $(wc -l < /var/log/network-devices.log) lines"
    echo "--- Recent remote syslog entries (vyos-r1 / frr-core / vyos-r2) ---"
    for rhost in vyos-r1 frr-core vyos-r2; do
        MATCHES="$(grep -E "${rhost}" /var/log/network-devices.log | tail -n 3 || true)"
        if [[ -n "${MATCHES}" ]]; then
            echo "[${rhost}]"
            echo "${MATCHES}"
        else
            echo "[${rhost}] (no matching hostname line found yet)"
        fi
    done
    # Assert at least one router log line exists in /var/log/network-devices.log
    if ! grep -qE "vyos-r1|frr-core|vyos-r2" /var/log/network-devices.log; then
        fail "No router syslog lines found in /var/log/network-devices.log"
    fi

    record_stage "${CURRENT_STAGE}" "PASS" "Compliant push accepted & deployed; 8/8 post-checks PASS; 57/57 live Conftest PASS; remote syslog verified"

    # -------------------------------------------------------------------------
    # STAGE 6: Rollback + Post-Rollback Verification + Re-Sync to Baseline
    # -------------------------------------------------------------------------
    CURRENT_STAGE="stage_6_rollback"
    banner "STAGE 6: Rollback to baseline + verify 8/8 routing health + verify 20 violations return + re-sync CI repo"

    log_cmd "python3 devices/rollback.py --target baseline"
    python3 "${LAB_DIR}/devices/rollback.py" --target baseline
    echo "[exit_code=0]"

    log_cmd "python3 ci/post_checks.py"
    POST_RB_OUT="$(python3 "${LAB_DIR}/ci/post_checks.py" 2>&1)"
    echo "${POST_RB_OUT}"
    echo "[exit_code=0]"
    if ! grep -q "\[POST-CHECKS PASSED\] 8/8" <<< "${POST_RB_OUT}"; then
        fail "Post-rollback routing/ping post_checks.py did not pass 8/8"
    fi

    log_cmd "python3 devices/export_configs.py --out-dir ${OUT_DIR}/live_rollback"
    python3 "${LAB_DIR}/devices/export_configs.py" --out-dir "${OUT_DIR}/live_rollback"
    echo "[exit_code=0]"

    log_cmd "conftest test --no-color -p policy/ ${OUT_DIR}/live_rollback/vyos-r1.json ${OUT_DIR}/live_rollback/frr-core.json ${OUT_DIR}/live_rollback/vyos-r2.json"
    set +e
    CT_RB_OUT="$(conftest test --no-color -p "${LAB_DIR}/policy/" \
        "${OUT_DIR}/live_rollback/vyos-r1.json" \
        "${OUT_DIR}/live_rollback/frr-core.json" \
        "${OUT_DIR}/live_rollback/vyos-r2.json" 2>&1)"
    CT_RB_RC=$?
    set -e
    echo "${CT_RB_OUT}"
    echo "[exit_code=${CT_RB_RC}]"
    if [[ "${CT_RB_RC}" -eq 0 ]]; then
        fail "Expected non-zero exit after rollback to baseline, got 0"
    fi
    if ! grep -q "20 failures" <<< "${CT_RB_OUT}"; then
        fail "Expected 20 failures to return after rollback to baseline"
    fi

    # Keep configs/live and CI repo cleanly aligned at baseline for the operator's demo.
    log_cmd "python3 devices/export_configs.py"
    python3 "${LAB_DIR}/devices/export_configs.py"
    echo "[exit_code=0]"

    log_cmd "bash ci/setup_ci_repo.sh --force"
    bash "${LAB_DIR}/ci/setup_ci_repo.sh" --force
    echo "[exit_code=0]"

    record_stage "${CURRENT_STAGE}" "PASS" "Rollback restored 20 baseline violations with 8/8 routing/ping health intact; CI repo re-synced to baseline"

    # -------------------------------------------------------------------------
    # STAGE 7: Python Verification Assertions & Secret Redaction Audit
    # -------------------------------------------------------------------------
    CURRENT_STAGE="stage_7_python_verification"
    banner "STAGE 7: Run tests/test_pipeline.py (schema, parity, outputs, secret redaction)"

    log_cmd "python3 tests/test_pipeline.py --lab-dir ${LAB_DIR} --out-dir ${OUT_DIR} --log-file ${LOG_FILE}"
    python3 "${LAB_DIR}/tests/test_pipeline.py" \
        --lab-dir "${LAB_DIR}" \
        --out-dir "${OUT_DIR}" \
        --log-file "${LOG_FILE}"
    echo "[exit_code=0]"

    record_stage "${CURRENT_STAGE}" "PASS" "All Python verification assertions and zero-secret checks passed"

    banner "E2E TEST SUITE COMPLETE: ALL STAGES PASSED"
    echo "Finished (UTC): $(ts)"
    echo "Final lab state: routers, configs/live, /srv/git/netops.git, and /home/netops/netops-work cleanly aligned at seeded baseline."
}

# Stream live output both to stdout and LOG_FILE
mkdir -p "$(dirname "${LOG_FILE}")"
run_main 2>&1 | tee "${LOG_FILE}"
PIPESTATUS_RC="${PIPESTATUS[0]}"
exit "${PIPESTATUS_RC}"
