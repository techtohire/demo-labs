#!/usr/bin/env bash
set -uo pipefail

# ==============================================================================
# TACACS+ Device Administration Lab - End-to-End Verification Suite
# Runs real container health checks, TACACS+ protocol probes, real SSH sessions,
# TACACS+ command authorization checks, and server-side AAA log inspections.
# ==============================================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
FIXTURES_FILE="${REPO_ROOT}/fixtures/lab-fixtures.env"

if [[ ! -f "${FIXTURES_FILE}" ]]; then
    echo "FAIL: Fixtures file not found at ${FIXTURES_FILE}" >&2
    exit 1
fi

# shellcheck source=/dev/null
source "${FIXTURES_FILE}"

REQUIRED_VARS=(
    TACACS_SERVER_IP
    TACACS_PORT
    DEVICE_IP
    DEVICE_HOSTNAME
    TACACS_SHARED_SECRET
    ADMIN_USER
    ADMIN_PASS
    RO_USER
    RO_PASS
    WRONG_PASS
)

for var in "${REQUIRED_VARS[@]}"; do
    if [[ -z "${!var:-}" ]]; then
        echo "FAIL: Required fixture variable '${var}' is unset in ${FIXTURES_FILE}" >&2
        exit 1
    fi
done

PASS_COUNT=0
FAIL_COUNT=0
TOTAL_COUNT=0

pass() {
    local test_name="$1"
    local detail="${2:-}"
    PASS_COUNT=$((PASS_COUNT + 1))
    TOTAL_COUNT=$((TOTAL_COUNT + 1))
    if [[ -n "${detail}" ]]; then
        echo "[PASS] ${test_name} -- ${detail}"
    else
        echo "[PASS] ${test_name}"
    fi
}

fail() {
    local test_name="$1"
    local detail="${2:-}"
    FAIL_COUNT=$((FAIL_COUNT + 1))
    TOTAL_COUNT=$((TOTAL_COUNT + 1))
    if [[ -n "${detail}" ]]; then
        echo "[FAIL] ${test_name} -- ${detail}" >&2
    else
        echo "[FAIL] ${test_name}" >&2
    fi
}

run_ssh() {
    local user="$1"
    local password="$2"
    local remote_cmd="$3"

    docker exec -e SSHPASS="${password}" device \
        sshpass -e ssh \
        -o StrictHostKeyChecking=no \
        -o UserKnownHostsFile=/dev/null \
        -o PubkeyAuthentication=no \
        -o PreferredAuthentications=password,keyboard-interactive \
        -o ConnectTimeout=10 \
        "${user}@${DEVICE_IP}" "${remote_cmd}" 2>&1
}

echo "======================================================================"
echo "Running TACACS+ Device Administration Lab Verification Suite"
echo "TACACS+ Server: ${TACACS_SERVER_IP}:${TACACS_PORT} (${TACACS_HOSTNAME:-tacacs-server})"
echo "Network Device: ${DEVICE_IP} (${DEVICE_HOSTNAME})"
echo "======================================================================"

# ------------------------------------------------------------------------------
# Test 1: Stack health & direct TACACS+ authentication probe
# ------------------------------------------------------------------------------
TEST1_NAME="Test 1: Stack health & TACACS+ authentication probe"
test1_ok=true
test1_notes=""

for container in tacacs-server device; do
    running="$(docker inspect -f '{{.State.Running}}' "${container}" 2>/dev/null || echo "missing")"
    health="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "${container}" 2>/dev/null || echo "missing")"
    if [[ "${running}" != "true" ]]; then
        test1_ok=false
        test1_notes+="container '${container}' is not running (state=${running}); "
    elif [[ "${health}" != "healthy" ]]; then
        test1_ok=false
        test1_notes+="container '${container}' health is '${health}' (expected healthy); "
    fi
done

