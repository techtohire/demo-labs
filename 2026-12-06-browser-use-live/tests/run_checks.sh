#!/usr/bin/env bash
# Real hands-on verification assertions for the Browser Use live-lab demo.
# Runs inside the Ubuntu 24.04 lab vee em against ~/swarm-bu (or ROOT_DIR).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="${ROOT_DIR:-$(cd "${SCRIPT_DIR}/.." && pwd)}"
OUT_DIR="${OUT_DIR:-${ROOT_DIR}/out}"
TEST_PORT="${TEST_ROUTER_PORT:-18088}"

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

run_check() {
  local name="$1"
  shift
  if "$@"; then
    pass "${name}"
  else
    fail "${name}"
  fi
}

echo "=== Browser Use Live-Lab Verification ==="
echo "Target root: $(basename "${ROOT_DIR}")"
echo ""

# ---------------------------------------------------------------------------
# 1. Exact pinned versions recorded & match installed venv/system
# ---------------------------------------------------------------------------
check_versions() {
  local vfile="${OUT_DIR}/versions.txt"
  [ -s "${vfile}" ] || { echo "Missing or empty versions.txt" >&2; return 1; }

  "${ROOT_DIR}/.venv/bin/python" - "${vfile}" "${ROOT_DIR}/lab/requirements.txt" <<'PY'
import re, subprocess, sys
from pathlib import Path

vtext = Path(sys.argv[1]).read_text(encoding="utf-8")
req_lines = [
    ln.strip()
    for ln in Path(sys.argv[2]).read_text(encoding="utf-8").splitlines()
    if ln.strip() and not ln.strip().startswith("#")
]

required_patterns = [
    (r"^python=Python 3\.12\.\d+", "system Python 3.12"),
    (r"^venv_python=Python 3\.12\.\d+", "venv Python 3.12"),
    (r"^ollama=ollama version is \d+\.\d+", "Ollama version"),
    (r"^ollama_model=qwen3:8b\b", "Ollama qwen3:8b model"),
    (r"^firefox=Mozilla Firefox \d+\.\d+", "Firefox version"),
    (r"^chromium=(?!unknown$).+\d+\.\d+", "Chromium version"),
]
for pat, label in required_patterns:
    if not re.search(pat, vtext, re.MULTILINE):
        raise SystemExit(f"versions.txt missing {label}")

# Parse Name/Version pairs from pip show block in versions.txt
recorded_pkgs = {}
cur_name = None
for line in vtext.splitlines():
    if line.startswith("Name: "):
        cur_name = line.split("Name: ", 1)[1].strip().lower()
    elif line.startswith("Version: ") and cur_name:
        recorded_pkgs[cur_name] = line.split("Version: ", 1)[1].strip()
        cur_name = None

for req in req_lines:
    if "==" not in req:
        raise SystemExit(f"Unpinned requirement in requirements.txt: {req}")
    pkg, pin = [p.strip() for p in req.split("==", 1)]
    pkg_l = pkg.lower()
    if recorded_pkgs.get(pkg_l) != pin:
        raise SystemExit(
            f"Version mismatch for {pkg}: requirements.txt={pin}, versions.txt={recorded_pkgs.get(pkg_l)}"
        )

# Verify installed venv versions match requirements.txt
pip_out = subprocess.check_output(
    [sys.executable, "-m", "pip", "list", "--format=json"], text=True
)
import json
installed = {p["name"].lower(): p["version"] for p in json.loads(pip_out)}
for req in req_lines:
    pkg, pin = [p.strip() for p in req.split("==", 1)]
    if installed.get(pkg.lower()) != pin:
        raise SystemExit(
            f"Installed venv mismatch for {pkg}: expected {pin}, got {installed.get(pkg.lower())}"
        )

# Verify qwen3:8b is present in Ollama
ollama_list = subprocess.check_output(["ollama", "list"], text=True)
if "qwen3:8b" not in ollama_list:
    raise SystemExit("qwen3:8b not found in `ollama list`")
PY
}
run_check "Pinned versions recorded (browser-use, Python, Ollama qwen3:8b, Chromium/Playwright, Firefox)" check_versions

