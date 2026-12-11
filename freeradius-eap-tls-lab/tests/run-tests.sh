#!/usr/bin/env bash
# =============================================================================
# FreeRADIUS EAP-TLS Lab — Automated 6-Check Verification Suite
# =============================================================================
# Runs hard assertions across all six required checks with clear PASS/FAIL
# reporting and exits nonzero on any failure. Safe to run repeatedly.
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${REPO_ROOT}"

RADIUS_CONTAINER="eap-tls-freeradius"
SUPPLICANT_CONTAINER="eap-tls-supplicant"
RADIUS_IP="172.29.181.10"
RADIUS_SECRET="lab-eap-tls-secret"

PASS_COUNT=0
FAIL_COUNT=0

pass() {
    PASS_COUNT=$((PASS_COUNT + 1))
    echo "[PASS] $1"
}

fail() {
    FAIL_COUNT=$((FAIL_COUNT + 1))
    echo "[FAIL] $1" >&2
}

log_line_count() {
    docker logs "${RADIUS_CONTAINER}" 2>&1 | wc -l | tr -d ' '
}

new_logs_since() {
    local start_line="$1"
    docker logs "${RADIUS_CONTAINER}" 2>&1 | tail -n "+$((start_line + 1))"
}

run_eapol() {
    local conf="$1"
    docker exec "${SUPPLICANT_CONTAINER}" \
        eapol_test -c "/etc/eapol_test/${conf}" \
        -a "${RADIUS_IP}" \
        -s "${RADIUS_SECRET}" \
        -t 10 2>&1
}

echo "========================================================================"
echo " FreeRADIUS EAP-TLS Lab — Verification Suite"
echo "========================================================================"

# -----------------------------------------------------------------------------
# Check 1: Server health & configuration
# -----------------------------------------------------------------------------
echo ""
echo "--- Check 1: Server health & configuration ---"
c1_ok=1

radius_running="$(docker inspect -f '{{.State.Running}}' "${RADIUS_CONTAINER}" 2>/dev/null || echo "false")"
supp_running="$(docker inspect -f '{{.State.Running}}' "${SUPPLICANT_CONTAINER}" 2>/dev/null || echo "false")"
if [ "${radius_running}" != "true" ] || [ "${supp_running}" != "true" ]; then
    echo "  Containers not running (freeradius=${radius_running}, supplicant=${supp_running}). Run 'make up' first." >&2
    c1_ok=0
fi

published_ports="$(docker port "${RADIUS_CONTAINER}" 2>/dev/null; docker port "${SUPPLICANT_CONTAINER}" 2>/dev/null)"
if [ -n "${published_ports}" ]; then
    echo "  Unexpected published host ports detected: ${published_ports}" >&2
    c1_ok=0
else
    echo "  Published host ports: none (access via docker exec only)"
fi

if [ "${c1_ok}" -eq 1 ]; then
    cfg_out="$(docker exec "${RADIUS_CONTAINER}" radiusd -C -X 2>&1 || true)"
    if printf '%s\n' "${cfg_out}" | grep -F "Configuration appears to be OK" >/dev/null; then
        echo "  radiusd -C: Configuration appears to be OK"
    else
        echo "  radiusd -C did not report Configuration appears to be OK" >&2
        echo "${cfg_out}" | tail -n 20 >&2
        c1_ok=0
    fi

    if docker logs "${RADIUS_CONTAINER}" 2>&1 | grep -F "Ready to process requests" >/dev/null; then
        echo "  FreeRADIUS logs: Ready to process requests"
    else
        echo "  FreeRADIUS logs missing 'Ready to process requests'" >&2
        c1_ok=0
    fi
fi

if [ "${c1_ok}" -eq 1 ]; then
    pass "Check 1: FreeRADIUS container healthy, radiusd -C OK, ready to process requests, zero published ports"
else
    fail "Check 1: Server health & configuration failed"
fi

# -----------------------------------------------------------------------------
# Check 2: Valid certificate accepted
# -----------------------------------------------------------------------------
echo ""
echo "--- Check 2: Valid client certificate accepted (client-valid@lab.local) ---"
c2_ok=1
log_start="$(log_line_count)"

set +e
out_valid="$(run_eapol valid.conf)"
rc_valid=$?
set -e

logs_valid="$(new_logs_since "${log_start}")"

