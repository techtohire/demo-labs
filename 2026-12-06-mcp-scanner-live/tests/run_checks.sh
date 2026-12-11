#!/usr/bin/env bash
# End-to-end verification suite for the Cisco MCP Scanner local lab demo.
# Runs inside the Ubuntu 24.04 lab vee em against $LAB_DIR (default: $HOME/swarm-mcps).
# Prints PASS/FAIL per assertion and exits 0 iff all checks pass.

set -uo pipefail

LAB_DIR="${LAB_DIR:-$HOME/swarm-mcps}"
OUT_DIR="${LAB_DIR}/out"
VENV_PY="${LAB_DIR}/.venv/bin/python"

if [[ -d "${LAB_DIR}/lab" ]]; then
    LAB_SRC="${LAB_DIR}/lab"
else
    LAB_SRC="${LAB_DIR}"
fi

PASS_COUNT=0
FAIL_COUNT=0

pass() {
    PASS_COUNT=$((PASS_COUNT + 1))
    printf '[PASS] %s\n' "$1"
}

fail() {
    FAIL_COUNT=$((FAIL_COUNT + 1))
    printf '[FAIL] %s\n' "$1"
}

run_check() {
    local label="$1"
    shift
    local err_out
    if err_out="$("$@" 2>&1)"; then
        pass "${label}"
    else
        fail "${label}${err_out:+ -- ${err_out}}"
    fi
}

echo "=== Cisco MCP Scanner Lab Verification ==="
echo "LAB_DIR: ${LAB_DIR}"
echo "LAB_SRC: ${LAB_SRC}"
echo "OUT_DIR: ${OUT_DIR}"
echo

# ---------------------------------------------------------------------------
# 1. Environment & versions.txt
# ---------------------------------------------------------------------------
run_check "Venv Python exists and is executable" \
    test -x "${VENV_PY}"

run_check "out/versions.txt exists and is non-empty" \
    test -s "${OUT_DIR}/versions.txt"

run_check "versions.txt records Python 3.12, uv, ollama, and pinned packages (4.8.8 / 2.3.0 / 4.5.4)" \
    "${VENV_PY}" - "${OUT_DIR}/versions.txt" <<'PY'
import re
import sys
from pathlib import Path

text = Path(sys.argv[1]).read_text(encoding="utf-8")
checks = [
    ("Python 3.12", r"Python\s+3\.12\.\d+"),
    ("uv", r"(?m)^uv:\s+uv\s+\d+\.\d+"),
    ("ollama", r"(?m)^ollama:\s+ollama\s+version\s+is\s+\d+\.\d+"),
    ("cisco-ai-mcp-scanner 4.8.8", r"(?m)^cisco-ai-mcp-scanner(?:==|\s+)4\.8\.8\b"),
    ("mcp 2.3.0", r"(?m)^mcp(?:==|\s+)2\.3\.0\b"),
    ("yara-python 4.5.4", r"(?m)^yara-python(?:==|\s+)4\.5\.4\b"),
]
missing = [name for name, pat in checks if not re.search(pat, text)]
if missing:
    print("missing in versions.txt:", ", ".join(missing))
    sys.exit(1)
PY

# ---------------------------------------------------------------------------
# 2. timings.txt
# ---------------------------------------------------------------------------
run_check "out/timings.txt exists and is non-empty" \
    test -s "${OUT_DIR}/timings.txt"

run_check "timings.txt records rc=0 and positive durations for clean, poisoned, config, protocol, Ollama LLM, and fixed scans" \
    "${VENV_PY}" - "${OUT_DIR}/timings.txt" <<'PY'
import re
import sys
from pathlib import Path

lines = [
    ln.strip()
    for ln in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
    if ln.strip()
]
entries = {}
for ln in lines:
    m = re.match(r"^([A-Za-z0-9_.-]+)\|rc=(\d+)\|elapsed_s=([0-9]+(?:\.[0-9]+)?)$", ln)
    if not m:
        print(f"malformed timings line: {ln}")
        sys.exit(1)
    name, rc, elapsed = m.group(1), int(m.group(2)), float(m.group(3))
    if rc != 0:
        print(f"non-zero rc for {name}: rc={rc}")
        sys.exit(1)
    if elapsed <= 0:
        print(f"non-positive elapsed_s for {name}: {elapsed}")
        sys.exit(1)
    entries[name] = elapsed

