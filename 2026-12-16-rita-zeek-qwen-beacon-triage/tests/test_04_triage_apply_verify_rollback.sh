#!/usr/bin/env bash
# test_04_triage_apply_verify_rollback.sh
# End-to-end live AI triage + VyOS 1.5 containment + verification + rollback test:
#   1. Runs triage/triage.py live against qwen4-35b-a3b (NEVER prints .env URL/key)
#   2. Captures and validates exact LLM JSON verdicts & proposed VyOS 1.5 rules
#   3. Applies approved containment rule on vyos-r1 (rule blocking 10.20.0.10 -> 198.51.100.10)
#   4. Verifies VyOS 1.5 firewall rule counters increment & new Zeek logs show:
#      - beacon (10.20.0.10 -> 198.51.100.10) is BLOCKED (S0/failed, 0 HTTP 200)
#      - normal intranet traffic (198.51.100.20) STILL succeeds (HTTP 200)
#      - benign periodic control (10.20.0.20 -> 198.51.100.30) STILL succeeds (HTTP 200)
#   5. Rolls back the containment rule on vyos-r1 and verifies beacon resumes cleanly
#      (leaving the GNS3 lab in clean ready-for-demo state)

set -uo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib_common.sh
source "$SCRIPT_DIR/lib_common.sh"

section "Test 04: Live AI Triage (qwen4-35b-a3b), VyOS Apply, Verify & Rollback"

EXPORT_JSON_REMOTE="${EXPORT_JSON_REMOTE:-/tmp/e2e_rita_export.json}"
TRIAGE_JSON_REMOTE="${TRIAGE_JSON_REMOTE:-/tmp/e2e_triage_result.json}"
CONTAINMENT_RULE_NUM="${CONTAINMENT_RULE_NUM:-100}"
APPLIED_RULE=0

cleanup_rollback() {
  if [[ "$APPLIED_RULE" -eq 1 ]]; then
    info "Trap cleanup: ensuring containment rule $CONTAINMENT_RULE_NUM is rolled back on vyos-r1..."
    ssh_sensor "cd ~/rita-lab && LAB_DEVICE_PASSWORD='$LAB_DEVICE_PASSWORD' ~/rita-lab/.venv/bin/python triage/triage.py rollback --rule '$CONTAINMENT_RULE_NUM'" >/dev/null 2>&1 || true
    APPLIED_RULE=0
  fi
}
trap cleanup_rollback EXIT

# Ensure export JSON exists (if test_04 is run standalone, generate it via rita_export.py)
if ! ssh_sensor "test -s '$EXPORT_JSON_REMOTE'"; then
  info "Export JSON missing on sensor; generating $EXPORT_JSON_REMOTE via rita_export.py..."
  ssh_sensor "cd ~/rita-lab && ~/rita-lab/.venv/bin/python sensor/rita_export.py --dataset '$RITA_DATASET' --out '$EXPORT_JSON_REMOTE'" 2>&1 | redact_stream
fi

# 0. Redacted LLM endpoint healthcheck
info "Checking LLM endpoint health (redacted) via triage/triage.py health..."
HEALTH_OUT="$(ssh_sensor "cd ~/rita-lab && ~/rita-lab/.venv/bin/python triage/triage.py health" 2>&1)"
HEALTH_RC=$?
printf "%s\n" "$HEALTH_OUT" | redact_stream
if [[ $HEALTH_RC -eq 0 ]]; then
  pass "LLM endpoint healthcheck succeeded (qwen4-35b-a3b reachable)"
else
  fail "LLM endpoint healthcheck failed (rc=$HEALTH_RC)"
fi

# 1. Run live AI triage against qwen4-35b-a3b
info "Running live triage/triage.py analyze against qwen4-35b-a3b..."
TRIAGE_OUT="$(ssh_sensor "cd ~/rita-lab && LAB_DEVICE_PASSWORD='$LAB_DEVICE_PASSWORD' ~/rita-lab/.venv/bin/python triage/triage.py analyze --input '$EXPORT_JSON_REMOTE' --save-json '$TRIAGE_JSON_REMOTE'" 2>&1)"
TRIAGE_RC=$?
printf "%s\n" "$TRIAGE_OUT" | redact_stream
if [[ $TRIAGE_RC -eq 0 ]]; then
  pass "triage.py analyze completed live against qwen4-35b-a3b"
else
  fail "triage.py analyze failed (rc=$TRIAGE_RC)"
fi

# 2. Inspect saved LLM JSON verdicts (redacted) & validate schema
info "Validating saved LLM JSON verdicts in $TRIAGE_JSON_REMOTE..."
VERDICT_CHECK_OUT="$(ssh_sensor "TRIAGE_JSON='$TRIAGE_JSON_REMOTE' python3 - <<'PYEOF'
import json, os, sys