if [ "${rc_valid}" -ne 0 ]; then
    echo "  eapol_test exited with ${rc_valid} (expected 0)" >&2
    c2_ok=0
fi
if ! echo "${out_valid}" | grep >/dev/null "^SUCCESS$"; then
    echo "  eapol_test output missing SUCCESS" >&2
    c2_ok=0
fi
if ! echo "${out_valid}" | grep >/dev/null "Access-Accept"; then
    echo "  eapol_test output missing Access-Accept" >&2
    c2_ok=0
fi
if ! echo "${logs_valid}" | grep >/dev/null 'TLS-Client-Cert-Common-Name = "client-valid@lab.local"'; then
    echo "  FreeRADIUS logs missing client-valid@lab.local cert CN" >&2
    c2_ok=0
fi
if ! echo "${logs_valid}" | grep >/dev/null "Sent Access-Accept"; then
    echo "  FreeRADIUS logs missing Sent Access-Accept" >&2
    c2_ok=0
fi

echo "  Supplicant: $(echo "${out_valid}" | grep -E "RADIUS message: code=2|CTRL-EVENT-EAP-SUCCESS|^SUCCESS$" | tr '\n' ' ')"
echo "  FreeRADIUS: $(echo "${logs_valid}" | grep -E "TLS-Client-Cert-Common-Name|Sent Access-Accept" | tail -n 2 | tr '\n' ' ')"

if [ "${c2_ok}" -eq 1 ]; then
    pass "Check 2: Valid client cert (client-valid@lab.local) returned Access-Accept / SUCCESS"
else
    fail "Check 2: Valid client certificate acceptance failed"
fi

# -----------------------------------------------------------------------------
# Check 3: No certificate rejected
# -----------------------------------------------------------------------------
echo ""
echo "--- Check 3: No client certificate rejected (nocert.conf) ---"
c3_ok=1
log_start="$(log_line_count)"

set +e
out_nocert="$(run_eapol nocert.conf)"
rc_nocert=$?
set -e

logs_nocert="$(new_logs_since "${log_start}")"

if [ "${rc_nocert}" -eq 0 ]; then
    echo "  eapol_test unexpectedly succeeded with no client certificate" >&2
    c3_ok=0
fi
if ! echo "${out_nocert}" | grep >/dev/null "^FAILURE$"; then
    echo "  eapol_test output missing FAILURE" >&2
    c3_ok=0
fi
if ! echo "${out_nocert}" | grep >/dev/null "Access-Reject"; then
    echo "  eapol_test output missing Access-Reject" >&2
    c3_ok=0
fi
if ! echo "${logs_nocert}" | grep >/dev/null "Sent Access-Reject"; then
    echo "  FreeRADIUS logs missing Sent Access-Reject" >&2
    c3_ok=0
fi

echo "  Supplicant: $(echo "${out_nocert}" | grep -E "Private key not configured|RADIUS message: code=3|^FAILURE$" | tr '\n' ' ')"
echo "  FreeRADIUS: $(echo "${logs_nocert}" | grep -E "Sent Access-Reject" | tail -n 1)"

if [ "${c3_ok}" -eq 1 ]; then
    pass "Check 3: Supplicant with no client certificate returned Access-Reject / FAILURE"
else
    fail "Check 3: No-certificate rejection failed"
fi

# -----------------------------------------------------------------------------
# Check 4: Untrusted CA certificate rejected
# -----------------------------------------------------------------------------
echo ""
echo "--- Check 4: Untrusted CA client certificate rejected (client-untrusted@untrusted.local) ---"
c4_ok=1
log_start="$(log_line_count)"

set +e
out_untrusted="$(run_eapol untrusted.conf)"
rc_untrusted=$?
set -e

logs_untrusted="$(new_logs_since "${log_start}")"

if [ "${rc_untrusted}" -eq 0 ]; then
    echo "  eapol_test unexpectedly succeeded with untrusted CA certificate" >&2
    c4_ok=0
fi
if ! echo "${out_untrusted}" | grep >/dev/null "^FAILURE$"; then
    echo "  eapol_test output missing FAILURE" >&2
    c4_ok=0
fi
if ! echo "${out_untrusted}" | grep >/dev/null "Access-Reject"; then
    echo "  eapol_test output missing Access-Reject" >&2
    c4_ok=0