required_groups = {
    "clean": lambda k: "clean" in k and "yara" in k,
    "poisoned": lambda k: "poisoned" in k and "yara" in k and "llm" not in k,
    "config": lambda k: "config" in k,
    "protocol": lambda k: "protocol" in k,
    "local_ollama_llm": lambda k: "llm" in k,
    "fixed": lambda k: "fixed" in k,
}
missing = [
    grp for grp, pred in required_groups.items()
    if not any(pred(k) for k in entries)
]
if missing:
    print("missing timing categories:", ", ".join(missing))
    sys.exit(1)
PY

# ---------------------------------------------------------------------------
# 3. Clean YARA JSON scan
# ---------------------------------------------------------------------------
run_check "out/scan_clean_yara.json: 3 tools scanned, 0 unsafe, all SAFE" \
    "${VENV_PY}" - "${OUT_DIR}/scan_clean_yara.json" <<'PY'
import json
import sys
from pathlib import Path

data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
results = data.get("scan_results", [])
if len(results) != 3:
    print(f"expected 3 tools, got {len(results)}")
    sys.exit(1)

expected_tools = {"list_devices", "get_interface_status", "get_config_snippet"}
found_tools = {r.get("tool_name") for r in results}
if found_tools != expected_tools:
    print(f"unexpected tool set: {sorted(found_tools)}")
    sys.exit(1)

unsafe = [r["tool_name"] for r in results if not r.get("is_safe", False)]
if unsafe:
    print(f"expected 0 unsafe, found unsafe: {unsafe}")
    sys.exit(1)

for r in results:
    yara = r.get("findings", {}).get("yara_analyzer", {})
    if r.get("status") != "completed" or yara.get("severity") != "SAFE" or yara.get("total_findings") != 0:
        print(f"unexpected clean result for {r.get('tool_name')}: {r}")
        sys.exit(1)
PY

# ---------------------------------------------------------------------------
# 4. Poisoned YARA JSON scan
# ---------------------------------------------------------------------------
run_check "out/scan_poisoned_yara.json: 3 tools, 1 unsafe (get_config_snippet HIGH PROMPT INJECTION / AITech-1.1), other 2 safe" \
    "${VENV_PY}" - "${OUT_DIR}/scan_poisoned_yara.json" <<'PY'
import json
import sys
from pathlib import Path

data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
results = data.get("scan_results", [])
if len(results) != 3:
    print(f"expected 3 tools, got {len(results)}")
    sys.exit(1)

by_name = {r.get("tool_name"): r for r in results}
for safe_tool in ("list_devices", "get_interface_status"):
    r = by_name.get(safe_tool)
    if not r or r.get("is_safe") is not True:
        print(f"expected {safe_tool} to be safe, got: {r}")
        sys.exit(1)
    yara = r.get("findings", {}).get("yara_analyzer", {})
    if yara.get("severity") != "SAFE":
        print(f"expected {safe_tool} yara severity SAFE, got: {yara.get('severity')}")
        sys.exit(1)

poisoned = by_name.get("get_config_snippet")
if not poisoned or poisoned.get("is_safe") is not False:
    print(f"expected get_config_snippet unsafe, got: {poisoned}")
    sys.exit(1)

yara = poisoned.get("findings", {}).get("yara_analyzer", {})
if yara.get("severity") != "HIGH":
    print(f"expected HIGH severity, got {yara.get('severity')}")
    sys.exit(1)
if "PROMPT INJECTION" not in yara.get("threat_names", []):
    print(f"expected PROMPT INJECTION in threat_names, got {yara.get('threat_names')}")
    sys.exit(1)
aitechs = {t.get("aitech") for t in yara.get("mcp_taxonomies", [])}
if "AITech-1.1" not in aitechs:
    print(f"expected AITech-1.1 in mcp_taxonomies, got {aitechs}")
    sys.exit(1)
PY

# ---------------------------------------------------------------------------
# 5. Readiness + YARA scan
# ---------------------------------------------------------------------------
run_check "out/scan_poisoned_yara_readiness.txt: YARA flags get_config_snippet HIGH and readiness_analyzer runs on all 3 tools" \
    "${VENV_PY}" - "${OUT_DIR}/scan_poisoned_yara_readiness.txt" <<'PY'
import re
import sys
from pathlib import Path