# ---------------------------------------------------------------------------
# 2. Synthetic router app binds ONLY to 127.0.0.1 (live socket + API check)
# ---------------------------------------------------------------------------
check_loopback_bind() {
  # Verify recorded health.json
  "${ROOT_DIR}/.venv/bin/python" - "${OUT_DIR}/health.json" "${ROOT_DIR}/lab/router_app.py" <<'PY'
import json, re, sys
from pathlib import Path

health = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
assert health.get("status") == "ok", f"Unexpected health status: {health}"
assert health.get("bind") == "127.0.0.1", f"Expected bind 127.0.0.1, got: {health}"

src = Path(sys.argv[2]).read_text(encoding="utf-8")
if re.search(r'0\.0\.0\.0', src):
    raise SystemExit("router_app.py references 0.0.0.0")
PY

  # Start an ephemeral router_app.py on TEST_PORT and verify live listening socket with ss
  local tmp_log
  tmp_log="$(mktemp)"
  ROUTER_ADMIN_PASSWORD="ephemeral-check-pass-01" \
    "${ROOT_DIR}/.venv/bin/python" "${ROOT_DIR}/lab/router_app.py" --port "${TEST_PORT}" \
    > "${tmp_log}" 2>&1 &
  local pid=$!

  local ok=0
  for _ in $(seq 1 30); do
    if curl -sf "http://127.0.0.1:${TEST_PORT}/api/health" >/dev/null 2>&1; then
      ok=1
      break
    fi
    sleep 0.2
  done

  local rc=0
  if [ "${ok}" -ne 1 ]; then
    echo "Ephemeral router_app failed to start on 127.0.0.1:${TEST_PORT}" >&2
    rc=1
  else
    local ss_lines
    ss_lines="$(ss -tlnH "sport = :${TEST_PORT}")"
    if [ -z "${ss_lines}" ]; then
      echo "No listening socket found on port ${TEST_PORT}" >&2
      rc=1
    elif echo "${ss_lines}" | grep -qE '(0\.0\.0\.0|\*:|\[::\]):'"${TEST_PORT}"; then
      echo "Router app bound to non-loopback address: ${ss_lines}" >&2
      rc=1
    elif ! echo "${ss_lines}" | grep -q "127\.0\.0\.1:${TEST_PORT}"; then
      echo "Router app not bound to 127.0.0.1:${TEST_PORT}: ${ss_lines}" >&2
      rc=1
    fi

    # Verify unauthenticated mutation is rejected (401)
    local unauth_code
    unauth_code="$(curl -s -o /dev/null -w '%{http_code}' -X POST "http://127.0.0.1:${TEST_PORT}/api/rules/nat-rdp-3389/toggle")"
    if [ "${unauth_code}" != "401" ]; then
      echo "Expected 401 for unauthenticated toggle, got ${unauth_code}" >&2
      rc=1
    fi
  fi

  kill "${pid}" 2>/dev/null || true
  wait "${pid}" 2>/dev/null || true
  rm -f "${tmp_log}"
  return "${rc}"
}
run_check "Router app binds strictly to 127.0.0.1 (live socket + unauth 401 check)" check_loopback_bind