fi
if ! echo "${logs_untrusted}" | grep >/dev/null "unable to get local issuer certificate"; then
    echo "  FreeRADIUS logs missing untrusted CA error ('unable to get local issuer certificate')" >&2
    c4_ok=0
fi
if ! echo "${logs_untrusted}" | grep >/dev/null "Sent Access-Reject"; then
    echo "  FreeRADIUS logs missing Sent Access-Reject" >&2
    c4_ok=0
fi

echo "  Supplicant: $(echo "${out_untrusted}" | grep -E "RADIUS message: code=3|^FAILURE$" | tr '\n' ' ')"
echo "  FreeRADIUS: $(echo "${logs_untrusted}" | grep -E "OpenSSL says|Alert write|Sent Access-Reject" | tr '\n' ' ')"

if [ "${c4_ok}" -eq 1 ]; then
    pass "Check 4: Untrusted CA cert (client-untrusted@untrusted.local) rejected with unknown CA / Access-Reject"
else
    fail "Check 4: Untrusted CA rejection failed"
fi

# -----------------------------------------------------------------------------
# Check 5: Revoked certificate rejected via CRL + selective proof (valid still accepted)
# -----------------------------------------------------------------------------
echo ""
echo "--- Check 5: Revoked client certificate rejected via CRL + selective proof ---"
c5_ok=1
log_start="$(log_line_count)"

set +e
out_revoked="$(run_eapol revoked.conf)"
rc_revoked=$?
set -e

logs_revoked="$(new_logs_since "${log_start}")"

if [ "${rc_revoked}" -eq 0 ]; then
    echo "  eapol_test unexpectedly succeeded with revoked certificate" >&2
    c5_ok=0
fi
if ! echo "${out_revoked}" | grep >/dev/null "^FAILURE$"; then
    echo "  eapol_test output missing FAILURE for revoked cert" >&2
    c5_ok=0
fi
if ! echo "${out_revoked}" | grep >/dev/null "Access-Reject"; then
    echo "  eapol_test output missing Access-Reject for revoked cert" >&2
    c5_ok=0
fi
if ! echo "${logs_revoked}" | grep >/dev/null 'TLS-Client-Cert-Common-Name = "client-revoked@lab.local"'; then
    echo "  FreeRADIUS logs missing client-revoked@lab.local cert CN" >&2
    c5_ok=0
fi
if ! echo "${logs_revoked}" | grep >/dev/null "OpenSSL says error 23 : certificate revoked"; then
    echo "  FreeRADIUS logs missing real OpenSSL CRL revocation error ('error 23 : certificate revoked')" >&2
    c5_ok=0
fi
if ! echo "${logs_revoked}" | grep >/dev/null "Sent Access-Reject"; then
    echo "  FreeRADIUS logs missing Sent Access-Reject for revoked cert" >&2
    c5_ok=0
fi

echo "  Revoked supplicant: $(echo "${out_revoked}" | grep -E "RADIUS message: code=3|^FAILURE$" | tr '\n' ' ')"
echo "  Revoked FreeRADIUS: $(echo "${logs_revoked}" | grep -E "OpenSSL says|Alert write|Sent Access-Reject" | tr '\n' ' ')"

# Selective revocation proof: immediately re-test valid client cert in the same run
log_start_sel="$(log_line_count)"
set +e
out_sel_valid="$(run_eapol valid.conf)"
rc_sel_valid=$?
set -e
logs_sel_valid="$(new_logs_since "${log_start_sel}")"

if [ "${rc_sel_valid}" -ne 0 ] || ! echo "${out_sel_valid}" | grep >/dev/null "^SUCCESS$" || ! echo "${out_sel_valid}" | grep >/dev/null "Access-Accept"; then
    echo "  Selective revocation proof failed: valid client cert did not succeed after revoked check" >&2
    c5_ok=0
fi
echo "  Selective re-check (valid cert): $(echo "${out_sel_valid}" | grep -E "RADIUS message: code=2|^SUCCESS$" | tr '\n' ' ')"

if [ "${c5_ok}" -eq 1 ]; then
    pass "Check 5: Revoked cert rejected by real CRL check (error 23: certificate revoked) AND valid cert still accepted"
else
    fail "Check 5: Revoked certificate / selective revocation check failed"
fi

# -----------------------------------------------------------------------------
# Check 6: Clean teardown and reproducibility
# -----------------------------------------------------------------------------
echo ""
echo "--- Check 6: Clean teardown and reproducibility (make clean && make up) ---"
c6_ok=1

