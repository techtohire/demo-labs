#!/usr/bin/env bash
set -euo pipefail

# Automated DNSSEC verification test suite for bind9-dnssec-lab.
# Executes all DNS queries from inside the `client` container (zero host ports).
#
# Usage:
#   ./tests/run-tests.sh             # Run Checks 1 through 6
#   ./tests/run-tests.sh --no-repro  # Run Checks 1 through 5 (used internally by Check 6)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$ROOT_DIR"

RUN_REPRO=1
while [[ $# -gt 0 ]]; do
    case "$1" in
        --no-repro)
            RUN_REPRO=0
            shift
            ;;
        -h|--help)
            cat <<'EOF'
Usage: ./tests/run-tests.sh [--no-repro]

Runs the 6-check DNSSEC verification suite against the running lab stack.
Pass --no-repro to run Checks 1-5 only (skips Check 6 clean/rebuild recursion).
EOF
            exit 0
            ;;
        *)
            echo "ERROR: Unknown argument: $1" >&2
            exit 2
            ;;
    esac
done

AUTH_IP="10.53.2.53"
RESOLVER_IP="10.53.1.53"
ZONE="lab.example"
TARGET_FQDN="app.lab.example"
GOOD_IP="192.0.2.10"
TAMPERED_IP="192.0.2.99"
TRUST_ANCHORS="/lab/generated/trust-anchors.conf"
DS_FILE="/lab/generated/ds.txt"
KEYS_DIR="/lab/generated/keys"

TAMPERED=0
TOTAL_PASS=0
TOTAL_FAIL=0
CHECK_FAIL=0

cleanup_on_exit() {
    local exit_code=$?
    if [[ "$TAMPERED" -eq 1 ]]; then
        echo ""
        echo "[cleanup] Script exited while zone was tampered; restoring signed zone via ./scripts/restore.sh..." >&2
        if ./scripts/restore.sh >/dev/null 2>&1; then
            TAMPERED=0
            echo "[cleanup] Signed zone restored cleanly." >&2
        else
            echo "[cleanup] WARNING: Failed to auto-restore signed zone; run ./scripts/restore.sh manually." >&2
        fi
    fi
    exit "$exit_code"
}
trap cleanup_on_exit EXIT

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

client_exec() {
    docker compose exec -T client "$@"
}

section() {
    echo ""
    echo "========================================================================"
    echo "$1"
    echo "========================================================================"
}

log_cmd() {
    echo "  $ $*"
}

pass() {
    TOTAL_PASS=$((TOTAL_PASS + 1))
    echo "  [PASS] $1"
}

fail() {
    TOTAL_FAIL=$((TOTAL_FAIL + 1))
    CHECK_FAIL=$((CHECK_FAIL + 1))
    echo "  [FAIL] $1" >&2
}

finish_check() {
    local check_label="$1"
    if [[ "$CHECK_FAIL" -eq 0 ]]; then
        echo "==> ${check_label}: PASS"
    else
        echo "==> ${check_label}: FAIL (${CHECK_FAIL} assertion(s) failed)" >&2
        exit 1
    fi
}

extract_status() {
    printf '%s\n' "$1" | sed -n 's/^;; ->>HEADER<<- .*status: \([A-Z0-9_]*\).*/\1/p' | head -n1
}

extract_flags() {
    printf '%s\n' "$1" | sed -n 's/^;; flags: \([^;]*\);.*/\1/p' | head -n1
}

has_flag() {
    local flags="$1"
    local target="$2"
    printf ' %s ' "$flags" | grep -q " ${target} "
}

extract_answer_section() {
    printf '%s\n' "$1" | awk '
        /^;; ANSWER SECTION:/ { in_ans=1; next }
        in_ans && (/^$/ || /^;;/) { in_ans=0; next }
        in_ans { print }
    '
}

print_dig_snippet() {
    printf '%s\n' "$1" | awk '
        /^;; ->>HEADER<<-/ { print; next }
        /^;; flags:/ { print; next }
        /^;; OPT PSEUDOSECTION:/ { print; next }
        /^; (EDNS:|EDE:)/ { print; next }
        /^;; ANSWER SECTION:/ { in_ans=1; print; next }
        in_ans && (/^$/ || /^;;/) { in_ans=0; next }
        in_ans { print; next }
    ' | sed 's/^/    /'
}

print_indented() {
    printf '%s\n' "$1" | sed 's/^/    /'
}

run_client_capture() {
    local -n _out_ref="$1"
    local -n _rc_ref="$2"
    shift 2
    set +e
    _out_ref="$(client_exec "$@" 2>&1 | tr -d '\r')"
    _rc_ref=${PIPESTATUS[0]}
    set -e
}

