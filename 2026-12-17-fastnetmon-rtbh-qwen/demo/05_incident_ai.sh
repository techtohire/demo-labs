#!/usr/bin/env bash
# 05 — Generate local LLM JSON incident summary and run deterministic 9-field judge.
# Loads credentials silently from mode-600 ~/fn-lab/.env inside client/llm_client.py; never prints secrets.

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"

OUT_JSON="${FN_LAB_DIR}/demo/last_ai_scorecard.json"

banner "05 — Local LLM Incident Report & Deterministic 9-Field Scorecard"

if [ -s "${DEMO_EVIDENCE_DIR}/attack_details.txt" ] \
   && [ -s "${DEMO_EVIDENCE_DIR}/gobgp_rib.txt" ] \
   && [ -s "${DEMO_EVIDENCE_DIR}/ping_mitigated.txt" ]; then
  EVIDENCE_DIR="${DEMO_EVIDENCE_DIR}"
  EVIDENCE_DISPLAY="~/fn-lab/demo/last_run_evidence"
else
  EVIDENCE_DIR="${FN_LAB_DIR}/tests/e2e_evidence"
  EVIDENCE_DISPLAY="~/fn-lab/tests/e2e_evidence"
fi

section "1. Evidence Input"
info "Using captured RTBH evidence directory: ${EVIDENCE_DISPLAY}"
echo_cmd "demo-lab" "ls -1 ${EVIDENCE_DISPLAY}"
ls -1 "$EVIDENCE_DIR"

section "2. Run Local LLM Incident Analyst & Deterministic Judge"
echo_cmd "demo-lab" "python3 ~/fn-lab/client/incident_ai.py --evidence-dir ${EVIDENCE_DISPLAY} --out ~/fn-lab/demo/last_ai_scorecard.json"
timeout 90 python3 "${FN_LAB_DIR}/client/incident_ai.py" \
  --evidence-dir "$EVIDENCE_DIR" \
  --out "$OUT_JSON"

section "3. Structured JSON Report Returned by Local LLM"
echo_cmd "demo-lab" "python3 -c 'import json; print(json.dumps(json.load(open(\"~/fn-lab/demo/last_ai_scorecard.json\"))[\"llm_parsed\"], indent=2))'"
python3 - "$OUT_JSON" <<'PYEOF'
import json, sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
print(json.dumps(data.get("llm_parsed", {}), indent=2))
PYEOF

echo ""
pass "05 complete: LLM JSON report and deterministic scorecard saved to ~/fn-lab/demo/last_ai_scorecard.json."