if [[ "${test1_ok}" == true ]]; then
    probe_out="$(
        docker exec \
            -e TACACS_HOST="${TACACS_SERVER_IP}" \
            -e TACACS_PORT="${TACACS_PORT}" \
            -e TACACS_SECRET="${TACACS_SHARED_SECRET}" \
            -e VALID_USER="${ADMIN_USER}" \
            -e VALID_PASS="${ADMIN_PASS}" \
            -e INVALID_PASS="${WRONG_PASS}" \
            device python3 -c '
import os, sys
from tacacs_plus.client import TACACSClient

host = os.environ["TACACS_HOST"]
port = int(os.environ["TACACS_PORT"])
secret = os.environ["TACACS_SECRET"]
user = os.environ["VALID_USER"]
valid_pass = os.environ["VALID_PASS"]
invalid_pass = os.environ["INVALID_PASS"]

client = TACACSClient(host, port, secret, timeout=10)
ok = client.authenticate(user, valid_pass)
bad = client.authenticate(user, invalid_pass)
print(f"valid_auth={ok.valid} invalid_auth={bad.valid}")
if not ok.valid or bad.valid:
    sys.exit(1)
' 2>&1
    )"
    probe_rc=$?
    if [[ ${probe_rc} -ne 0 ]]; then
        test1_ok=false
        test1_notes+="TACACS+ auth probe failed (rc=${probe_rc}): ${probe_out}"
    else
        test1_notes="containers healthy; ${probe_out}"
    fi
fi

if [[ "${test1_ok}" == true ]]; then
    pass "${TEST1_NAME}" "${test1_notes}"
else
    fail "${TEST1_NAME}" "${test1_notes}"
fi

# ------------------------------------------------------------------------------
# Test 2: Admin SSH login + privileged configuration command
# ------------------------------------------------------------------------------
TEST2_NAME="Test 2: Admin SSH login + privileged configuration command"
test2_ok=true
test2_notes=""
EXPECTED_DESC="Lab-Core-Uplink-Verified"

admin_cfg_out="$(run_ssh "${ADMIN_USER}" "${ADMIN_PASS}" "configure description ${EXPECTED_DESC}")"
admin_cfg_rc=$?

if [[ ${admin_cfg_rc} -ne 0 ]]; then
    test2_ok=false
    test2_notes+="admin configure failed (rc=${admin_cfg_rc}): ${admin_cfg_out}; "
fi

admin_show_out="$(run_ssh "${ADMIN_USER}" "${ADMIN_PASS}" "show running-config")"
admin_show_rc=$?

if [[ ${admin_show_rc} -ne 0 ]]; then
    test2_ok=false
    test2_notes+="admin show running-config failed (rc=${admin_show_rc}): ${admin_show_out}; "
elif ! grep -Fq "${EXPECTED_DESC}" <<< "${admin_show_out}"; then
    test2_ok=false
    test2_notes+="show running-config did not contain '${EXPECTED_DESC}'; "
fi

cfg_owner="$(docker exec device stat -c '%U:%a' /etc/device-lab/running-config.conf 2>/dev/null || echo "missing")"
cfg_disk="$(docker exec device cat /etc/device-lab/running-config.conf 2>/dev/null || true)"
if [[ "${cfg_owner}" != root:* ]]; then
    test2_ok=false
    test2_notes+="/etc/device-lab/running-config.conf not root-owned (${cfg_owner}); "
fi
if ! grep -Fq "${EXPECTED_DESC}" <<< "${cfg_disk}"; then
    test2_ok=false
    test2_notes+="/etc/device-lab/running-config.conf on disk missing '${EXPECTED_DESC}'; "
fi

if [[ "${test2_ok}" == true ]]; then
    pass "${TEST2_NAME}" "SSH configure succeeded; running-config updated (${cfg_owner}) with '${EXPECTED_DESC}'"
else
    fail "${TEST2_NAME}" "${test2_notes}"
fi

# ------------------------------------------------------------------------------
# Test 3: Read-only SSH login + harmless show commands permitted
# ------------------------------------------------------------------------------
TEST3_NAME="Test 3: Read-only SSH login + harmless show commands permitted"
test3_ok=true
test3_notes=""

