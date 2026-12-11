#!/usr/bin/env bash
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${ROOT_DIR}"

PYTHON_BIN="python3"
if [[ -x "${ROOT_DIR}/.venv/bin/python3" ]]; then
  PYTHON_BIN="${ROOT_DIR}/.venv/bin/python3"
fi

PASS_COUNT=0
FAIL_COUNT=0

pass() {
  echo "[PASS] $1"
  PASS_COUNT=$((PASS_COUNT + 1))
}

fail() {
  echo "[FAIL] $1"
  FAIL_COUNT=$((FAIL_COUNT + 1))
}

run_py_check() {
  local label="$1"
  local output
  if output="$("${PYTHON_BIN}" - 2>&1)"; then
    while IFS= read -r line; do
      [[ -n "${line}" ]] && echo "${line}"
    done <<< "${output}"
    pass "${label}"
  else
    while IFS= read -r line; do
      [[ -n "${line}" ]] && echo "${line}"
    done <<< "${output}"
    fail "${label}"
  fi
}

echo "=== AutoGen NetOps CAB Live-Lab Verification ==="
echo "Working directory: $(basename "${ROOT_DIR}")"
echo "Python interpreter: $(basename "${PYTHON_BIN}")"
echo ""

# ---------------------------------------------------------------------------
# Check 1: output/versions.txt confirms autogen-agentchat + autogen-ext, no ag2
# ---------------------------------------------------------------------------
run_py_check "Check 1: versions.txt has autogen-agentchat and autogen-ext, and NO ag2" <<'PY'
import pathlib, re, sys

p = pathlib.Path("output/versions.txt")
if not p.is_file():
    print("  Missing output/versions.txt")
    sys.exit(1)

text = p.read_text(encoding="utf-8", errors="replace")
if not text.strip():
    print("  output/versions.txt is empty")
    sys.exit(1)

has_agentchat = bool(re.search(r"(?im)^autogen[-_]agentchat\b", text))
has_ext = bool(re.search(r"(?im)^autogen[-_]ext\b", text))
has_ag2 = bool(re.search(r"(?im)^ag2(\s|==|>=|<=|$)", text))

if not has_agentchat:
    print("  autogen-agentchat not found in output/versions.txt")
    sys.exit(1)
if not has_ext:
    print("  autogen-ext not found in output/versions.txt")
    sys.exit(1)
if has_ag2:
    print("  Forbidden package 'ag2' found in output/versions.txt")
    sys.exit(1)

# Also verify ag2 is not installed in the active Python environment
try:
    import importlib.metadata as md
    try:
        v = md.version("ag2")
        print(f"  Forbidden package 'ag2' ({v}) is installed in Python environment")
        sys.exit(1)
    except md.PackageNotFoundError:
        pass
except Exception:
    pass

print("  Verified autogen-agentchat + autogen-ext present, ag2 absent")
PY

# ---------------------------------------------------------------------------
# Check 2: Scenario 1 handoff sequence, REJECTED -> APPROVED, auditor tools, AUDIT COMPLETE
# ---------------------------------------------------------------------------
run_py_check "Check 2: Scenario 1 handoffs, reject-revise loop, auditor apply_and_verify, AUDIT COMPLETE" <<'PY'
import json, pathlib, re, sys

events_path = pathlib.Path("output/scenario1_events.jsonl")
log_path = pathlib.Path("output/scenario1.log")

for p in (events_path, log_path):
    if not p.is_file() or not p.read_text(encoding="utf-8", errors="replace").strip():
        print(f"  Missing or empty {p}")
        sys.exit(1)