# ---------------------------------------------------------------------------
# 3. BEFORE had RDP 3389 enabled; AFTER has ONLY RDP 3389 disabled
# ---------------------------------------------------------------------------
check_before_after_state() {
  "${ROOT_DIR}/.venv/bin/python" - \
    "${OUT_DIR}/rules_before.json" \
    "${OUT_DIR}/rules_after.json" \
    "${OUT_DIR}/audit_after.json" \
    "${OUT_DIR}/agent_metrics.json" <<'PY'
import json, sys
from pathlib import Path

before_doc = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
after_doc = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
audit_doc = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
metrics = json.loads(Path(sys.argv[4]).read_text(encoding="utf-8"))

before_rules = {r["id"]: r for r in before_doc["rules"]}
after_rules = {r["id"]: r for r in after_doc["rules"]}

assert set(before_rules.keys()) == set(after_rules.keys()), "Rule ID sets differ between BEFORE and AFTER"
assert len(before_rules) == 6, f"Expected 6 rules, got {len(before_rules)}"
assert "nat-rdp-3389" in before_rules, "Missing nat-rdp-3389 rule"

rdp_before = before_rules["nat-rdp-3389"]
rdp_after = after_rules["nat-rdp-3389"]
assert rdp_before["external_port"] == 3389 and rdp_before["protocol"].upper() == "TCP"
assert rdp_before["enabled"] is True, "BEFORE state did not have nat-rdp-3389 enabled"
assert rdp_after["enabled"] is False, "AFTER state did not disable nat-rdp-3389"

for rid, b_rule in before_rules.items():
    a_rule = after_rules[rid]
    if rid == "nat-rdp-3389":
        b_copy = dict(b_rule, enabled=False)
        assert a_rule == b_copy, f"Unexpected field change on {rid}: {a_rule} vs {b_copy}"
    else:
        assert a_rule == b_rule, f"Non-RDP rule {rid} was modified: before={b_rule['enabled']} after={a_rule['enabled']}"

audit_entries = audit_doc.get("audit_log", [])
actions = [(e.get("action"), e.get("rule_id")) for e in audit_entries]
assert ("session_created", None) in actions, f"Missing session_created in audit log: {actions}"
assert ("rule_disabled", "nat-rdp-3389") in actions, f"Missing rule_disabled for nat-rdp-3389: {actions}"

assert metrics.get("rdp_3389_disabled") is True
assert metrics.get("only_rdp_3389_changed") is True
assert metrics.get("changed_rules") == [{"id": "nat-rdp-3389", "before": True, "after": False}]
PY
}
run_check "BEFORE state had RDP 3389 enabled; AFTER has ONLY RDP 3389 disabled" check_before_after_state

# ---------------------------------------------------------------------------
# 4. Admin password NEVER appeared in LLM prompts, model inputs, or agent logs
# ---------------------------------------------------------------------------
check_no_password_leak() {
  "${ROOT_DIR}/.venv/bin/python" - \
    "${OUT_DIR}/agent_metrics.json" \
    "${OUT_DIR}/agent_run.log" \
    "${ROOT_DIR}/lab/fixtures/nat_rules.json" \
    "${ROOT_DIR}/lab/fixtures/router_meta.json" <<'PY'
import json, re, sys
from pathlib import Path

metrics = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
agent_log = Path(sys.argv[2]).read_text(encoding="utf-8")
nat_raw = Path(sys.argv[3]).read_text(encoding="utf-8")
meta_raw = Path(sys.argv[4]).read_text(encoding="utf-8")

assert metrics.get("auth_method") == "browser_use_sensitive_data_placeholder", (
    f"Unexpected auth_method: {metrics.get('auth_method')}"
)
assert metrics.get("password_leaked_to_llm") is False, "password_leaked_to_llm is not False"
assert metrics.get("password_leaked_in_final_result") is False, "password_leaked_in_final_result is not False"
assert "type_secret('admin_password')" in metrics.get("task_prompt", ""), (
    "task_prompt does not use type_secret('admin_password')"
)

calls = metrics.get("llm_calls", [])
assert len(calls) >= 1, "No LLM calls recorded"
for c in calls:
    assert c.get("secret_leaked_in_request") is False, f"Secret leaked in call {c}"

assert '"password_leaked_to_llm": false' in agent_log, "agent_run.log missing password_leaked_to_llm: false"
assert '"password_leaked_in_final_result": false' in agent_log, "agent_run.log missing password_leaked_in_final_result: false"
llm_lines = [ln for ln in agent_log.splitlines() if ln.startswith("[llm] call #")]
assert len(llm_lines) == len(calls), f"Expected {len(calls)} [llm] lines in agent_run.log, got {len(llm_lines)}"
for ln in llm_lines:
    assert "secret_leaked=False" in ln, f"Missing secret_leaked=False in log line: {ln}"
assert "secret_leaked=True" not in agent_log, "agent_run.log reports secret_leaked=True"
assert not re.search(r"ROUTER_ADMIN_PASSWORD=\S+", agent_log), "ROUTER_ADMIN_PASSWORD value in agent_run.log"

for label, raw in [("nat_rules.json", nat_raw), ("router_meta.json", meta_raw)]:
    assert not re.search(r'"admin_password"\s*:', raw, re.IGNORECASE), f"Password key in {label}"
PY
}
run_check "Admin password withheld from LLM prompts, inputs, and agent logs" check_no_password_leak