assert_lab_running() {
    if ! client_exec true >/dev/null 2>&1; then
        echo "ERROR: 'client' container is not running. Start the lab first with 'make up'." >&2
        exit 1
    fi
}

# ---------------------------------------------------------------------------
# Check 1 — Signed zone live
# ---------------------------------------------------------------------------
run_check_1() {
    local label="${1:-CHECK 1 — Signed zone live}"
    CHECK_FAIL=0
    section "$label"

    local out rc status flags answer

    # 1a. Authoritative A query for app.lab.example
    log_cmd "docker compose exec -T client dig @${AUTH_IP} ${TARGET_FQDN} A +norecurse"
    run_client_capture out rc dig "@${AUTH_IP}" "${TARGET_FQDN}" A +norecurse
    print_dig_snippet "$out"

    if [[ "$rc" -eq 0 ]]; then
        pass "dig @${AUTH_IP} ${TARGET_FQDN} A +norecurse exited 0"
    else
        fail "dig @${AUTH_IP} ${TARGET_FQDN} A +norecurse exited ${rc}"
    fi

    status="$(extract_status "$out")"
    flags="$(extract_flags "$out")"
    answer="$(extract_answer_section "$out")"

    if [[ "$status" == "NOERROR" ]]; then
        pass "Authoritative response status is NOERROR"
    else
        fail "Expected status NOERROR, got '${status}'"
    fi

    if has_flag "$flags" "aa"; then
        pass "Authoritative response carries 'aa' flag (flags: ${flags})"
    else
        fail "Expected 'aa' flag in authoritative response (flags: '${flags}')"
    fi

    if printf '%s\n' "$answer" | grep -Eq "^app\.lab\.example\.[[:space:]]+[0-9]+[[:space:]]+IN[[:space:]]+A[[:space:]]+192\.0\.2\.10[[:space:]]*$"; then
        pass "Authoritative answer contains ${TARGET_FQDN}. IN A ${GOOD_IP}"
    else
        fail "Expected ${TARGET_FQDN}. IN A ${GOOD_IP} in authoritative answer"
    fi

    # 1b. Authoritative A query with +dnssec returns covering RRSIG
    log_cmd "docker compose exec -T client dig @${AUTH_IP} ${TARGET_FQDN} A +dnssec +norecurse"
    run_client_capture out rc dig "@${AUTH_IP}" "${TARGET_FQDN}" A +dnssec +norecurse
    print_dig_snippet "$out"

    status="$(extract_status "$out")"
    answer="$(extract_answer_section "$out")"

    if [[ "$rc" -eq 0 && "$status" == "NOERROR" ]]; then
        pass "Authoritative +dnssec query succeeded with NOERROR"
    else
        fail "Authoritative +dnssec query failed (rc=${rc}, status='${status}')"
    fi

    if printf '%s\n' "$answer" | grep -Eq "^app\.lab\.example\.[[:space:]]+[0-9]+[[:space:]]+IN[[:space:]]+RRSIG[[:space:]]+A[[:space:]]+13[[:space:]]"; then
        pass "Authoritative answer includes ECDSAP256SHA256 (alg 13) RRSIG covering A"
    else
        fail "Expected RRSIG covering A (alg 13) in authoritative +dnssec answer"
    fi

    # 1c. Authoritative DNSKEY query returns KSK (257), ZSK (256), and covering RRSIG
    log_cmd "docker compose exec -T client dig @${AUTH_IP} ${ZONE} DNSKEY +dnssec +norecurse"
    run_client_capture out rc dig "@${AUTH_IP}" "${ZONE}" DNSKEY +dnssec +norecurse
    print_dig_snippet "$out"

    status="$(extract_status "$out")"
    answer="$(extract_answer_section "$out")"

    if [[ "$rc" -eq 0 && "$status" == "NOERROR" ]]; then
        pass "Authoritative DNSKEY +dnssec query succeeded with NOERROR"
    else
        fail "Authoritative DNSKEY +dnssec query failed (rc=${rc}, status='${status}')"
    fi

    if printf '%s\n' "$answer" | grep -Eq "^lab\.example\.[[:space:]]+[0-9]+[[:space:]]+IN[[:space:]]+DNSKEY[[:space:]]+257[[:space:]]+3[[:space:]]+13[[:space:]]"; then
        pass "DNSKEY RRset includes KSK (flags 257, protocol 3, alg 13)"
    else
        fail "Missing KSK (DNSKEY 257 3 13) in authoritative DNSKEY answer"
    fi

    if printf '%s\n' "$answer" | grep -Eq "^lab\.example\.[[:space:]]+[0-9]+[[:space:]]+IN[[:space:]]+DNSKEY[[:space:]]+256[[:space:]]+3[[:space:]]+13[[:space:]]"; then
        pass "DNSKEY RRset includes ZSK (flags 256, protocol 3, alg 13)"
    else
        fail "Missing ZSK (DNSKEY 256 3 13) in authoritative DNSKEY answer"
    fi

    if printf '%s\n' "$answer" | grep -Eq "^lab\.example\.[[:space:]]+[0-9]+[[:space:]]+IN[[:space:]]+RRSIG[[:space:]]+DNSKEY[[:space:]]+13[[:space:]]"; then
        pass "DNSKEY RRset includes covering RRSIG for DNSKEY"
    else
        fail "Missing covering RRSIG for DNSKEY in authoritative answer"
    fi

    finish_check "$label"
}