serial_before="$(openssl x509 -noout -serial -in certs/server/server.crt | cut -d= -f2)"
echo "  Server cert serial before clean: ${serial_before}"

if ! clean_out="$(make clean 2>&1)"; then
    echo "  make clean failed:" >&2
    echo "${clean_out}" >&2
    c6_ok=0
elif [ -d certs ]; then
    echo "  make clean did not remove certs/ directory" >&2
    c6_ok=0
else
    echo "  make clean: OK (containers, network, and certs/ removed)"
fi

if ! up_out="$(make up 2>&1)"; then
    echo "  make up failed:" >&2
    echo "${up_out}" >&2
    c6_ok=0
else
    echo "  make up: OK (fresh PKI generated and FreeRADIUS ready)"
fi

if [ ! -f certs/server/server.crt ]; then
    echo "  make up did not regenerate certs/server/server.crt" >&2
    c6_ok=0
else
    serial_after="$(openssl x509 -noout -serial -in certs/server/server.crt | cut -d= -f2)"
    echo "  Server cert serial after rebuild: ${serial_after}"
    if [ "${serial_before}" = "${serial_after}" ]; then
        echo "  Server cert serial did not change after clean rebuild" >&2
        c6_ok=0
    fi
fi

# Re-run Check 2 (valid cert) on rebuilt lab
log_start_r2="$(log_line_count)"
set +e
out_r_valid="$(run_eapol valid.conf)"
rc_r_valid=$?
set -e
if [ "${rc_r_valid}" -ne 0 ] || ! echo "${out_r_valid}" | grep >/dev/null "^SUCCESS$" || ! echo "${out_r_valid}" | grep >/dev/null "Access-Accept"; then
    echo "  Reproducibility check failed: valid cert did not return Access-Accept / SUCCESS" >&2
    c6_ok=0
fi
echo "  Rebuilt valid cert: $(echo "${out_r_valid}" | grep -E "RADIUS message: code=2|^SUCCESS$" | tr '\n' ' ')"

# Re-run Check 5 (revoked cert + selective valid cert) on rebuilt lab
log_start_r5="$(log_line_count)"
set +e
out_r_revoked="$(run_eapol revoked.conf)"
rc_r_revoked=$?
set -e
logs_r_revoked="$(new_logs_since "${log_start_r5}")"

if [ "${rc_r_revoked}" -eq 0 ] \
    || ! echo "${out_r_revoked}" | grep >/dev/null "^FAILURE$" \
    || ! echo "${out_r_revoked}" | grep >/dev/null "Access-Reject" \
    || ! echo "${logs_r_revoked}" | grep >/dev/null "OpenSSL says error 23 : certificate revoked"; then
    echo "  Reproducibility check failed: revoked cert did not fail with CRL error 23" >&2
    c6_ok=0
fi
echo "  Rebuilt revoked cert: $(echo "${logs_r_revoked}" | grep -E "OpenSSL says error 23|Sent Access-Reject" | tr '\n' ' ')"

set +e
out_r_sel="$(run_eapol valid.conf)"
rc_r_sel=$?
set -e
if [ "${rc_r_sel}" -ne 0 ] || ! echo "${out_r_sel}" | grep >/dev/null "^SUCCESS$" || ! echo "${out_r_sel}" | grep >/dev/null "Access-Accept"; then
    echo "  Reproducibility check failed: selective valid cert re-check failed" >&2
    c6_ok=0
fi
echo "  Rebuilt selective valid cert: $(echo "${out_r_sel}" | grep -E "RADIUS message: code=2|^SUCCESS$" | tr '\n' ' ')"

if [ "${c6_ok}" -eq 1 ]; then
    pass "Check 6: Clean teardown & rebuild regenerated fresh PKI/CRL and reproduced valid + revoked + selective checks"
else
    fail "Check 6: Clean teardown & reproducibility failed"
fi

# -----------------------------------------------------------------------------
# Final Summary
# -----------------------------------------------------------------------------
echo ""
echo "========================================================================"
echo " Summary: ${PASS_COUNT} passed, ${FAIL_COUNT} failed"
echo "========================================================================"

if [ "${FAIL_COUNT}" -ne 0 ]; then
    exit 1
fi
exit 0