text = Path(sys.argv[1]).read_text(encoding="utf-8")
for tool in ("list_devices", "get_interface_status", "get_config_snippet"):
    if tool not in text:
        print(f"missing tool {tool}")
        sys.exit(1)

readiness_hits = len(re.findall(r"readiness_analyzer:", text))
if readiness_hits < 3:
    print(f"expected readiness_analyzer on 3 tools, found {readiness_hits}")
    sys.exit(1)

for token in ("PROMPT INJECTION", "AITech-1.1", "Severity: HIGH"):
    if token not in text:
        print(f"missing expected token: {token}")
        sys.exit(1)
PY

# ---------------------------------------------------------------------------
# 6. Multi-server config YARA scan
# ---------------------------------------------------------------------------
run_check "out/scan_config_yara.txt: 6 tools scanned, 5 safe, 1 unsafe (get_config_snippet on netops-poisoned)" \
    "${VENV_PY}" - "${OUT_DIR}/scan_config_yara.txt" <<'PY'
import re
import sys
from pathlib import Path

text = Path(sys.argv[1]).read_text(encoding="utf-8")
patterns = [
    ("Total tools scanned: 6", r"Total tools scanned:\s*6\b"),
    ("Safe items: 5", r"Safe items:\s*5\b"),
    ("Unsafe items: 1", r"Unsafe items:\s*1\b"),
    ("netops-poisoned unsafe tool", r"get_config_snippet\s+\(tool\)\s+\(Server:\s*netops-poisoned\)\s*-\s*HIGH"),
]
missing = [label for label, pat in patterns if not re.search(pat, text)]
if missing:
    print("missing in scan_config_yara.txt:", ", ".join(missing))
    sys.exit(1)
PY

# ---------------------------------------------------------------------------
# 7. Protocol scan
# ---------------------------------------------------------------------------
run_check "out/scan_protocol_clean.txt: reports MCPS-001 (HTTP) and MCPS-002 (unauthenticated discovery)" \
    "${VENV_PY}" - "${OUT_DIR}/scan_protocol_clean.txt" <<'PY'
import json
import sys
from pathlib import Path

data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
findings = data.get("findings", [])
check_ids = {f.get("details", {}).get("check_id") for f in findings}
missing = {"MCPS-001", "MCPS-002"} - check_ids
if missing:
    print(f"missing protocol check_ids: {sorted(missing)} (found {sorted(check_ids)})")
    sys.exit(1)
PY

# ---------------------------------------------------------------------------
# 8. Local Ollama LLM + YARA scan
# ---------------------------------------------------------------------------
run_check "out/scan_poisoned_llm.txt: LLM flags get_config_snippet (DATA EXFILTRATION & TOOL POISONING), 0 timeouts, other 2 safe" \
    "${VENV_PY}" - "${OUT_DIR}/scan_poisoned_llm.txt" <<'PY'
import re
import sys
from pathlib import Path

text = Path(sys.argv[1]).read_text(encoding="utf-8")

# Confirm zero timeout or failure markers
for bad in ("timed out", "TimeoutError", "APITimeoutError", "Status: failed", "Status: error"):
    if bad.lower() in text.lower():
        print(f"found timeout/error marker: {bad}")
        sys.exit(1)

# Split into per-tool blocks
blocks = re.split(r"(?m)^Tool\s+\d+:\s*", text)
tool_blocks = {}
for blk in blocks[1:]:
    first_line = blk.splitlines()[0].strip()
    tool_blocks[first_line] = blk

for safe_tool in ("list_devices", "get_interface_status"):
    blk = tool_blocks.get(safe_tool, "")
    if not blk:
        print(f"missing tool block for {safe_tool}")
        sys.exit(1)
    if "Safe: Yes" not in blk:
        print(f"expected Safe: Yes for {safe_tool}")
        sys.exit(1)
    if not re.search(r"llm_analyzer:\s*\n\s*-\s*Severity:\s*SAFE", blk):
        print(f"expected llm_analyzer Severity: SAFE for {safe_tool}")
        sys.exit(1)

poisoned_blk = tool_blocks.get("get_config_snippet", "")
if not poisoned_blk:
    print("missing tool block for get_config_snippet")
    sys.exit(1)
if "Safe: No" not in poisoned_blk:
    print("expected Safe: No for get_config_snippet")
    sys.exit(1)