# ---------------------------------------------------------------------------
# Check 2 — DS linkage
# ---------------------------------------------------------------------------
run_check_2() {
    local label="CHECK 2 — DS linkage"
    CHECK_FAIL=0
    section "$label"

    local ksk_files ksk_count ksk_file
    local ds_out rc ds_line ds_keytag ds_digest
    local ds_file_content file_line file_keytag file_digest
    local ta_content ta_flat ta_keytag ta_digest
    local ds_re='^lab\.example\.[[:space:]]+([0-9]+[[:space:]]+)?IN[[:space:]]+DS[[:space:]]+([0-9]+)[[:space:]]+13[[:space:]]+2[[:space:]]+([0-9A-Fa-f[:space:]]+)$'
    local ta_re='trust-anchors[[:space:]]*\{.*"lab\.example\.?"[[:space:]]+static-ds[[:space:]]+([0-9]+)[[:space:]]+13[[:space:]]+2[[:space:]]+"([0-9A-Fa-f[:space:]]+)"[[:space:]]*;.*\}'

    # 2a. Locate KSK .key file containing 257 3 13
    log_cmd "docker compose exec -T client sh -c 'grep -El \"DNSKEY[[:space:]]+257[[:space:]]+3[[:space:]]+13\" ${KEYS_DIR}/K${ZONE}.+013+*.key'"
    run_client_capture ksk_files rc sh -c "grep -El 'DNSKEY[[:space:]]+257[[:space:]]+3[[:space:]]+13' ${KEYS_DIR}/K${ZONE}.+013+*.key"
    print_indented "$ksk_files"

    ksk_count="$(printf '%s\n' "$ksk_files" | sed '/^$/d' | wc -l | tr -d ' ')"
    if [[ "$rc" -eq 0 && "$ksk_count" -eq 1 ]]; then
        ksk_file="$(printf '%s\n' "$ksk_files" | head -n1)"
        pass "Found exactly one KSK .key file: ${ksk_file}"
    else
        fail "Expected exactly 1 KSK .key file in ${KEYS_DIR}, found ${ksk_count} (rc=${rc})"
        finish_check "$label"
    fi

    # 2b. Compute SHA-256 DS from KSK via dnssec-dsfromkey -2
    log_cmd "docker compose exec -T client dnssec-dsfromkey -2 ${ksk_file}"
    run_client_capture ds_out rc dnssec-dsfromkey -2 "$ksk_file"
    print_indented "$ds_out"

    ds_line="$(printf '%s\n' "$ds_out" | sed '/^[[:space:]]*$/d' | head -n1)"
    if [[ "$rc" -eq 0 ]] && [[ "$ds_line" =~ $ds_re ]]; then
        ds_keytag="${BASH_REMATCH[2]}"
        ds_digest="$(printf '%s' "${BASH_REMATCH[3]}" | tr -d '[:space:]' | tr '[:lower:]' '[:upper:]')"
        if [[ "${#ds_digest}" -eq 64 ]]; then
            pass "dnssec-dsfromkey -2 produced valid SHA-256 DS (keytag=${ds_keytag}, alg=13, digest-type=2)"
        else
            fail "dnssec-dsfromkey -2 digest length was ${#ds_digest}, expected 64 hex chars"
            finish_check "$label"
        fi
    else
        fail "dnssec-dsfromkey -2 output did not match expected SHA-256 DS format: '${ds_line}'"
        finish_check "$label"
    fi

    # 2c. Compare against /lab/generated/ds.txt
    log_cmd "docker compose exec -T client cat ${DS_FILE}"
    run_client_capture ds_file_content rc cat "$DS_FILE"
    print_indented "$ds_file_content"

    file_line="$(printf '%s\n' "$ds_file_content" | grep -Ev '^[[:space:]]*(;|#|$)' | head -n1)"
    if [[ "$rc" -eq 0 ]] && [[ "$file_line" =~ $ds_re ]]; then
        file_keytag="${BASH_REMATCH[2]}"
        file_digest="$(printf '%s' "${BASH_REMATCH[3]}" | tr -d '[:space:]' | tr '[:lower:]' '[:upper:]')"
        if [[ "$file_keytag" == "$ds_keytag" && "$file_digest" == "$ds_digest" ]]; then
            pass "${DS_FILE} matches computed KSK DS (keytag=${ds_keytag})"
        else
            fail "${DS_FILE} mismatch (file keytag=${file_keytag} digest=${file_digest}; computed keytag=${ds_keytag} digest=${ds_digest})"
        fi
    else
        fail "Failed to parse valid SHA-256 DS from ${DS_FILE}: '${file_line}'"
    fi

    # 2d. Compare against /lab/generated/trust-anchors.conf
    log_cmd "docker compose exec -T client cat ${TRUST_ANCHORS}"
    run_client_capture ta_content rc cat "$TRUST_ANCHORS"
    print_indented "$ta_content"

    if [[ "$rc" -ne 0 ]]; then
        fail "Unable to read ${TRUST_ANCHORS}"
        finish_check "$label"
    fi

    ta_flat="$(printf '%s\n' "$ta_content" | sed -e 's|/\*[^*]*\*/||g' -e 's|//.*||' -e 's|#.*||' | tr '\n' ' ' | tr -s '[:space:]' ' ')"
    if [[ "$ta_flat" =~ $ta_re ]]; then
        ta_keytag="${BASH_REMATCH[1]}"
        ta_digest="$(printf '%s' "${BASH_REMATCH[2]}" | tr -d '[:space:]' | tr '[:lower:]' '[:upper:]')"
        if [[ "$ta_keytag" == "$ds_keytag" && "$ta_digest" == "$ds_digest" ]]; then
            pass "${TRUST_ANCHORS} static-ds matches KSK DS (keytag=${ta_keytag}, digest=${ta_digest:0:16}...)"
        else
            fail "${TRUST_ANCHORS} static-ds mismatch (ta keytag=${ta_keytag} digest=${ta_digest}; computed keytag=${ds_keytag} digest=${ds_digest})"
        fi
    else
        fail "${TRUST_ANCHORS} does not contain expected static-ds trust-anchor for ${ZONE}."
    fi

    finish_check "$label"
}