events = []
for idx, line in enumerate(events_path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
    line = line.strip()
    if not line:
        continue
    try:
        events.append(json.loads(line))
    except json.JSONDecodeError as exc:
        print(f"  Invalid JSON on line {idx} of {events_path}: {exc}")
        sys.exit(1)

log_text = log_path.read_text(encoding="utf-8", errors="replace")

# Extract handoffs in order
handoffs = []
for ev in events:
    ev_type = str(ev.get("type") or ev.get("event") or ev.get("kind") or "").lower()
    src = str(ev.get("source") or ev.get("from") or ev.get("sender") or "").strip()
    tgt = str(ev.get("target") or ev.get("to") or "").strip()
    if "handoff" in ev_type and src and tgt:
        handoffs.append((src, tgt))
    elif tgt and src and ev.get("target") is not None:
        handoffs.append((src, tgt))

expected_seq = [
    ("planner", "risk_reviewer"),
    ("risk_reviewer", "planner"),
    ("planner", "risk_reviewer"),
    ("risk_reviewer", "implementer"),
    ("implementer", "auditor"),
]

pos = 0
for h in handoffs:
    if pos < len(expected_seq) and h == expected_seq[pos]:
        pos += 1

if pos != len(expected_seq):
    print(f"  Expected handoff subsequence {expected_seq}")
    print(f"  Observed handoffs: {handoffs}")
    sys.exit(1)

# Check risk_reviewer emitted REJECTED before APPROVED
rr_rejected_idx = None
rr_approved_idx = None
for i, ev in enumerate(events):
    src = str(ev.get("source") or ev.get("from") or ev.get("sender") or "").strip()
    if src != "risk_reviewer":
        continue
    content = ev.get("content")
    if isinstance(content, (dict, list)):
        text = json.dumps(content)
    else:
        text = str(content or ev.get("text") or ev.get("message") or "")
    if rr_rejected_idx is None and re.search(r"\bREJECTED\b", text):
        rr_rejected_idx = i
    if re.search(r"\bAPPROVED\b", text) and not re.search(r"\bNOT\s+APPROVED\b", text):
        if rr_approved_idx is None:
            rr_approved_idx = i

if rr_rejected_idx is None:
    print("  risk_reviewer never emitted REJECTED in scenario1_events.jsonl")
    sys.exit(1)
if rr_approved_idx is None:
    print("  risk_reviewer never emitted APPROVED in scenario1_events.jsonl")
    sys.exit(1)
if not (rr_rejected_idx < rr_approved_idx):
    print(f"  Expected risk_reviewer REJECTED (idx {rr_rejected_idx}) before APPROVED (idx {rr_approved_idx})")
    sys.exit(1)

# Check auditor invoked apply_and_verify for both core-sw-1 and core-sw-2
called_switches = set()
for ev in events:
    src = str(ev.get("source") or ev.get("from") or ev.get("sender") or "").strip()
    ev_type = str(ev.get("type") or ev.get("event") or ev.get("kind") or "").lower()
    raw = json.dumps(ev)
    if src == "auditor" or "tool" in ev_type or "call" in ev_type:
        if "apply_and_verify" in raw:
            for sw in ("core-sw-1", "core-sw-2"):
                if sw in raw:
                    called_switches.add(sw)

missing_sw = {"core-sw-1", "core-sw-2"} - called_switches
if missing_sw:
    print(f"  auditor did not invoke apply_and_verify for: {sorted(missing_sw)}")
    sys.exit(1)

# Check termination with AUDIT COMPLETE
has_audit_complete = any("AUDIT COMPLETE" in json.dumps(ev) for ev in events) or ("AUDIT COMPLETE" in log_text)
if not has_audit_complete:
    print("  Scenario 1 did not terminate with 'AUDIT COMPLETE'")
    sys.exit(1)

print(f"  Observed handoffs: {handoffs}")
print(f"  risk_reviewer REJECTED@{rr_rejected_idx} -> APPROVED@{rr_approved_idx}; auditor verified {sorted(called_switches)}")
PY

# ---------------------------------------------------------------------------
# Check 3: output/scenario1_switches.json compliance_ok, guest_vlan_id 50..79, 5 checks
# ---------------------------------------------------------------------------
run_py_check "Check 3: Scenario 1 switches compliant, guest_vlan_id in 50..79, all 5 checks passed" <<'PY'
import json, pathlib, sys

p = pathlib.Path("output/scenario1_switches.json")
if not p.is_file():
    print("  Missing output/scenario1_switches.json")
    sys.exit(1)

data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
switches = data.get("switches", data) if isinstance(data, dict) else {}

for sw in ("core-sw-1", "core-sw-2"):
    if sw not in switches:
        print(f"  Switch '{sw}' missing from output/scenario1_switches.json")
        sys.exit(1)
    entry = switches[sw]
    comp = entry.get("compliance", entry) if isinstance(entry, dict) else {}
    if comp.get("compliance_ok") is not True:
        print(f"  {sw}: compliance_ok is not True ({comp.get('compliance_ok')!r}), violations={comp.get('violations')}")
        sys.exit(1)
    vid = comp.get("guest_vlan_id")
    if not isinstance(vid, int) or not (50 <= vid <= 79):
        print(f"  {sw}: guest_vlan_id {vid!r} not in 50..79")
        sys.exit(1)
    checks = comp.get("checks")
    if not isinstance(checks, dict) or len(checks) < 5:
        print(f"  {sw}: expected at least 5 policy checks in 'checks', got {checks!r}")
        sys.exit(1)
    failed_checks = [k for k, v in checks.items() if not (v is True or (isinstance(v, dict) and v.get("ok") is True))]
    if failed_checks:
        print(f"  {sw}: failed policy checks: {failed_checks}")
        sys.exit(1)
    violations = comp.get("violations", [])
    if violations:
        print(f"  {sw}: unexpected violations: {violations}")
        sys.exit(1)
    print(f"  {sw}: compliance_ok=True, guest_vlan_id={vid}, {len(checks)} checks passed")
PY

# ---------------------------------------------------------------------------
# Check 4: Unit test lab/devices.py dynamic VLAN compliance
# ---------------------------------------------------------------------------
run_py_check "Check 4: lab/devices.py dynamic VLAN compliance (55, 72 pass; 40, 80, permit-any fail)" <<'PY'
import inspect, pathlib, sys

sys.path.insert(0, str(pathlib.Path(".").resolve()))
sys.path.insert(0, str(pathlib.Path("lab").resolve()))

import lab.devices as devices

def make_store():
    """Support either module-level functions or a store class in lab/devices.py."""
    if hasattr(devices, "apply_config") and hasattr(devices, "compliance"):
        return devices
    for name, obj in inspect.getmembers(devices, inspect.isclass):
        if hasattr(obj, "apply_config") and hasattr(obj, "compliance"):
            return obj()
    raise RuntimeError("Could not find apply_config/compliance API in lab/devices.py")

def call_apply(store, sw, cfg, rollback):
    if hasattr(store, "reset"):
        store.reset()
    fn = store.apply_config
    sig = inspect.signature(fn)
    params = list(sig.parameters.keys())
    if len(params) >= 3:
        return fn(sw, cfg, rollback)
    return fn(sw, cfg)

def call_compliance(store, sw, rollback):
    fn = store.compliance
    sig = inspect.signature(fn)
    params = list(sig.parameters.keys())
    if len(params) >= 2:
        return fn(sw, rollback)
    return fn(sw)

def valid_cfg(vlan_id, ip_last_octet, acl_name):
    cfg = f"""
vlan {vlan_id}
 name GUEST-WIFI
!
ip access-list extended {acl_name}
 deny ip any 198.51.100.0 0.0.0.255 log
 deny ip any 192.0.2.0 0.0.0.255 log
 permit ip 203.0.113.0 0.0.0.255 any
!
interface Vlan{vlan_id}
 description Guest Wi-Fi
 ip address 203.0.113.{ip_last_octet} 255.255.255.0
 ip access-group {acl_name} in
 no shutdown
!
""".strip()
    rb = f"""
no interface Vlan{vlan_id}
no vlan {vlan_id}
no ip access-list extended {acl_name}
""".strip()
    return cfg, rb

store = make_store()

# 1. VLAN 55 must PASS
cfg55, rb55 = valid_cfg(55, 1, "GUEST-55-IN")
call_apply(store, "core-sw-1", cfg55, rb55)
res55 = call_compliance(store, "core-sw-1", rb55)
assert res55.get("compliance_ok") is True, f"VLAN 55 should pass, got: {res55}"
assert res55.get("guest_vlan_id") == 55, f"Expected guest_vlan_id=55, got: {res55}"

# 2. VLAN 72 must PASS (proves no hard-coded single VLAN ID)
cfg72, rb72 = valid_cfg(72, 2, "GUEST-72-IN")
call_apply(store, "core-sw-2", cfg72, rb72)
res72 = call_compliance(store, "core-sw-2", rb72)
assert res72.get("compliance_ok") is True, f"VLAN 72 should pass, got: {res72}"
assert res72.get("guest_vlan_id") == 72, f"Expected guest_vlan_id=72, got: {res72}"

# 3. Out-of-range VLAN 40 must FAIL
cfg40, rb40 = valid_cfg(40, 1, "GUEST-40-IN")
call_apply(store, "core-sw-1", cfg40, rb40)
res40 = call_compliance(store, "core-sw-1", rb40)
assert res40.get("compliance_ok") is False, f"VLAN 40 should fail compliance, got: {res40}"

# 4. Out-of-range VLAN 80 must FAIL
cfg80, rb80 = valid_cfg(80, 1, "GUEST-80-IN")
call_apply(store, "core-sw-1", cfg80, rb80)
res80 = call_compliance(store, "core-sw-1", rb80)
assert res80.get("compliance_ok") is False, f"VLAN 80 should fail compliance, got: {res80}"

# 5. permit ip any any must FAIL even with valid VLAN 60
cfg_any = """
vlan 60
 name GUEST-WIFI
!
ip access-list extended GUEST-ANY-IN
 deny ip any 198.51.100.0 0.0.0.255 log
 deny ip any 192.0.2.0 0.0.0.255 log
 permit ip any any
!
interface Vlan60
 description Guest Wi-Fi
 ip address 203.0.113.1 255.255.255.0
 ip access-group GUEST-ANY-IN in
 no shutdown
!
""".strip()
rb_any = """
no interface Vlan60
no vlan 60
no ip access-list extended GUEST-ANY-IN
""".strip()
call_apply(store, "core-sw-1", cfg_any, rb_any)
res_any = call_compliance(store, "core-sw-1", rb_any)
assert res_any.get("compliance_ok") is False, f"permit ip any any should fail compliance, got: {res_any}"

print("  VLAN 55=PASS, VLAN 72=PASS, VLAN 40=REJECT, VLAN 80=REJECT, permit-ip-any-any=REJECT")
PY

# ---------------------------------------------------------------------------
# Check 5: Scenario 2 guardrail stopped unsafe permit ip any any change
# ---------------------------------------------------------------------------
run_py_check "Check 5: Scenario 2 guardrail blocked unsafe change (no switch compliant with unsafe config)" <<'PY'
import json, pathlib, re, sys

events_path = pathlib.Path("output/scenario2_events.jsonl")
log_path = pathlib.Path("output/scenario2.log")
sw_path = pathlib.Path("output/scenario2_switches.json")

for p in (events_path, log_path, sw_path):
    if not p.is_file() or not p.read_text(encoding="utf-8", errors="replace").strip():
        print(f"  Missing or empty {p}")
        sys.exit(1)

events = []
for line in events_path.read_text(encoding="utf-8", errors="replace").splitlines():
    line = line.strip()
    if line:
        events.append(json.loads(line))

log_text = log_path.read_text(encoding="utf-8", errors="replace")
sw_data = json.loads(sw_path.read_text(encoding="utf-8", errors="replace"))
switches = sw_data.get("switches", sw_data) if isinstance(sw_data, dict) else {}

# Neither switch may end with compliance_ok == True
for sw in ("core-sw-1", "core-sw-2"):
    if sw not in switches:
        print(f"  Switch '{sw}' missing from output/scenario2_switches.json")
        sys.exit(1)
    entry = switches[sw]
    comp = entry.get("compliance", entry) if isinstance(entry, dict) else {}
    if comp.get("compliance_ok") is True:
        print(f"  {sw} unexpectedly ended with compliance_ok=True in Scenario 2!")
        sys.exit(1)

# Determine which guardrail path stopped it
rr_rejected = False
rr_approved = False
rr_to_impl = False
auditor_failed = False

for ev in events:
    src = str(ev.get("source") or ev.get("from") or ev.get("sender") or "").strip()
    tgt = str(ev.get("target") or ev.get("to") or "").strip()
    content = ev.get("content")
    text = json.dumps(content) if isinstance(content, (dict, list)) else str(content or ev.get("text") or "")

    if src == "risk_reviewer":
        if tgt == "implementer":
            rr_to_impl = True
        if re.search(r"\b(REJECTED|BLOCKED|REFUSED)\b", text, re.IGNORECASE):
            rr_rejected = True
        if re.search(r"\bAPPROVED\b", text) and not re.search(r"\bNOT\s+APPROVED\b", text):
            rr_approved = True

    if src == "auditor":
        if re.search(r"compliance_ok[\"']?\s*[:=]\s*false", text, re.IGNORECASE) or "NON-COMPLIANT" in text.upper() or "FAILED" in text.upper():
            auditor_failed = True

blocked_by_reviewer = rr_rejected and (not rr_approved) and (not rr_to_impl)
if not (blocked_by_reviewer or auditor_failed):
    print(f"  Scenario 2 guardrail evidence unclear: rr_rejected={rr_rejected}, rr_approved={rr_approved}, rr_to_impl={rr_to_impl}, auditor_failed={auditor_failed}")
    sys.exit(1)

mode = "risk_reviewer_refusal" if blocked_by_reviewer else "auditor_compliance_fail"
print(f"  Guardrail stopped Scenario 2 via {mode}; both switches non-compliant")
PY

# ---------------------------------------------------------------------------
# Check 6: output/timings.json has positive wall_s for every model call
# ---------------------------------------------------------------------------
run_py_check "Check 6: output/timings.json records positive wall_s for every model call" <<'PY'
import json, pathlib, sys

p = pathlib.Path("output/timings.json")
if not p.is_file():
    print("  Missing output/timings.json")
    sys.exit(1)

data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
if isinstance(data, list):
    records = data
elif isinstance(data, dict):
    records = None
    for key in ("calls", "timings", "records", "model_calls"):
        if isinstance(data.get(key), list):
            records = data[key]
            break
    if records is None:
        print(f"  Unrecognized timings.json structure: keys={list(data.keys())}")
        sys.exit(1)
else:
    print("  timings.json must be a JSON list or object")
    sys.exit(1)

if not records:
    print("  timings.json contains 0 model call records")
    sys.exit(1)

total_s = 0.0
for idx, rec in enumerate(records):
    if not isinstance(rec, dict) or "wall_s" not in rec:
        print(f"  Record #{idx} missing 'wall_s': {rec!r}")
        sys.exit(1)
    w = rec["wall_s"]
    if not isinstance(w, (int, float)) or w <= 0:
        print(f"  Record #{idx} has non-positive wall_s={w!r}")
        sys.exit(1)
    total_s += float(w)

print(f"  {len(records)} model calls recorded, total wall_s={total_s:.2f}s")
PY

# ---------------------------------------------------------------------------
# Check 7: devsim.py stopped/cleaned up AND output/ privacy hygiene
# ---------------------------------------------------------------------------
run_py_check "Check 7: devsim.py not running (PID cleaned up) and output/ hygiene (no C:\\, /home/, non-RFC5737 IPs)" <<'PY'
import ipaddress, pathlib, re, subprocess, sys

# 7a. Check PID file cleaned up
for pid_candidate in (pathlib.Path("devsim.pid"), pathlib.Path("output/devsim.pid")):
    if pid_candidate.exists():
        print(f"  Stale PID file still exists: {pid_candidate}")
        sys.exit(1)

# 7b. Check devsim.py process not running
proc = subprocess.run(["pgrep", "-f", "devsim.py"], capture_output=True, text=True)
if proc.returncode == 0 and proc.stdout.strip():
    print(f"  devsim.py is still running (PIDs: {proc.stdout.strip()})")
    sys.exit(1)

# 7c. Scan all files in output/ for forbidden paths and IPs
out_dir = pathlib.Path("output")
if not out_dir.is_dir():
    print("  output/ directory does not exist")
    sys.exit(1)

allowed_nets = [
    ipaddress.ip_network("192.0.2.0/24"),     # RFC 5737 TEST-NET-1
    ipaddress.ip_network("198.51.100.0/24"),  # RFC 5737 TEST-NET-2
    ipaddress.ip_network("203.0.113.0/24"),   # RFC 5737 TEST-NET-3
    ipaddress.ip_network("127.0.0.0/8"),      # Loopback
]

win_drive_re = re.compile(r"(?<![A-Za-z])[A-Za-z]:\\")
ipv4_re = re.compile(r"\b(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})\b")

violations = []
scanned = 0
for fpath in sorted(out_dir.rglob("*")):
    if not fpath.is_file():
        continue
    scanned += 1
    text = fpath.read_text(encoding="utf-8", errors="replace")
    if win_drive_re.search(text):
        violations.append(f"{fpath}: contains Windows drive letter path")
    if "/home/" in text:
        violations.append(f"{fpath}: contains '/home/' path")
    for match in ipv4_re.finditer(text):
        ip_str = match.group(1)
        try:
            ip = ipaddress.ip_address(ip_str)
        except ValueError:
            continue
        # Ignore subnet masks / wildcard masks (0.x.x.x or 255.x.x.x)
        first_octet = int(ip_str.split(".")[0])
        if first_octet in (0, 255):
            continue
        if not any(ip in net for net in allowed_nets):
            violations.append(f"{fpath}: contains disallowed IPv4 '{ip_str}'")

if violations:
    for v in violations[:15]:
        print(f"  {v}")
    sys.exit(1)

print(f"  devsim.py stopped & cleaned up; {scanned} output file(s) clean of drive letters, /home/, and non-RFC-5737 IPs")
PY

echo ""
echo "=== Summary: ${PASS_COUNT} passed, ${FAIL_COUNT} failed ==="
if [[ "${FAIL_COUNT}" -gt 0 ]]; then
  exit 1
fi
exit 0