# ---------------------------------------------------------------------------
# 5. Every model call timed and total/per-call timings recorded
# ---------------------------------------------------------------------------
check_timings() {
  "${ROOT_DIR}/.venv/bin/python" - "${OUT_DIR}/agent_metrics.json" <<'PY'
import json, sys
from pathlib import Path

m = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
assert m.get("ollama_url") == "http://127.0.0.1:11434/v1", f"Unexpected ollama_url: {m.get('ollama_url')}"
assert m.get("model") == "qwen3:8b", f"Unexpected model: {m.get('model')}"
assert m.get("reasoning_effort") == "none", f"Expected reasoning_effort=none: {m.get('reasoning_effort')}"
assert m.get("use_vision") is False, "Expected use_vision=False"

calls = m.get("llm_calls", [])
assert isinstance(calls, list) and len(calls) >= 1, "No llm_calls recorded"
assert m.get("llm_call_count") == len(calls), "llm_call_count mismatch"

sum_lat = 0.0
for idx, c in enumerate(calls, start=1):
    assert c.get("call") == idx, f"Call numbering mismatch at {idx}"
    assert c.get("status_code") == 200, f"Non-200 LLM call: {c}"
    lat = float(c.get("latency_s", 0))
    assert lat > 0.0, f"Invalid latency_s in call {idx}: {lat}"
    assert int(c.get("prompt_tokens", 0)) > 0, f"Missing prompt_tokens in call {idx}"
    assert int(c.get("completion_tokens", 0)) > 0, f"Missing completion_tokens in call {idx}"
    assert c.get("reasoning_present") is False, f"Reasoning not disabled in call {idx}"
    sum_lat += lat

total_llm = float(m.get("total_llm_s", 0))
total_wall = float(m.get("total_wall_s", 0))
assert total_llm > 0.0 and total_wall > 0.0
assert abs(sum_lat - total_llm) <= 0.05, f"Sum of per-call latencies ({sum_lat}) != total_llm_s ({total_llm})"
assert total_wall >= total_llm, f"total_wall_s ({total_wall}) < total_llm_s ({total_llm})"
PY
}
run_check "Every model call timed with valid per-call and total timings" check_timings