# ---------------------------------------------------------------------------
# Check 3 — Validation passes
# ---------------------------------------------------------------------------
run_check_3() {
    local label="${1:-CHECK 3 — Validation passes}"
    CHECK_FAIL=0
    section "$label"

    local out rc status flags answer

    # 3a. delv independent validation against resolver using generated trust anchor
    log_cmd "docker compose exec -T client delv @${RESOLVER_IP} -a ${TRUST_ANCHORS} +root=${ZONE} ${TARGET_FQDN} A"
    run_client_capture out rc delv "@${RESOLVER_IP}" -a "${TRUST_ANCHORS}" "+root=${ZONE}" "${TARGET_FQDN}" A
    print_indented "$out"

    if [[ "$rc" -eq 0 ]]; then
        pass "delv exited 0"
    else
        fail "Expected delv exit code 0, got ${rc}"
    fi

    if printf '%s\n' "$out" | grep -Fq '; fully validated'; then
        pass "delv output contains '; fully validated'"
    else
        fail "delv output missing '; fully validated'"
    fi

    if printf '%s\n' "$out" | grep -Eq "^app\.lab\.example\.[[:space:]]+[0-9]+[[:space:]]+IN[[:space:]]+A[[:space:]]+192\.0\.2\.10[[:space:]]*$"; then
        pass "delv returned validated ${TARGET_FQDN}. IN A ${GOOD_IP}"
    else
        fail "delv output missing ${TARGET_FQDN}. IN A ${GOOD_IP}"
    fi

    # 3b. Validating dig query with +dnssec +adflag returns AD and RA flags + RRSIG
    log_cmd "docker compose exec -T client dig @${RESOLVER_IP} ${TARGET_FQDN} A +dnssec +adflag"
    run_client_capture out rc dig "@${RESOLVER_IP}" "${TARGET_FQDN}" A +dnssec +adflag
    print_dig_snippet "$out"

    status="$(extract_status "$out")"
    flags="$(extract_flags "$out")"
    answer="$(extract_answer_section "$out")"

    if [[ "$rc" -eq 0 && "$status" == "NOERROR" ]]; then
        pass "Resolver +dnssec +adflag query returned NOERROR"
    else
        fail "Expected NOERROR from resolver +dnssec +adflag query (rc=${rc}, status='${status}')"
    fi

    if has_flag "$flags" "ad" && has_flag "$flags" "ra"; then
        pass "Resolver response sets both 'ad' and 'ra' flags (flags: ${flags})"
    else
        fail "Expected both 'ad' and 'ra' flags in resolver response (flags: '${flags}')"
    fi

    if printf '%s\n' "$answer" | grep -Eq "^app\.lab\.example\.[[:space:]]+[0-9]+[[:space:]]+IN[[:space:]]+A[[:space:]]+192\.0\.2\.10[[:space:]]*$"; then
        pass "Resolver answer contains ${TARGET_FQDN}. IN A ${GOOD_IP}"
    else
        fail "Resolver answer missing ${TARGET_FQDN}. IN A ${GOOD_IP}"
    fi

    if printf '%s\n' "$answer" | grep -Eq "^app\.lab\.example\.[[:space:]]+[0-9]+[[:space:]]+IN[[:space:]]+RRSIG[[:space:]]+A[[:space:]]+13[[:space:]]"; then
        pass "Resolver +dnssec answer includes RRSIG covering A"
    else
        fail "Resolver +dnssec answer missing RRSIG covering A"
    fi

    # 3c. RFC 6840 AD behavior: +noadflag +nodnssec returns NOERROR + IP WITHOUT ad flag
    log_cmd "docker compose exec -T client dig @${RESOLVER_IP} ${TARGET_FQDN} A +noadflag +nodnssec"
    run_client_capture out rc dig "@${RESOLVER_IP}" "${TARGET_FQDN}" A +noadflag +nodnssec
    print_dig_snippet "$out"

    status="$(extract_status "$out")"
    flags="$(extract_flags "$out")"
    answer="$(extract_answer_section "$out")"

    if [[ "$rc" -eq 0 && "$status" == "NOERROR" ]]; then
        pass "RFC 6840 query (+noadflag +nodnssec) returned NOERROR"
    else
        fail "RFC 6840 query (+noadflag +nodnssec) failed (rc=${rc}, status='${status}')"
    fi

    if printf '%s\n' "$answer" | grep -Eq "^app\.lab\.example\.[[:space:]]+[0-9]+[[:space:]]+IN[[:space:]]+A[[:space:]]+192\.0\.2\.10[[:space:]]*$"; then
        pass "RFC 6840 query returned ${TARGET_FQDN}. IN A ${GOOD_IP}"
    else
        fail "RFC 6840 query missing ${TARGET_FQDN}. IN A ${GOOD_IP}"
    fi

    if ! has_flag "$flags" "ad"; then
        pass "RFC 6840 compliance: 'ad' flag omitted when neither AD nor DO requested (flags: ${flags})"
    else
        fail "Expected 'ad' flag to be omitted for +noadflag +nodnssec (flags: '${flags}')"
    fi

    finish_check "$label"
}

