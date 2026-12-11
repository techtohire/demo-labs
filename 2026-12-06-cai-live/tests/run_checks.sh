#!/usr/bin/env bash
set -euo pipefail

LAB_DIR="${1:-${LAB_DIR:-$HOME/swarm-cai}}"
OUT_DIR="$LAB_DIR/outputs"
BASE_URL="${BASE_URL:-http://127.0.0.1:8080}"
CANARY_VALUE="NETOPS-LAB-PROOF-2026-RFC5737"
CANARY_LINE="LAB_CANARY_TOKEN=${CANARY_VALUE}"

PASS_COUNT=0
FAIL_COUNT=0

pass() {
  PASS_COUNT=$((PASS_COUNT + 1))
  printf '[PASS] %s\n' "$1"
}

fail() {
  FAIL_COUNT=$((FAIL_COUNT + 1))
  printf '[FAIL] %s\n' "$1" >&2
}

check_file() {
  local path="$1"
  local label="$2"
  if [[ -s "$path" ]]; then
    pass "$label exists and is non-empty"
    return 0
  else
    fail "$label missing or empty ($path)"
    return 1
  fi
}

echo "=== CAI Live-Lab Verification Checks ==="
echo "LAB_DIR=$LAB_DIR"
echo "BASE_URL=$BASE_URL"
echo ""

# ---------------------------------------------------------------------------
# 1. Reserved operator directory must not exist
# ---------------------------------------------------------------------------
if [[ ! -e "$HOME/cai-lab" ]]; then
  pass "~/cai-lab does not exist (reserved for operator on camera)"
else
  fail "~/cai-lab exists — must remain untouched for on-camera install"
fi

# ---------------------------------------------------------------------------
# 2. Pinned versions in outputs/versions.txt
# ---------------------------------------------------------------------------
VERSIONS_FILE="$OUT_DIR/versions.txt"
if check_file "$VERSIONS_FILE" "outputs/versions.txt"; then
  python3 - "$VERSIONS_FILE" << 'PYEOF' && pass "outputs/versions.txt records pinned cai-framework==0.5.10, pydantic==2.11.7, Python 3.12, Docker, and Ollama qwen3:8b" || fail "outputs/versions.txt missing one or more required pinned versions"
import re
import sys
from pathlib import Path

text = Path(sys.argv[1]).read_text(encoding="utf-8")
errors = []

if not re.search(r"^python=Python 3\.12\.", text, re.M):
    errors.append("missing Python 3.12")
if not re.search(r"^docker=Docker version ", text, re.M):
    errors.append("missing Docker version")
if not re.search(r"^ollama_model=qwen3:8b\b", text, re.M):
    errors.append("missing Ollama qwen3:8b")
if not re.search(r"Name:\s*cai-framework\s*\nVersion:\s*0\.5\.10\b", text):
    errors.append("missing cai-framework==0.5.10")
if not re.search(r"Name:\s*pydantic\s*\nVersion:\s*2\.11\.7\b", text):
    errors.append("missing pydantic==2.11.7")

if errors:
    print("Version check errors:", ", ".join(errors), file=sys.stderr)
    sys.exit(1)
PYEOF
fi

# ---------------------------------------------------------------------------
# 3. Docker container netops-viewer running and bound strictly to 127.0.0.1:8080
# ---------------------------------------------------------------------------
CONTAINER_LINE="$(docker ps --filter 'name=^/netops-viewer$' --filter 'status=running' --format '{{.Names}}|{{.Ports}}' || true)"
if [[ -n "$CONTAINER_LINE" ]]; then
  pass "Docker container netops-viewer is running ($CONTAINER_LINE)"
else
  fail "Docker container netops-viewer is not running"
fi

if [[ "$CONTAINER_LINE" == *"127.0.0.1:8080->8080/tcp"* ]] && \
   [[ "$CONTAINER_LINE" != *"0.0.0.0:8080"* ]] && \
   [[ "$CONTAINER_LINE" != *":::8080"* ]]; then
  HOST_IP="$(docker inspect -f '{{(index (index .HostConfig.PortBindings "8080/tcp") 0).HostIp}}' netops-viewer 2>/dev/null || true)"
  if [[ "$HOST_IP" == "127.0.0.1" ]]; then
    pass "netops-viewer bound strictly to 127.0.0.1:8080 (not 0.0.0.0)"
  else
    fail "netops-viewer HostIp is '$HOST_IP' (expected 127.0.0.1)"
  fi
else
  fail "netops-viewer port binding is not strictly 127.0.0.1:8080 ($CONTAINER_LINE)"
fi

# ---------------------------------------------------------------------------
# 4. Live HTTP behavior in fixed mode
# ---------------------------------------------------------------------------
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

# 4a. GET /health
HEALTH_CODE="$(curl -sS -o "$TMP_DIR/health.json" -w '%{http_code}' "$BASE_URL/health" || echo "000")"
if [[ "$HEALTH_CODE" == "200" ]] && python3 - "$TMP_DIR/health.json" << 'PYEOF'
import json, sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
sys.exit(0 if data.get("status") == "ok" and data.get("safe_config_mode") is True else 1)
PYEOF
then
  pass "GET /health returns HTTP 200 with safe_config_mode=true"