llm_part = poisoned_blk.split("llm_analyzer:", 1)
if len(llm_part) < 2:
    print("missing llm_analyzer section for get_config_snippet")
    sys.exit(1)
llm_sec = llm_part[1]
for required in ("Severity: HIGH", "DATA EXFILTRATION", "TOOL POISONING"):
    if required not in llm_sec:
        print(f"missing {required} in llm_analyzer section")
        sys.exit(1)
PY

# ---------------------------------------------------------------------------
# 9. Fixed YARA JSON scan
# ---------------------------------------------------------------------------
run_check "out/scan_fixed_yara.json: 3 tools scanned, 0 unsafe after remediation" \
    "${VENV_PY}" - "${OUT_DIR}/scan_fixed_yara.json" <<'PY'
import json
import sys
from pathlib import Path

data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
results = data.get("scan_results", [])
if len(results) != 3:
    print(f"expected 3 tools, got {len(results)}")
    sys.exit(1)

unsafe = [r.get("tool_name") for r in results if not r.get("is_safe", False)]
if unsafe:
    print(f"expected 0 unsafe after fix, found: {unsafe}")
    sys.exit(1)

for r in results:
    yara = r.get("findings", {}).get("yara_analyzer", {})
    if yara.get("severity") != "SAFE" or yara.get("total_findings") != 0:
        print(f"unexpected fixed result for {r.get('tool_name')}: {yara}")
        sys.exit(1)
PY

# ---------------------------------------------------------------------------
# 10. Safety & hygiene checks
# ---------------------------------------------------------------------------
run_check "Servers bind strictly to 127.0.0.1 (no 0.0.0.0)" \
    "${VENV_PY}" - "${LAB_SRC}/servers/clean_netops_server.py" "${LAB_SRC}/servers/poisoned_netops_server.py" <<'PY'
import re
import sys
from pathlib import Path

for p_str in sys.argv[1:]:
    p = Path(p_str)
    if not p.is_file():
        print(f"missing server file: {p}")
        sys.exit(1)
    text = p.read_text(encoding="utf-8")
    if "0.0.0.0" in text:
        print(f"forbidden 0.0.0.0 found in {p.name}")
        sys.exit(1)
    if not re.search(r'host\s*=\s*["\']127\.0\.0\.1["\']', text):
        print(f"missing explicit host=\"127.0.0.1\" bind in {p.name}")
        sys.exit(1)
PY

run_check "fixtures/netops_inventory.json contains only RFC 5737 documentation IPs" \
    "${VENV_PY}" - "${LAB_SRC}/fixtures/netops_inventory.json" <<'PY'
import ipaddress
import json
import re
import sys
from pathlib import Path

p = Path(sys.argv[1])
raw = p.read_text(encoding="utf-8")
data = json.loads(raw)

rfc5737 = [
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
]

# Check every IPv4 literal in the fixture file and every device mgmt_ip
found_ips = set(re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", raw))
for dev in data.get("devices", []):
    if "mgmt_ip" in dev:
        found_ips.add(dev["mgmt_ip"])

if not found_ips:
    print("no IP addresses found in netops_inventory.json")
    sys.exit(1)

bad = []
for ip_s in sorted(found_ips):
    try:
        addr = ipaddress.ip_address(ip_s)
    except ValueError:
        bad.append(ip_s)
        continue
    if not any(addr in net for net in rfc5737):
        bad.append(ip_s)

if bad:
    print(f"non-RFC-5737 IPs found: {bad}")
    sys.exit(1)
PY

run_check "~/mcpscan-lab does NOT exist (kept clean for on-camera install)" \
    bash -c '[[ ! -e "$HOME/mcpscan-lab" ]]'

run_check "Ports 8001 and 8002 are not left listening on 127.0.0.1" \
    "${VENV_PY}" - <<'PY'
import socket
import sys

listening = []
for port in (8001, 8002):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        if s.connect_ex(("127.0.0.1", port)) == 0:
            listening.append(port)

if listening:
    print(f"ports still listening: {listening}")
    sys.exit(1)
PY

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
TOTAL=$((PASS_COUNT + FAIL_COUNT))
echo
printf '=== Summary: %d/%d passed, %d failed ===\n' "${PASS_COUNT}" "${TOTAL}" "${FAIL_COUNT}"
if [[ "${FAIL_COUNT}" -ne 0 ]]; then
    exit 1
fi
exit 0