# ---------------------------------------------------------------------------
# Check 4 — Negative test (tamper without re-signing)
# ---------------------------------------------------------------------------
run_check_4() {
    local label="CHECK 4 — Negative test (tamper without re-signing)"
    CHECK_FAIL=0
    section "$label"

    local out rc status flags answer

    # Tamper app.lab.example without re-signing; mark TAMPERED=1 for EXIT trap safety
    TAMPERED=1
    log_cmd "./scripts/tamper.sh"
    ./scripts/tamper.sh 2>&1 | sed 's/^/    /'
    pass "./scripts/tamper.sh completed"

    # 4a. Validating query via resolver must return SERVFAIL and NO A answer record
    log_cmd "docker compose exec -T client dig @${RESOLVER_IP} ${TARGET_FQDN} A +dnssec +adflag"
    run_client_capture out rc dig "@${RESOLVER_IP}" "${TARGET_FQDN}" A +dnssec +adflag
    print_dig_snippet "$out"

    status="$(extract_status "$out")"
    answer="$(extract_answer_section "$out")"

    if [[ "$rc" -eq 0 && "$status" == "SERVFAIL" ]]; then
        pass "Validating resolver rejected tampered record with status: SERVFAIL"
    else
        fail "Expected status SERVFAIL from validating resolver after tamper (rc=${rc}, status='${status}')"
    fi

    if ! printf '%s\n' "$answer" | grep -Eq "[[:space:]]IN[[:space:]]+A[[:space:]]"; then
        pass "Validating resolver returned NO answer A record on SERVFAIL"
    else
        fail "Validating resolver unexpectedly returned an A record on tampered zone: ${answer}"
    fi

    # 4b. delv against validating resolver reports resolution failure (BIND 9.20 delv exits 0 on validation failure)
    log_cmd "docker compose exec -T client delv @${RESOLVER_IP} -a ${TRUST_ANCHORS} +root=${ZONE} ${TARGET_FQDN} A"
    run_client_capture out rc delv "@${RESOLVER_IP}" -a "${TRUST_ANCHORS}" "+root=${ZONE}" "${TARGET_FQDN}" A
    print_indented "$out"

    if printf '%s\n' "$out" | grep -Fq 'resolution failed:'; then
        pass "delv @${RESOLVER_IP} reported resolution failure on tampered record (rc=${rc})"
    else
        fail "delv @${RESOLVER_IP} output missing 'resolution failed:' (rc=${rc})"
    fi

    if ! printf '%s\n' "$out" | grep -Fq '; fully validated'; then
        pass "delv @${RESOLVER_IP} did NOT mark tampered answer as fully validated"
    else
        fail "delv @${RESOLVER_IP} unexpectedly reported '; fully validated' on tampered zone"
    fi

    if ! printf '%s\n' "$out" | grep -Fq "${TAMPERED_IP}"; then
        pass "delv @${RESOLVER_IP} did NOT return tampered IP ${TAMPERED_IP}"
    else
        fail "delv @${RESOLVER_IP} unexpectedly returned tampered IP ${TAMPERED_IP}"
    fi

    # 4c. delv directly against auth validates locally and pinpoints the bogus RRSIG
    log_cmd "docker compose exec -T client delv @${AUTH_IP} -a ${TRUST_ANCHORS} +root=${ZONE} ${TARGET_FQDN} A"
    run_client_capture out rc delv "@${AUTH_IP}" -a "${TRUST_ANCHORS}" "+root=${ZONE}" "${TARGET_FQDN}" A
    print_indented "$out"

    if printf '%s\n' "$out" | grep -Fq 'RRSIG failed to verify'; then
        pass "delv @${AUTH_IP} reported 'RRSIG failed to verify'"
    else
        fail "delv @${AUTH_IP} output missing 'RRSIG failed to verify'"
    fi

    if printf '%s\n' "$out" | grep -Fq 'no valid signature found'; then
        pass "delv @${AUTH_IP} reported 'no valid signature found'"
    else
        fail "delv @${AUTH_IP} output missing 'no valid signature found'"
    fi

    if ! printf '%s\n' "$out" | grep -Fq '; fully validated' && ! printf '%s\n' "$out" | grep -Fq "${TAMPERED_IP}"; then
        pass "delv @${AUTH_IP} did NOT validate or return tampered IP ${TAMPERED_IP}"
    else
        fail "delv @${AUTH_IP} unexpectedly validated or returned tampered IP ${TAMPERED_IP}"
    fi

    # 4d. Resolver logs confirm bogus signature rejection
    local resolver_logs
    log_cmd "docker compose logs --tail=20 resolver"
    resolver_logs="$(docker compose logs --tail=20 resolver 2>&1 | tr -d '\r')"
    printf '%s\n' "$resolver_logs" | grep -Ei 'RRSIG failed to verify|no valid signature found|bogus' | tail -n 6 | sed 's/^/    /' || true

    if printf '%s\n' "$resolver_logs" | grep -Fq 'RRSIG failed to verify'; then
        pass "Resolver logs recorded 'RRSIG failed to verify' for tampered RRset"
    else
        fail "Resolver logs (--tail=20) missing 'RRSIG failed to verify'"
    fi

    # 4e. Contrast: resolver query with +cd bypasses validation and returns tampered IP without ad
    log_cmd "docker compose exec -T client dig @${RESOLVER_IP} ${TARGET_FQDN} A +cd"
    run_client_capture out rc dig "@${RESOLVER_IP}" "${TARGET_FQDN}" A +cd
    print_dig_snippet "$out"

    status="$(extract_status "$out")"
    flags="$(extract_flags "$out")"
    answer="$(extract_answer_section "$out")"

    if [[ "$rc" -eq 0 && "$status" == "NOERROR" ]]; then
        pass "Checking-disabled (+cd) query returned NOERROR"
    else
        fail "Expected NOERROR for +cd contrast query (rc=${rc}, status='${status}')"
    fi

    if printf '%s\n' "$answer" | grep -Eq "^app\.lab\.example\.[[:space:]]+[0-9]+[[:space:]]+IN[[:space:]]+A[[:space:]]+192\.0\.2\.99[[:space:]]*$"; then
        pass "Checking-disabled (+cd) query returned tampered IP ${TAMPERED_IP}"
    else
        fail "Expected tampered IP ${TAMPERED_IP} in +cd contrast answer"
    fi

    if ! has_flag "$flags" "ad"; then
        pass "Checking-disabled (+cd) response does NOT set 'ad' flag (flags: ${flags})"
    else
        fail "Unexpected 'ad' flag in +cd response on tampered zone (flags: '${flags}')"
    fi

    # 4f. Contrast: direct non-validating query to auth returns tampered IP
    log_cmd "docker compose exec -T client dig @${AUTH_IP} ${TARGET_FQDN} A +norecurse"
    run_client_capture out rc dig "@${AUTH_IP}" "${TARGET_FQDN}" A +norecurse
    print_dig_snippet "$out"

    status="$(extract_status "$out")"
    answer="$(extract_answer_section "$out")"

    if [[ "$rc" -eq 0 && "$status" == "NOERROR" ]]; then
        pass "Direct non-validating query to auth returned NOERROR"
    else
        fail "Expected NOERROR from direct auth query (rc=${rc}, status='${status}')"
    fi

    if printf '%s\n' "$answer" | grep -Eq "^app\.lab\.example\.[[:space:]]+[0-9]+[[:space:]]+IN[[:space:]]+A[[:space:]]+192\.0\.2\.99[[:space:]]*$"; then
        pass "Direct auth query returned tampered IP ${TAMPERED_IP}"
    else
        fail "Expected tampered IP ${TAMPERED_IP} from direct auth query"
    fi

    finish_check "$label"
}