ro_ver_out="$(run_ssh "${RO_USER}" "${RO_PASS}" "show version")"
ro_ver_rc=$?
if [[ ${ro_ver_rc} -ne 0 ]]; then
    test3_ok=false
    test3_notes+="show version failed (rc=${ro_ver_rc}): ${ro_ver_out}; "
elif ! grep -Fq "${TACACS_SERVER_IP}" <<< "${ro_ver_out}" && ! grep -Fq "${DEVICE_HOSTNAME}" <<< "${ro_ver_out}"; then
    test3_ok=false
    test3_notes+="show version output unexpected: ${ro_ver_out}; "
fi

ro_cfg_out="$(run_ssh "${RO_USER}" "${RO_PASS}" "show running-config")"
ro_cfg_rc=$?
if [[ ${ro_cfg_rc} -ne 0 ]]; then
    test3_ok=false
    test3_notes+="show running-config failed (rc=${ro_cfg_rc}): ${ro_cfg_out}; "
elif ! grep -Fq "${EXPECTED_DESC}" <<< "${ro_cfg_out}"; then
    test3_ok=false
    test3_notes+="show running-config missing '${EXPECTED_DESC}'; "
fi

if [[ "${test3_ok}" == true ]]; then
    pass "${TEST3_NAME}" "'show version' and 'show running-config' succeeded for '${RO_USER}'"
else
    fail "${TEST3_NAME}" "${test3_notes}"
fi

# ------------------------------------------------------------------------------
# Test 4: Read-only SSH login + privileged command DENIED by TACACS+ authz
# ------------------------------------------------------------------------------
TEST4_NAME="Test 4: Read-only SSH login + privileged command DENIED by TACACS+"
test4_ok=true
test4_notes=""
UNAUTH_DESC="Unauthorized-Change"

cfg_before="$(docker exec device cat /etc/device-lab/running-config.conf 2>/dev/null || true)"
ro_deny_out="$(run_ssh "${RO_USER}" "${RO_PASS}" "configure description ${UNAUTH_DESC}")"
ro_deny_rc=$?
cfg_after="$(docker exec device cat /etc/device-lab/running-config.conf 2>/dev/null || true)"

if [[ ${ro_deny_rc} -eq 0 ]]; then
    test4_ok=false
    test4_notes+="expected non-zero exit code for '${RO_USER}' running configure, got 0; "
fi

if ! grep -Eiq "(denied|authorization failed|not authorized)" <<< "${ro_deny_out}"; then
    test4_ok=false
    test4_notes+="expected visible denial message in output, got: ${ro_deny_out}; "
fi

if [[ "${cfg_before}" != "${cfg_after}" ]] || grep -Fq "${UNAUTH_DESC}" <<< "${cfg_after}"; then
    test4_ok=false
    test4_notes+="/etc/device-lab/running-config.conf was modified by unauthorized command; "
fi

authz_log="$(docker exec tacacs-server cat /var/log/tac_plus-ng/authorization.log 2>/dev/null || true)"
if [[ -z "${authz_log}" ]]; then
    test4_ok=false
    test4_notes+="/var/log/tac_plus-ng/authorization.log is empty or missing; "
elif ! grep -Ei "deny" <<< "${authz_log}" | grep -F "${RO_USER}" | grep -Fq "configure"; then
    test4_ok=false
    test4_notes+="authorization.log missing server-side deny entry for '${RO_USER}' and 'configure'; "
fi

if [[ "${test4_ok}" == true ]]; then
    pass "${TEST4_NAME}" "rc=${ro_deny_rc}, config unchanged, server authorization.log recorded deny for '${RO_USER}'/'configure'"
else
    fail "${TEST4_NAME}" "${test4_notes}"
fi

# ------------------------------------------------------------------------------
# Test 5: TACACS+ accounting log records commands from BOTH users
# ------------------------------------------------------------------------------
TEST5_NAME="Test 5: TACACS+ accounting log records commands from BOTH users"
test5_ok=true
test5_notes=""

acct_log="$(docker exec tacacs-server cat /var/log/tac_plus-ng/accounting.log 2>/dev/null || true)"
if [[ -z "${acct_log}" ]]; then
    test5_ok=false
    test5_notes+="/var/log/tac_plus-ng/accounting.log is empty or missing; "