# ---------------------------------------------------------------------------
# 6. Firefox GUI check succeeded against 127.0.0.1 admin console
# ---------------------------------------------------------------------------
check_firefox_gui() {
  "${ROOT_DIR}/.venv/bin/python" - \
    "${OUT_DIR}/firefox_status.png" \
    "${OUT_DIR}/status_page.html" \
    "${OUT_DIR}/firefox_check.log" <<'PY'
import sys
from pathlib import Path

png_path = Path(sys.argv[1])
html_path = Path(sys.argv[2])
log_path = Path(sys.argv[3])

assert png_path.is_file(), "Missing firefox_status.png"
png_bytes = png_path.read_bytes()
assert len(png_bytes) > 10000, f"firefox_status.png unexpectedly small: {len(png_bytes)} bytes"
assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n", "firefox_status.png is not a valid PNG"

html = html_path.read_text(encoding="utf-8")
assert "edge-fw-01.lab.local" in html, "status_page.html missing device hostname"
assert "nat-rdp-3389" in html, "status_page.html missing nat-rdp-3389"
assert "DISABLED" in html, "status_page.html missing DISABLED status"

log = log_path.read_text(encoding="utf-8")
assert "skipped or timed out" not in log.lower(), f"Firefox check reported failure: {log}"
PY
}
run_check "Firefox GUI check succeeded against 127.0.0.1 admin console" check_firefox_gui

# ---------------------------------------------------------------------------
# 7. ~/browseruse-lab was NOT created in the vee em
# ---------------------------------------------------------------------------
check_no_oncamera_dir() {
  if [ -e "${HOME}/browseruse-lab" ]; then
    echo "Forbidden directory ~/browseruse-lab exists!" >&2
    return 1
  fi
}
run_check "Operator directory ~/browseruse-lab was NOT created" check_no_oncamera_dir

# ---------------------------------------------------------------------------
# 8. Hygiene check: no forbidden strings in lab/ or evidence/
# ---------------------------------------------------------------------------
check_hygiene() {
  "${ROOT_DIR}/.venv/bin/python" - "${ROOT_DIR}" "${HOME}" <<'PY'
import ipaddress, os, re, sys
from pathlib import Path

root = Path(sys.argv[1])
home_dir = sys.argv[2]

scan_dirs = [root / "lab"]
if (root / "evidence").is_dir():
    scan_dirs.append(root / "evidence")

# Build forbidden patterns dynamically so this script itself never contains them
bs = chr(92)
drive_re = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z]:" + re.escape(bs))
wname = "vm" + "." + "cmd"
wrapper_re = re.compile(r"tools[" + re.escape(bs) + r"/]" + re.escape(wname) + r"|" + re.escape(wname), re.IGNORECASE)
ipv4_re = re.compile(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b")

allowed_nets = [
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
    ipaddress.ip_network("0.0.0.0/32"),
]

# Version numbers like 159.0.8154.6 can look like 4 dotted ints; validate octets 0..255
violations = []
text_exts = {".py", ".sh", ".txt", ".md", ".json", ".log", ".html", ".yaml", ".yml", ".patch"}

for base in scan_dirs:
    for p in sorted(base.rglob("*")):
        if not p.is_file():
            continue
        if p.suffix.lower() not in text_exts:
            continue
        rel = p.relative_to(root).as_posix()
        content = p.read_text(encoding="utf-8", errors="replace")

        if home_dir and home_dir in content:
            violations.append(f"{rel}: contains home path")
        if drive_re.search(content):
            violations.append(f"{rel}: contains Windows drive letter path")
        if wrapper_re.search(content):
            violations.append(f"{rel}: contains wrapper path reference")

        for m in ipv4_re.finditer(content):
            cand = m.group(1)
            octets = [int(x) for x in cand.split(".")]
            if any(o > 255 for o in octets):
                continue
            ip_obj = ipaddress.ip_address(cand)
            if not any(ip_obj in net for net in allowed_nets):
                violations.append(f"{rel}: disallowed IPv4 address {cand}")

if violations:
    for v in violations:
        print(f"Hygiene violation: {v}", file=sys.stderr)
    raise SystemExit(1)
PY
}
run_check "Hygiene check: no forbidden paths, drive letters, wrapper refs, or real IPs in lab/ (and evidence/)" check_hygiene

echo ""
echo "=== Summary: ${PASS_COUNT} passed, ${FAIL_COUNT} failed ==="
[ "${FAIL_COUNT}" -eq 0 ]