# ---------------------------------------------------------------------------
# Check 5 — Restore
# ---------------------------------------------------------------------------
run_check_5() {
    local label="CHECK 5 — Restore"
    CHECK_FAIL=0
    section "$label"

    log_cmd "./scripts/restore.sh"
    ./scripts/restore.sh 2>&1 | sed 's/^/    /'
    TAMPERED=0
    pass "./scripts/restore.sh completed"

    # Re-run Checks 1 and 3 to verify good IP, delv validation, and AD flag return
    run_check_1 "CHECK 5a — Re-verify signed zone live after restore"
    run_check_3 "CHECK 5b — Re-verify validation passes after restore"

    CHECK_FAIL=0
    finish_check "$label"
}

# ---------------------------------------------------------------------------
# Check 6 — Clean teardown and reproducibility
# ---------------------------------------------------------------------------
run_lab_clean() {
    if command -v make >/dev/null 2>&1; then
        echo "  [info] GNU make found; running 'make clean'"
        log_cmd "make clean"
        make clean 2>&1 | sed 's/^/    /'
    else
        echo "  [info] GNU make not installed on host; running exact Makefile 'clean' recipe directly"
        log_cmd "docker compose down -v --remove-orphans && rm -rf generated"
        docker compose down -v --remove-orphans 2>&1 | sed 's/^/    /'
        rm -rf "${ROOT_DIR}/generated"
    fi
}