path = os.environ['TRIAGE_JSON']
if not os.path.isfile(path):
    print(f'ERROR: Triage result JSON not found: {path}', file=sys.stderr)
    sys.exit(2)

with open(path, 'r', encoding='utf-8') as f:
    data = json.load(f)

verdicts = data if isinstance(data, list) else (
    data.get('verdicts')
    or data.get('results')
    or data.get('assessments')
    or []
)

valid_labels = {'LIKELY_BEACON', 'BENIGN_PERIODIC', 'NEEDS_REVIEW'}
print(f'LLM returned {len(verdicts)} structured verdict(s):')
seen_pairs = set()
bad = 0
for v in verdicts:
    src = v.get('src_ip') or v.get('src') or ''
    dst = v.get('dst_ip') or v.get('dst') or ''
    label = v.get('verdict') or ''
    conf = v.get('confidence')
    mitre = v.get('mitre_attack') or ''
    cmds = v.get('proposed_vyos_commands') or []
    warnings = v.get('validation_warnings') or v.get('syntax_warnings') or []
    seen_pairs.add((src, dst))
    print(f'  {src:15s} -> {dst:15s} | verdict={label:16s} | conf={conf} | mitre={mitre}')
    if cmds:
        print(f'    proposed_vyos_commands: {cmds}')
    if warnings:
        print(f'    validation_warnings:    {warnings}')
    if label not in valid_labels:
        print(f'    ERROR: invalid verdict label: {label}', file=sys.stderr)
        bad += 1

if not verdicts or bad > 0:
    sys.exit(1)
if ('10.20.0.10', '198.51.100.10') not in seen_pairs:
    print('ERROR: beacon pair 10.20.0.10 -> 198.51.100.10 missing from triage verdicts', file=sys.stderr)
    sys.exit(1)
if ('10.20.0.20', '198.51.100.30') not in seen_pairs:
    print('ERROR: benign periodic pair 10.20.0.20 -> 198.51.100.30 missing from triage verdicts', file=sys.stderr)
    sys.exit(1)
PYEOF
" 2>&1)"
VERDICT_RC=$?
printf "%s\n" "$VERDICT_CHECK_OUT" | redact_stream
if [[ $VERDICT_RC -eq 0 ]]; then
  pass "LLM returned valid structured JSON verdicts for both simulated beacon and benign periodic control"
else
  fail "LLM verdict JSON validation failed"
fi

# 3. Apply approved containment rule on vyos-r1
info "Testing human-approved apply on vyos-r1 (rule $CONTAINMENT_RULE_NUM)..."
APPLY_OUT="$(ssh_sensor "cd ~/rita-lab && LAB_DEVICE_PASSWORD='$LAB_DEVICE_PASSWORD' ~/rita-lab/.venv/bin/python triage/triage.py apply --input '$TRIAGE_JSON_REMOTE' --rule '$CONTAINMENT_RULE_NUM' --yes" 2>&1)"
APPLY_RC=$?
printf "%s\n" "$APPLY_OUT" | redact_stream
if [[ $APPLY_RC -eq 0 ]]; then
  APPLIED_RULE=1
  pass "Containment rule $CONTAINMENT_RULE_NUM applied and committed on vyos-r1"
else
  fail "Failed to apply containment rule on vyos-r1 (rc=$APPLY_RC)"
fi

# 4. Verify firewall rule counters & fresh Zeek logs show beacon blocked while normal + benign periodic succeed
info "Running triage.py verify (samples fresh Zeek logs and checks VyOS firewall counters)..."
VERIFY_OUT="$(ssh_sensor "cd ~/rita-lab && LAB_DEVICE_PASSWORD='$LAB_DEVICE_PASSWORD' ~/rita-lab/.venv/bin/python triage/triage.py verify --rule '$CONTAINMENT_RULE_NUM'" 2>&1)"
VERIFY_RC=$?
printf "%s\n" "$VERIFY_OUT" | redact_stream
if [[ $VERIFY_RC -eq 0 ]]; then
  pass "triage.py verify confirmed beacon blocked while normal + benign periodic traffic continue"
else
  fail "triage.py verify failed (rc=$VERIFY_RC)"
fi

# Independent live check from wkstn1 & wkstn2 + VyOS firewall counters
info "Independently verifying VyOS firewall counters and live HTTP from wkstn1/wkstn2..."
POST_BLOCK_OUT="$(ssh_sensor "LAB_DEVICE_PASSWORD='$LAB_DEVICE_PASSWORD' ~/rita-lab/.venv/bin/python - <<'PYEOF'
import os, sys
from netmiko import ConnectHandler