else
    if ! grep -F "${ADMIN_USER}" <<< "${acct_log}" | grep -Fq "configure"; then
        test5_ok=false
        test5_notes+="accounting.log missing '${ADMIN_USER}' + 'configure' entry; "
    fi
    if ! grep -F "${RO_USER}" <<< "${acct_log}" | grep -Fq "show"; then
        test5_ok=false
        test5_notes+="accounting.log missing '${RO_USER}' + 'show' entry; "
    fi
fi

if [[ "${test5_ok}" == true ]]; then
    pass "${TEST5_NAME}" "accounting.log recorded '${ADMIN_USER}' (configure) and '${RO_USER}' (show)"
else
    fail "${TEST5_NAME}" "${test5_notes}"
fi

# ------------------------------------------------------------------------------
# Test 6: Wrong password rejected at SSH login + logged by TACACS+ server
# ------------------------------------------------------------------------------
TEST6_NAME="Test 6: Wrong password rejected at SSH login"
test6_ok=true
test6_notes=""

auth_lines_before="$(docker exec tacacs-server sh -c 'wc -l < /var/log/tac_plus-ng/authentication.log 2>/dev/null || echo 0' | tr -d '[:space:]')"

bad_admin_out="$(run_ssh "${ADMIN_USER}" "${WRONG_PASS}" "show version")"
bad_admin_rc=$?
if [[ ${bad_admin_rc} -eq 0 ]]; then
    test6_ok=false
    test6_notes+="expected non-zero exit code for '${ADMIN_USER}' with wrong password, got 0; "
elif ! grep -Eiq "(permission denied|authentication failed)" <<< "${bad_admin_out}"; then
    test6_ok=false
    test6_notes+="expected 'Permission denied' for '${ADMIN_USER}' bad password, got: ${bad_admin_out}; "
fi

bad_ro_out="$(run_ssh "${RO_USER}" "${WRONG_PASS}" "show version")"
bad_ro_rc=$?
if [[ ${bad_ro_rc} -eq 0 ]]; then
    test6_ok=false
    test6_notes+="expected non-zero exit code for '${RO_USER}' with wrong password, got 0; "
elif ! grep -Eiq "(permission denied|authentication failed)" <<< "${bad_ro_out}"; then
    test6_ok=false
    test6_notes+="expected 'Permission denied' for '${RO_USER}' bad password, got: ${bad_ro_out}; "
fi

auth_log_delta="$(docker exec tacacs-server tail -n +"$((auth_lines_before + 1))" /var/log/tac_plus-ng/authentication.log 2>/dev/null || true)"
if [[ -z "${auth_log_delta}" ]]; then
    test6_ok=false
    test6_notes+="no new entries written to /var/log/tac_plus-ng/authentication.log; "
else
    if ! grep -F "${ADMIN_USER}" <<< "${auth_log_delta}" | grep -Eiq "(fail|deny|reject)"; then
        test6_ok=false
        test6_notes+="authentication.log delta missing failed auth entry for '${ADMIN_USER}'; "
    fi
    if ! grep -F "${RO_USER}" <<< "${auth_log_delta}" | grep -Eiq "(fail|deny|reject)"; then
        test6_ok=false
        test6_notes+="authentication.log delta missing failed auth entry for '${RO_USER}'; "
    fi
fi

if [[ "${test6_ok}" == true ]]; then
    pass "${TEST6_NAME}" "SSH rejected wrong passwords (rc=${bad_admin_rc}/${bad_ro_rc}) and server authentication.log recorded failures"
else
    fail "${TEST6_NAME}" "${test6_notes}"
fi

# ------------------------------------------------------------------------------
# Summary
# ------------------------------------------------------------------------------
echo "======================================================================"
echo "Summary: ${PASS_COUNT}/${TOTAL_COUNT} passed, ${FAIL_COUNT} failed"
echo "======================================================================"

if [[ ${FAIL_COUNT} -ne 0 ]]; then
    exit 1
fi

exit 0