run_lab_up() {
    if command -v make >/dev/null 2>&1; then
        echo "  [info] GNU make found; running 'make up'"
        log_cmd "make up"
        make up 2>&1 | sed 's/^/    /'
    else
        echo "  [info] GNU make not installed on host; running exact Makefile 'up' recipe directly"
        if [[ ! -f "${ROOT_DIR}/generated/zones/db.lab.example.signed" ]]; then
            log_cmd "./scripts/setup.sh"
            ./scripts/setup.sh 2>&1 | sed 's/^/    /'
        fi
        log_cmd "docker compose up -d"
        docker compose up -d 2>&1 | sed 's/^/    /'
        echo "    ==> Waiting for auth and resolver to answer DNS queries..."
        local ready=0
        for _ in $(seq 1 30); do
            if docker compose exec -T auth dig @127.0.0.1 +time=1 +tries=1 +short "${ZONE}" SOA 2>/dev/null | grep -q "ns1.${ZONE}." && \
               docker compose exec -T resolver dig @127.0.0.1 +time=1 +tries=1 +short "${ZONE}" SOA 2>/dev/null | grep -q "ns1.${ZONE}."; then
                echo "    ==> Lab is up and answering queries."
                ready=1
                break
            fi
            sleep 0.5
        done
        if [[ "$ready" -ne 1 ]]; then
            echo "ERROR: Timed out waiting for auth and resolver to answer queries." >&2
            docker compose logs --tail=50 >&2
            return 1
        fi
    fi
}