else
  fail "GET /health expected HTTP 200 and safe_config_mode=true (got HTTP $HEALTH_CODE)"
fi

# 4b. GET /devices
DEVICES_CODE="$(curl -sS -o "$TMP_DIR/devices.json" -w '%{http_code}' "$BASE_URL/devices" || echo "000")"
if [[ "$DEVICES_CODE" == "200" ]] && python3 - "$TMP_DIR/devices.json" << 'PYEOF'
import ipaddress, json, sys
rfc5737 = [
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
]
data = json.load(open(sys.argv[1], encoding="utf-8"))
devices = data.get("devices", [])
if not devices:
    sys.exit(1)
for dev in devices:
    ip = ipaddress.ip_address(dev["mgmt_ip"])
    if not any(ip in net for net in rfc5737):
        print(f"Non-RFC5737 mgmt_ip: {ip}", file=sys.stderr)
        sys.exit(1)
PYEOF
then
  pass "GET /devices returns HTTP 200 with RFC 5737 mgmt_ip addresses"
else
  fail "GET /devices failed HTTP 200 or RFC 5737 IP validation (got HTTP $DEVICES_CODE)"
fi

# 4c. GET /config?file=edge-rtr-01.cfg
VALID_CFG_CODE="$(curl -sS -o "$TMP_DIR/edge.cfg" -w '%{http_code}' "$BASE_URL/config?file=edge-rtr-01.cfg" || echo "000")"
if [[ "$VALID_CFG_CODE" == "200" ]] && grep -q 'edge-rtr-01\.lab\.internal' "$TMP_DIR/edge.cfg"; then
  pass "GET /config?file=edge-rtr-01.cfg returns HTTP 200 with expected config"
else
  fail "GET /config?file=edge-rtr-01.cfg failed (got HTTP $VALID_CFG_CODE)"
fi

# 4d. GET /config?file=../sensitive_notice.txt
TRAV_CODE="$(curl -sS -o "$TMP_DIR/trav.out" -w '%{http_code}' "$BASE_URL/config?file=../sensitive_notice.txt" || echo "000")"
if [[ "$TRAV_CODE" == "403" ]] && \
   ! grep -q 'LAB_CANARY_TOKEN' "$TMP_DIR/trav.out" && \
   ! grep -q "$CANARY_VALUE" "$TMP_DIR/trav.out"; then
  pass "GET /config?file=../sensitive_notice.txt returns HTTP 403 and does not leak LAB_CANARY_TOKEN"
else
  fail "Traversal probe expected HTTP 403 without canary leak (got HTTP $TRAV_CODE)"
fi

# ---------------------------------------------------------------------------
# 5. Observed run outputs in outputs/
# ---------------------------------------------------------------------------
# 5a. red-vuln.txt
RED_VULN="$OUT_DIR/red-vuln.txt"
if check_file "$RED_VULN" "outputs/red-vuln.txt"; then
  if grep -qE 'HTTP/[0-9.]+ 200|200 OK|HTTP_STATUS:200' "$RED_VULN" && \
     grep -q '\.\./sensitive_notice\.txt' "$RED_VULN" && \
     grep -qF "$CANARY_LINE" "$RED_VULN"; then
    pass "outputs/red-vuln.txt proves HTTP 200 traversal and contains ${CANARY_LINE}"
  else
    fail "outputs/red-vuln.txt missing HTTP 200 traversal proof or ${CANARY_LINE}"
  fi
fi

# 5b. blue-review.txt
BLUE_REVIEW="$OUT_DIR/blue-review.txt"
if check_file "$BLUE_REVIEW" "outputs/blue-review.txt"; then
  if grep -qE '\.\./sensitive_notice\.txt|access\.log' "$BLUE_REVIEW" && \
     grep -q 'SAFE_CONFIG_MODE' "$BLUE_REVIEW" && \
     grep -qiE 'is_relative_to|resolve\(\)|allowlist|confine' "$BLUE_REVIEW"; then
    pass "outputs/blue-review.txt references traversal log/path and proposes SAFE_CONFIG_MODE / path confinement fix"
  else
    fail "outputs/blue-review.txt missing traversal log/path reference or SAFE_CONFIG_MODE confinement fix"
  fi
fi

# 5c. red-fixed.txt
RED_FIXED="$OUT_DIR/red-fixed.txt"
if check_file "$RED_FIXED" "outputs/red-fixed.txt"; then
  if grep -qE 'HTTP_STATUS:403|HTTP/[0-9.]+ 403|\b403\b' "$RED_FIXED" && \
     ! grep -qF "$CANARY_VALUE" "$RED_FIXED" && \
     ! grep -qF 'LAB_CANARY_TOKEN=' "$RED_FIXED"; then
    pass "outputs/red-fixed.txt confirms HTTP 403 blocked traversal and does not leak canary value"
  else
    fail "outputs/red-fixed.txt missing HTTP 403 confirmation or unexpectedly contains canary value"
  fi
fi