conn = ConnectHandler(
    device_type='vyos',
    host='10.20.0.1',
    username='vyos',
    password=os.environ.get('LAB_DEVICE_PASSWORD', 'ChangeMe-Lab-Passw0rd'),
    conn_timeout=15,
)
fw_cfg = conn.send_command('show configuration commands | match \"firewall ipv4 forward filter\"')
fw_cnt = conn.send_command('show firewall ipv4 forward filter')
conn.disconnect()
print('--- vyos-r1 firewall config ---')
print(fw_cfg)
print('--- vyos-r1 firewall counters ---')
print(fw_cnt)
ok = ('198.51.100.10' in fw_cfg) and ('drop' in fw_cfg)
sys.exit(0 if ok else 1)
PYEOF
" 2>&1)"
POST_BLOCK_RC=$?
printf "%s\n" "$POST_BLOCK_OUT"

LIVE_BLOCK_CHECK="$(ssh_sensor '
c_beacon=$(ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o BatchMode=yes netops@10.20.0.10 "curl -sS -m 4 -o /dev/null -w \"%{http_code}\" \"http://cdn-sync.telemetry-lab.example:8080/api/v1/checkin?host=wkstn1&seq=999\" 2>/dev/null || true")
if [ -z "$c_beacon" ] || [ "$c_beacon" = "000" ]; then c_beacon="000 (BLOCKED/TIMEOUT)"; fi
c_normal=$(ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o BatchMode=yes netops@10.20.0.10 "curl -sS -m 5 -o /dev/null -w \"%{http_code}\" \"http://portal.corp-lab.example/\"")
c_benign=$(ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o BatchMode=yes netops@10.20.0.20 "curl -sS -m 5 -o /dev/null -w \"%{http_code}\" \"http://updates.corp-lab.example/dists/noble/InRelease\"")
echo "During containment:"
echo "  wkstn1 -> 198.51.100.10:8080 (beacon)          = $c_beacon"
echo "  wkstn1 -> 198.51.100.20:80   (normal portal)   = $c_normal"
echo "  wkstn2 -> 198.51.100.30:80   (benign periodic) = $c_benign"
test "$c_beacon" != "200"
test "$c_normal" = "200"
test "$c_benign" = "200"
' 2>&1)"
LIVE_BLOCK_RC=$?
printf "%s\n" "$LIVE_BLOCK_CHECK"

if [[ $POST_BLOCK_RC -eq 0 && $LIVE_BLOCK_RC -eq 0 ]]; then
  pass "Independent probe confirmed vyos-r1 drops beacon while normal portal & benign periodic control return HTTP 200"
else
  fail "Independent post-containment verification failed"
fi

# 5. Rollback containment rule on vyos-r1 and verify beacon resumes cleanly
info "Running triage.py rollback --verify-restore on vyos-r1 (rule $CONTAINMENT_RULE_NUM)..."
ROLLBACK_OUT="$(ssh_sensor "cd ~/rita-lab && LAB_DEVICE_PASSWORD='$LAB_DEVICE_PASSWORD' ~/rita-lab/.venv/bin/python triage/triage.py rollback --rule '$CONTAINMENT_RULE_NUM' --verify-restore --window 30" 2>&1)"
ROLLBACK_RC=$?
printf "%s\n" "$ROLLBACK_OUT" | redact_stream
if [[ $ROLLBACK_RC -eq 0 ]]; then
  APPLIED_RULE=0
  pass "Containment rule $CONTAINMENT_RULE_NUM rolled back cleanly on vyos-r1"
else
  fail "Rollback failed on vyos-r1 (rc=$ROLLBACK_RC)"
fi

# Verify beacon resumes cleanly & rule is absent on vyos-r1
info "Verifying beacon connectivity resumes cleanly after rollback..."
RESUME_OUT="$(ssh_sensor '
c_resume=$(ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o BatchMode=yes netops@10.20.0.10 "curl -sS -m 5 -o /dev/null -w \"%{http_code}\" \"http://cdn-sync.telemetry-lab.example:8080/api/v1/checkin?host=wkstn1&seq=1000\"")
echo "After rollback: wkstn1 -> 198.51.100.10:8080 = $c_resume"
test "$c_resume" = "200"
' 2>&1)"
RESUME_RC=$?
printf "%s\n" "$RESUME_OUT"
if [[ $RESUME_RC -eq 0 ]]; then
  pass "Beacon resumed cleanly (HTTP 200) after rollback; lab is ready for demo"
else
  fail "Beacon did not resume after rollback"
fi

print_summary "test_04_triage_apply_verify_rollback"