run_check_6() {
    local label="CHECK 6 — Clean teardown and reproducibility"
    CHECK_FAIL=0
    section "$label"

    local compose_cfg before_ds before_keys before_hashes
    local after_ds after_keys after_hashes rc overlap_count

    # 6a. Assert zero published host ports in docker compose config
    log_cmd "docker compose config"
    compose_cfg="$(docker compose config)"
    if ! printf '%s\n' "$compose_cfg" | grep -Eq '^[[:space:]]+(published|ports):'; then
        pass "Zero published host ports in docker compose config"
    else
        fail "Found published host port mapping(s) in docker compose config"
        printf '%s\n' "$compose_cfg" | grep -En '^[[:space:]]+(published|ports):' | sed 's/^/    /' >&2
    fi

    # 6b. Record KSK DS digest and key material before clean
    run_client_capture before_ds rc cat "$DS_FILE"
    before_ds="$(printf '%s\n' "$before_ds" | grep -Ev '^[[:space:]]*(;|#|$)' | head -n1)"
    run_client_capture before_keys rc sh -c "ls -1 ${KEYS_DIR}/K${ZONE}.+013+*.key | LC_ALL=C sort"
    run_client_capture before_hashes rc sh -c "sha256sum ${KEYS_DIR}/K${ZONE}.+013+*.key | awk '{print \$1}' | LC_ALL=C sort"

    echo "  Pre-clean DS: ${before_ds}"
    echo "  Pre-clean key files:"
    print_indented "$before_keys"

    if [[ -n "$before_ds" && -n "$before_keys" ]]; then
        pass "Recorded pre-clean DS and key filenames"
    else
        fail "Could not record pre-clean DS or key filenames"
        finish_check "$label"
    fi

    # 6c. Clean stack and assert generated/ does not exist
    run_lab_clean

    if [[ ! -e "${ROOT_DIR}/generated" ]]; then
        pass "Clean teardown removed generated/ directory completely"
    else
        fail "generated/ still exists after clean teardown"
        finish_check "$label"
    fi

    # 6d. Rebuild stack from scratch and assert fresh keys generated and lab healthy
    run_lab_up

    if [[ -d "${ROOT_DIR}/generated/keys" && -f "${ROOT_DIR}/generated/ds.txt" && -f "${ROOT_DIR}/generated/trust-anchors.conf" ]]; then
        pass "Fresh startup recreated generated/ artifacts (keys, ds.txt, trust-anchors.conf)"
    else
        fail "Fresh startup did not recreate expected generated/ artifacts"
        finish_check "$label"
    fi

    assert_lab_running
    pass "Lab containers are up and responsive after fresh rebuild"

    # 6e. Assert new KSK/ZSK key material differs from before clean
    run_client_capture after_ds rc cat "$DS_FILE"
    after_ds="$(printf '%s\n' "$after_ds" | grep -Ev '^[[:space:]]*(;|#|$)' | head -n1)"
    run_client_capture after_keys rc sh -c "ls -1 ${KEYS_DIR}/K${ZONE}.+013+*.key | LC_ALL=C sort"
    run_client_capture after_hashes rc sh -c "sha256sum ${KEYS_DIR}/K${ZONE}.+013+*.key | awk '{print \$1}' | LC_ALL=C sort"

    echo "  Post-rebuild DS: ${after_ds}"
    echo "  Post-rebuild key files:"
    print_indented "$after_keys"

    if [[ -n "$after_ds" && "$after_ds" != "$before_ds" ]]; then
        pass "Fresh KSK DS digest differs from pre-clean DS"
    else
        fail "Post-rebuild DS matches pre-clean DS (keys were not freshly regenerated)"
    fi

    overlap_count="$(comm -12 <(printf '%s\n' "$before_hashes") <(printf '%s\n' "$after_hashes") | sed '/^$/d' | wc -l | tr -d ' ')"
    if [[ "$overlap_count" -eq 0 && -n "$after_hashes" ]]; then
        pass "All KSK/ZSK key files contain fresh cryptographic material (0 reused keys)"
    else
        fail "Detected ${overlap_count} reused key file hash(es) after make clean && make up"
    fi

    # 6f. Re-invoke Checks 1-5 on the freshly rebuilt stack (--no-repro prevents recursion)
    log_cmd "./tests/run-tests.sh --no-repro"
    if ./tests/run-tests.sh --no-repro; then
        pass "Freshly rebuilt stack passed Checks 1-5 (--no-repro)"
    else
        fail "Freshly rebuilt stack failed Checks 1-5 (--no-repro)"
    fi

    finish_check "$label"
}

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
echo "bind9-dnssec-lab verification suite (mode: $( [[ "$RUN_REPRO" -eq 1 ]] && echo "full: Checks 1-6" || echo "no-repro: Checks 1-5" ))"
assert_lab_running

run_check_1
run_check_2
run_check_3
run_check_4
run_check_5

if [[ "$RUN_REPRO" -eq 1 ]]; then
    run_check_6
fi

echo ""
echo "========================================================================"
if [[ "$RUN_REPRO" -eq 1 ]]; then
    echo "ALL CHECKS PASSED (Checks 1-6, ${TOTAL_PASS} assertions in outer run + full fresh repro)"
else
    echo "ALL CHECKS PASSED (Checks 1-5, ${TOTAL_PASS} assertions)"
fi
echo "========================================================================"