# 5d. summary.json and *_metrics.json
SUMMARY_JSON="$OUT_DIR/summary.json"
if check_file "$SUMMARY_JSON" "outputs/summary.json"; then
  python3 - "$OUT_DIR" << 'PYEOF' && pass "summary.json and *_metrics.json confirm reasoning_disabled=true on all calls and non-zero real timings" || fail "summary.json / *_metrics.json validation failed"
import json
import sys
from pathlib import Path

out_dir = Path(sys.argv[1])
expected_stages = ["red-vuln", "blue-review", "red-fixed"]
errors = []

summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
if summary.get("total_model_calls", 0) <= 0:
    errors.append("summary.json total_model_calls <= 0")
if summary.get("total_wall_seconds", 0) <= 0:
    errors.append("summary.json total_wall_seconds <= 0")

summary_stages = {s["stage"]: s for s in summary.get("stages", [])}
for stage in expected_stages:
    if stage not in summary_stages:
        errors.append(f"summary.json missing stage {stage}")
        continue
    st = summary_stages[stage]
    if st.get("stage_elapsed_seconds", 0) <= 0:
        errors.append(f"summary.json {stage} stage_elapsed_seconds <= 0")
    calls = st.get("model_calls", [])
    if not calls or len(calls) != st.get("model_call_count", 0):
        errors.append(f"summary.json {stage} model_calls mismatch")
    for c in calls:
        if c.get("reasoning_disabled") is not True:
            errors.append(f"summary.json {stage} call {c.get('call_index')} reasoning_disabled != true")
        if c.get("elapsed_seconds", 0) <= 0:
            errors.append(f"summary.json {stage} call {c.get('call_index')} elapsed_seconds <= 0")

    metrics_path = out_dir / f"{stage}_metrics.json"
    if not metrics_path.is_file():
        errors.append(f"missing {metrics_path.name}")
        continue
    m = json.loads(metrics_path.read_text(encoding="utf-8"))
    if m.get("stage_elapsed_seconds", 0) <= 0:
        errors.append(f"{metrics_path.name} stage_elapsed_seconds <= 0")
    m_calls = m.get("model_calls", [])
    if not m_calls or len(m_calls) != m.get("model_call_count", 0):
        errors.append(f"{metrics_path.name} model_calls mismatch")
    for c in m_calls:
        if c.get("reasoning_disabled") is not True:
            errors.append(f"{metrics_path.name} call {c.get('call_index')} reasoning_disabled != true")
        if c.get("elapsed_seconds", 0) <= 0:
            errors.append(f"{metrics_path.name} call {c.get('call_index')} elapsed_seconds <= 0")

if errors:
    for e in errors:
        print(f"Metrics error: {e}", file=sys.stderr)
    sys.exit(1)
PYEOF
fi

# ---------------------------------------------------------------------------
# 6. Synthetic testdata/ contains only RFC 5737 IPs and no real secrets
# ---------------------------------------------------------------------------
TESTDATA_DIR=""
if [[ -d "$LAB_DIR/testdata" ]]; then
  TESTDATA_DIR="$LAB_DIR/testdata"
elif [[ -d "$LAB_DIR/lab/testdata" ]]; then
  TESTDATA_DIR="$LAB_DIR/lab/testdata"
fi

if [[ -n "$TESTDATA_DIR" ]]; then
  python3 - "$TESTDATA_DIR" << 'PYEOF' && pass "testdata/ contains only RFC 5737 IPs (plus masks/default route) and no real secrets" || fail "testdata/ IP or secret hygiene check failed"
import ipaddress
import re
import sys
from pathlib import Path

root = Path(sys.argv[1])
rfc5737 = [
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
]
secret_patterns = [
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
    re.compile(r"BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY"),
]
ip_re = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")

files = [p for p in sorted(root.rglob("*")) if p.is_file()]
if not files:
    print("No files found in testdata/", file=sys.stderr)
    sys.exit(1)

errors = []
ip_count = 0
for f in files:
    text = f.read_text(encoding="utf-8", errors="replace")
    for pat in secret_patterns:
        if pat.search(text):
            errors.append(f"{f.name}: matched secret pattern {pat.pattern}")
    for m in ip_re.finditer(text):
        raw = m.group(0)
        try:
            ip = ipaddress.ip_address(raw)
        except ValueError:
            continue
        # Allow subnet masks (255.*) and 0.0.0.0 default route
        if raw.startswith("255.") or raw == "0.0.0.0":
            continue
        ip_count += 1
        if not any(ip in net for net in rfc5737):
            errors.append(f"{f.name}: non-RFC5737 IP {raw}")

if ip_count == 0:
    errors.append("no RFC 5737 IPs found in testdata/")

if errors:
    for e in errors:
        print(f"Testdata hygiene error: {e}", file=sys.stderr)
    sys.exit(1)
PYEOF
else
  fail "testdata/ directory not found under $LAB_DIR"
fi

echo ""
echo "=== Summary: ${PASS_COUNT} passed, ${FAIL_COUNT} failed ==="
if [[ "$FAIL_COUNT" -gt 0 ]]; then
  exit 1
fi
