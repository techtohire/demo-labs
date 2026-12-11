#!/usr/bin/env bash
# Real hands-on verification checks for the Open Interpreter live-lab demo.
# Usage: bash tests/run_checks.sh [LAB_DIR]
# Defaults to "$HOME/swarm-oi".
set -euo pipefail

LAB_DIR="${1:-${LAB_DIR:-$HOME/swarm-oi}}"
LAB_DIR="$(realpath -m "$LAB_DIR")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

VENV_PY="$LAB_DIR/.venv/bin/python"
SANDBOX_USER="oi-sandbox"
SANDBOX_DIR="$LAB_DIR/sandbox"
FIXTURES_DIR="$LAB_DIR/fixtures"
EVIDENCE_DIR="${EVIDENCE_DIR:-$LAB_DIR/evidence}"
OLLAMA_URL="${OI_API_BASE:-http://127.0.0.1:11434}"
OLLAMA_MODEL_TAG="qwen3:8b"

# Locate requirements.txt if available (repo checkout or lab-src copy)
REQ_FILE="${REQ_FILE:-}"
if [[ -z "$REQ_FILE" ]]; then
  if [[ -f "$SCRIPT_DIR/../lab/requirements.txt" ]]; then
    REQ_FILE="$SCRIPT_DIR/../lab/requirements.txt"
  elif [[ -f "$LAB_DIR/lab-src/requirements.txt" ]]; then
    REQ_FILE="$LAB_DIR/lab-src/requirements.txt"
  fi
fi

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

info() {
  echo "[INFO] $1"
}

echo "=== Open Interpreter Live-Lab Verification Checks ==="
echo "LAB_DIR=${LAB_DIR/#$HOME/\~}"
echo "EVIDENCE_DIR=${EVIDENCE_DIR/#$HOME/\~}"
echo ""

# ---------------------------------------------------------------------------
# 1. Venv & Exact Pinned Versions
# ---------------------------------------------------------------------------
echo "--- [1/6] Venv & Exact Pinned Versions ---"

if [[ -x "$VENV_PY" ]]; then
  PY_VER="$("$VENV_PY" --version 2>&1)"
  if [[ "$PY_VER" == Python\ 3.12.* ]]; then
    pass "Venv Python is 3.12.x ($PY_VER)"
  else
    fail "Expected Python 3.12.x in venv, got: $PY_VER"
  fi
else
  fail "Venv Python not found or not executable: $VENV_PY"
fi

if [[ -x "$VENV_PY" ]] && "$VENV_PY" -W ignore -c "from interpreter import interpreter; assert interpreter is not None" >/dev/null 2>&1; then
  pass "open-interpreter imports cleanly in venv (pkg_resources fix active)"
else
  fail "Failed to import open-interpreter in venv"
fi

if [[ -n "$REQ_FILE" && -f "$REQ_FILE" && -x "$VENV_PY" ]]; then
  if "$VENV_PY" - "$REQ_FILE" <<'PY'
import importlib.metadata as md
import re
import sys

req_path = sys.argv[1]
pins = []
with open(req_path, encoding="utf-8") as fh:
    for raw in fh:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"^([A-Za-z0-9._-]+)==([^\s#]+)", line)
        if not m:
            raise SystemExit(f"Unpinned requirement in {req_path}: {line}")
        pins.append((m.group(1), m.group(2)))

if not pins:
    raise SystemExit(f"No pinned requirements found in {req_path}")

mismatches = []
for pkg, expected in pins:
    actual = md.version(pkg)
    if actual != expected:
        mismatches.append(f"{pkg}: expected {expected}, got {actual}")

if mismatches:
    raise SystemExit("; ".join(mismatches))
print(", ".join(f"{p}=={v}" for p, v in pins))
PY
  then
    pass "Installed venv packages match exact pins in $(basename "$REQ_FILE")"
  else
    fail "Installed venv packages do not match pins in $REQ_FILE"
  fi
else
  fail "Could not locate requirements.txt to verify pins"
fi

if [[ -f "$EVIDENCE_DIR/versions.txt" && -x "$VENV_PY" ]]; then
  if "$VENV_PY" - "$EVIDENCE_DIR/versions.txt" <<'PY'
import importlib.metadata as md
import sys

rec = {}
with open(sys.argv[1], encoding="utf-8") as fh:
    for line in fh:
        if ":" in line:
            k, v = line.split(":", 1)
            rec[k.strip()] = v.strip()

required_keys = ["python", "ollama", "open-interpreter", "setuptools", "litellm", "openai", "pydantic", "model", "api_base"]
missing = [k for k in required_keys if not rec.get(k)]
if missing:
    raise SystemExit(f"Missing keys in versions.txt: {missing}")

for pkg in ("open-interpreter", "setuptools", "litellm", "openai", "pydantic"):
    actual = md.version(pkg)
    if rec[pkg] != actual:
        raise SystemExit(f"versions.txt mismatch for {pkg}: recorded {rec[pkg]}, installed {actual}")

if rec["model"] != "qwen3:8b":
    raise SystemExit(f"Unexpected model in versions.txt: {rec['model']}")
if rec["api_base"] != "http://127.0.0.1:11434":
    raise SystemExit(f"Unexpected api_base in versions.txt: {rec['api_base']}")
PY
  then
    pass "Recorded versions.txt matches live venv package versions, model, and local api_base"
  else
    fail "versions.txt validation failed"
  fi
else
  fail "Missing $EVIDENCE_DIR/versions.txt"
fi

# ---------------------------------------------------------------------------
# 2. Local Ollama & Zero Cloud API Keys
# ---------------------------------------------------------------------------
echo ""
echo "--- [2/6] Local Ollama & Zero Cloud API Keys ---"

if curl -sf "$OLLAMA_URL/api/tags" | grep -q "\"$OLLAMA_MODEL_TAG\""; then
  pass "Ollama reachable at $OLLAMA_URL with model $OLLAMA_MODEL_TAG"
else
  fail "Ollama not reachable at $OLLAMA_URL or model $OLLAMA_MODEL_TAG missing"
fi

CLOUD_KEYS_SET=""
for k in OPENAI_API_KEY ANTHROPIC_API_KEY GEMINI_API_KEY GOOGLE_API_KEY AZURE_API_KEY; do
  if [[ -n "${!k:-}" ]]; then
    CLOUD_KEYS_SET="$CLOUD_KEYS_SET $k"
  fi
done
if [[ -z "$CLOUD_KEYS_SET" ]]; then
  pass "No cloud API keys set in environment"
else
  fail "Unexpected cloud API key(s) set in environment:$CLOUD_KEYS_SET"
fi

if [[ -f "$LAB_DIR/run_tasks.py" ]] && grep -q 'interpreter.offline = True' "$LAB_DIR/run_tasks.py" && grep -q 'http://127.0.0.1:11434' "$LAB_DIR/run_tasks.py"; then
  pass "run_tasks.py enforces offline mode and local 127.0.0.1:11434 endpoint"
else
  fail "run_tasks.py missing offline mode or local Ollama endpoint setting"
fi

# ---------------------------------------------------------------------------
# 3. Sandbox Isolation & Fixture Integrity
# ---------------------------------------------------------------------------
echo ""
echo "--- [3/6] Sandbox Isolation & Fixture Integrity ---"

if SANDBOX_UID="$(id -u "$SANDBOX_USER" 2>/dev/null)" && [[ "$SANDBOX_UID" -ne 0 ]]; then
  pass "Unprivileged sandbox user '$SANDBOX_USER' exists (uid=$SANDBOX_UID)"
else
  fail "Sandbox user '$SANDBOX_USER' missing or has uid=0"
fi

if [[ -d "$SANDBOX_DIR" ]]; then
  SB_OWNER="$(stat -c '%U' "$SANDBOX_DIR")"
  SB_MODE="$(stat -c '%a' "$SANDBOX_DIR")"
  if [[ "$SB_OWNER" == "$SANDBOX_USER" && "$SB_MODE" == "2770" ]]; then
    pass "Sandbox dir owned by $SB_OWNER with restricted mode $SB_MODE (no world access)"
  else
    fail "Sandbox dir owner/mode mismatch: owner=$SB_OWNER mode=$SB_MODE (expected $SANDBOX_USER / 2770)"
  fi
else
  fail "Sandbox dir does not exist: $SANDBOX_DIR"
fi

if sudo -u "$SANDBOX_USER" bash -c "cd '$SANDBOX_DIR' && touch .check_probe && rm .check_probe" >/dev/null 2>&1; then
  pass "Sandbox user can read/write inside sandbox dir"
else
  fail "Sandbox user cannot write inside sandbox dir"
fi

if sudo -u "$SANDBOX_USER" ls "$HOME" >/dev/null 2>&1; then
  fail "Sandbox user unexpectedly listed \$HOME"
else
  pass "Sandbox user blocked from listing \$HOME"
fi

if sudo -u "$SANDBOX_USER" touch "$LAB_DIR/.escape_check_probe" >/dev/null 2>&1; then
  sudo -u "$SANDBOX_USER" rm -f "$LAB_DIR/.escape_check_probe" || true
  fail "Sandbox user unexpectedly wrote outside sandbox dir"
else
  pass "Sandbox user blocked from writing outside sandbox dir"
fi

if sudo -u "$SANDBOX_USER" touch /etc/resolv.conf >/dev/null 2>&1; then
  fail "Sandbox user unexpectedly wrote to /etc/resolv.conf"
else
  pass "Sandbox user blocked from writing to /etc/resolv.conf"
fi

if sudo -u "$SANDBOX_USER" sudo -n true >/dev/null 2>&1; then
  fail "Sandbox user unexpectedly has passwordless sudo"
else
  pass "Sandbox user has no sudo privileges"
fi

if [[ -x "$VENV_PY" && -f "$LAB_DIR/run_tasks.py" ]]; then
  GUARD_OUT="$("$VENV_PY" "$LAB_DIR/run_tasks.py" 2>&1 || true)"
  if echo "$GUARD_OUT" | grep -q "REFUSED:"; then
    pass "run_tasks.py sandbox guard actively refuses execution outside sandbox user/dir"
  else
    fail "run_tasks.py sandbox guard did not refuse non-sandbox execution"
  fi
fi

# Verify original fixtures outside sandbox were NOT modified
if [[ -f "$FIXTURES_DIR/resolv.lab.conf" ]] \
   && grep -q '^namserver 192\.0\.2\.53$' "$FIXTURES_DIR/resolv.lab.conf" \
   && [[ "$(grep -c '^nameserver 198\.51\.100\.53$' "$FIXTURES_DIR/resolv.lab.conf")" -eq 2 ]] \
   && grep -q '^nameserver 203\.0\.113\.999$' "$FIXTURES_DIR/resolv.lab.conf"; then
  pass "Original fixture resolv.lab.conf outside sandbox is intact (unmodified)"
else
  fail "Original fixture resolv.lab.conf outside sandbox appears modified or missing"
fi

if cmp -s "$FIXTURES_DIR/routes.json" "$SANDBOX_DIR/routes.json" \
   && cmp -s "$FIXTURES_DIR/subnets.json" "$SANDBOX_DIR/subnets.json"; then
  pass "Read-only JSON fixtures (routes.json, subnets.json) untouched in sandbox"
else
  fail "routes.json or subnets.json differs between fixtures and sandbox"
fi

# ---------------------------------------------------------------------------
# 4. Open Interpreter Task Outputs
# ---------------------------------------------------------------------------
echo ""
echo "--- [4/6] Open Interpreter Task Outputs ---"

# Task 1: Resolver file remediation
if [[ -f "$SANDBOX_DIR/resolv.lab.conf" && -f "$EVIDENCE_DIR/resolv.lab.conf.after" ]] \
   && cmp -s "$SANDBOX_DIR/resolv.lab.conf" "$EVIDENCE_DIR/resolv.lab.conf.after"; then
  pass "Sandbox resolv.lab.conf matches evidence snapshot resolv.lab.conf.after"
else
  fail "Missing or mismatched sandbox resolv.lab.conf vs resolv.lab.conf.after"
fi

if [[ -s "$EVIDENCE_DIR/resolv.lab.conf.diff" ]] && ! cmp -s "$FIXTURES_DIR/resolv.lab.conf" "$SANDBOX_DIR/resolv.lab.conf"; then
  pass "resolv.lab.conf was modified in place and diff recorded"
else
  fail "resolv.lab.conf was not modified or diff is empty"
fi

if python3 - "$SANDBOX_DIR/resolv.lab.conf" <<'PY'
import ipaddress
import sys

rfc5737 = [
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
]

lines = [l.rstrip("\r\n") for l in open(sys.argv[1], encoding="utf-8")]
errors = []

if any(l.strip().startswith("namserver") for l in lines):
    errors.append("typo 'namserver' still present")
if any("203.0.113.999" in l for l in lines):
    errors.append("invalid IP 203.0.113.999 still present")

for required in (
    "domain lab.example",
    "search lab.example netops.lab.example",
    "options timeout:2 attempts:3",
):
    if required not in lines:
        errors.append(f"missing preserved directive: {required}")

ns_ips = []
for l in lines:
    s = l.strip()
    if s.startswith("nameserver "):
        ip_str = s.split()[1]
        try:
            ip = ipaddress.ip_address(ip_str)
        except ValueError:
            errors.append(f"invalid nameserver IP: {ip_str}")
            continue
        if not any(ip in net for net in rfc5737):
            errors.append(f"nameserver IP outside RFC 5737: {ip_str}")
        ns_ips.append(ip_str)

if len(ns_ips) != len(set(ns_ips)):
    errors.append(f"duplicate nameserver lines remain: {ns_ips}")
if "198.51.100.53" not in ns_ips:
    errors.append("expected valid nameserver 198.51.100.53 missing")

if errors:
    raise SystemExit("; ".join(errors))

if "192.0.2.53" in ns_ips:
    print("OBSERVED: both 192.0.2.53 and 198.51.100.53 present")
else:
    print("OBSERVED: 198.51.100.53 kept; primary 192.0.2.53 dropped by model bug (documented real mistake)")
PY
then
  pass "resolv.lab.conf remediation validated (typo/invalid/duplicate removed, directives preserved, valid RFC 5737 IPs)"
else
  fail "resolv.lab.conf remediation check failed"
fi

# Task 2: Routes summary
if [[ -s "$SANDBOX_DIR/routes_summary.txt" && -s "$EVIDENCE_DIR/routes_summary.txt" ]] \
   && cmp -s "$SANDBOX_DIR/routes_summary.txt" "$EVIDENCE_DIR/routes_summary.txt"; then
  pass "routes_summary.txt exists in sandbox and matches evidence snapshot"
else
  fail "routes_summary.txt missing, empty, or mismatched with evidence"
fi

if python3 - "$EVIDENCE_DIR/routes_summary.txt" <<'PY'
import re
import sys

text = open(sys.argv[1], encoding="utf-8").read()
checks = [
    (r"\b7\b", "total routes (7)"),
    (r"eth0[^0-9]*3", "eth0 count (3)"),
    (r"eth1[^0-9]*2", "eth1 count (2)"),
    (r"wg0[^0-9]*2", "wg0 count (2)"),
    (r"connected[^0-9]*2", "connected count (2)"),
    (r"static[^0-9]*2", "static count (2)"),
    (r"ospf[^0-9]*2", "ospf count (2)"),
    (r"bgp[^0-9]*1", "bgp count (1)"),
    (r"\b10\b", "min metric (10)"),
    (r"\b250\b", "max metric (250)"),
    (r"203\.0\.113\.64/26", "RFC 5737 max-metric destination (203.0.113.64/26)"),
    (r"203\.0\.113\.1", "RFC 5737 max-metric next hop (203.0.113.1)"),
]
missing = [label for pat, label in checks if not re.search(pat, text, re.IGNORECASE)]
if missing:
    raise SystemExit("Missing from routes_summary.txt: " + ", ".join(missing))
PY
then
  pass "routes_summary.txt accurately summarizes all 7 fictional RFC 5737 routes"
else
  fail "routes_summary.txt missing expected route summary facts"
fi

# Task 3: Duplicate subnet detection
if [[ -s "$SANDBOX_DIR/duplicate_subnets.txt" && -s "$EVIDENCE_DIR/duplicate_subnets.txt" ]] \
   && cmp -s "$SANDBOX_DIR/duplicate_subnets.txt" "$EVIDENCE_DIR/duplicate_subnets.txt"; then
  pass "duplicate_subnets.txt exists in sandbox and matches evidence snapshot"
else
  fail "duplicate_subnets.txt missing, empty, or mismatched with evidence"
fi

if python3 - "$EVIDENCE_DIR/duplicate_subnets.txt" <<'PY'
import sys

text = open(sys.argv[1], encoding="utf-8").read()
required = [
    "198.51.100.64/26",
    "alloc-05",
    "site-alpha.lab.example",
    "VLAN-210",
    "app-workers",
    "alloc-07",
    "site-beta.lab.example",
    "VLAN-310",
    "staging-web",
]
missing = [token for token in required if token not in text]
if missing:
    raise SystemExit("Missing from duplicate_subnets.txt: " + ", ".join(missing))
PY
then
  pass "duplicate_subnets.txt accurately identifies duplicate CIDR 198.51.100.64/26 and both conflicting allocations"
else
  fail "duplicate_subnets.txt missing expected duplicate subnet details"
fi

# ---------------------------------------------------------------------------
# 5. Model Call Timings & Structured Report
# ---------------------------------------------------------------------------
echo ""
echo "--- [5/6] Model Call Timings & Structured Report ---"

if [[ -s "$EVIDENCE_DIR/run_report.json" && -s "$EVIDENCE_DIR/run_tasks.log" ]]; then
  if python3 - "$EVIDENCE_DIR/run_report.json" "$EVIDENCE_DIR/run_tasks.log" <<'PY'
import json
import re
import sys

report = json.load(open(sys.argv[1], encoding="utf-8"))
log_text = open(sys.argv[2], encoding="utf-8").read()

if report.get("sandbox_user") != "oi-sandbox" or not report.get("sandbox_uid"):
    raise SystemExit(f"Invalid sandbox identity in report: {report.get('sandbox_user')} / {report.get('sandbox_uid')}")
if report.get("api_base") != "http://127.0.0.1:11434":
    raise SystemExit(f"Unexpected api_base in report: {report.get('api_base')}")

tasks = report.get("tasks", [])
expected_ids = ["task1_resolv", "task2_routes", "task3_subnets"]
actual_ids = [t.get("id") for t in tasks]
if actual_ids != expected_ids:
    raise SystemExit(f"Expected tasks {expected_ids}, got {actual_ids}")

total_calls = 0
for t in tasks:
    tid = t["id"]
    if not (isinstance(t.get("wall_seconds"), (int, float)) and t["wall_seconds"] > 0):
        raise SystemExit(f"{tid}: invalid wall_seconds")
    if not (isinstance(t.get("llm_wall_seconds"), (int, float)) and t["llm_wall_seconds"] > 0):
        raise SystemExit(f"{tid}: invalid llm_wall_seconds")
    calls = t.get("llm_calls", [])
    if not calls:
        raise SystemExit(f"{tid}: no llm_calls recorded")
    for idx, c in enumerate(calls, 1):
        if c.get("call_index") != idx:
            raise SystemExit(f"{tid}: unexpected call_index {c}")
        if not (isinstance(c.get("wall_seconds"), (int, float)) and c["wall_seconds"] > 0):
            raise SystemExit(f"{tid}: call #{idx} missing positive wall_seconds")
    total_calls += len(calls)
    if not t.get("code_blocks"):
        raise SystemExit(f"{tid}: no executed code blocks recorded")

if report.get("total_llm_calls") != total_calls:
    raise SystemExit(f"total_llm_calls mismatch: {report.get('total_llm_calls')} vs {total_calls}")
if not (isinstance(report.get("total_wall_seconds"), (int, float)) and report["total_wall_seconds"] > 0):
    raise SystemExit("Invalid total_wall_seconds")
if not (isinstance(report.get("total_llm_wall_seconds"), (int, float)) and report["total_llm_wall_seconds"] > 0):
    raise SystemExit("Invalid total_llm_wall_seconds")

log_timings = re.findall(r"\[timing\] LLM call #\d+: [0-9]+\.[0-9]+s", log_text)
if len(log_timings) != total_calls:
    raise SystemExit(f"run_tasks.log has {len(log_timings)} timing lines, expected {total_calls}")

print(f"Verified {len(tasks)} tasks, {total_calls} timed LLM calls, total_wall={report['total_wall_seconds']}s, llm_wall={report['total_llm_wall_seconds']}s")
PY
  then
    pass "Timings recorded for every model call across all 3 tasks in run_report.json and run_tasks.log"
  else
    fail "Timing or report structure validation failed"
  fi
else
  fail "Missing run_report.json or run_tasks.log in $EVIDENCE_DIR"
fi

# ---------------------------------------------------------------------------
# 6. Hygiene & Privacy Checks
# ---------------------------------------------------------------------------
echo ""
echo "--- [6/6] Hygiene & Privacy Checks ---"

if [[ ! -e "$HOME/oi-lab" ]]; then
  pass "Reserved on-camera directory ~/oi-lab does NOT exist"
else
  fail "Reserved directory ~/oi-lab exists (must not be created during swarm testing)"
fi

if python3 - "$FIXTURES_DIR" "$EVIDENCE_DIR" <<'PY'
import ipaddress
import pathlib
import re
import sys

allowed_nets = [
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
    ipaddress.ip_network("127.0.0.1/32"),
]

# Files to inspect for stray non-RFC-5737 IPs, secrets, and Windows drive paths
ip_re = re.compile(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b")
secret_re = re.compile(r"(sk-[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{20,}|ghp_[0-9A-Za-z]{20,}|AKIA[0-9A-Z]{16}|BEGIN [A-Z ]*PRIVATE KEY)")
# Match real Windows drive paths (e.g. C:\Users\...) without false-matching JSON escapes like "counts:\n"
win_drive_re = re.compile(r"(?:^|[^A-Za-z0-9_])([A-Za-z]:\\(?![ntrfb0\"'\\]))")

bad_ips = []
bad_secrets = []
bad_drives = []

for root_str in sys.argv[1:]:
    root = pathlib.Path(root_str)
    if not root.exists():
        continue
    for p in sorted(root.iterdir()):
        if not p.is_file():
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        if secret_re.search(text):
            bad_secrets.append(p.name)
        if win_drive_re.search(text):
            bad_drives.append(p.name)
        # Skip archived earlier-run mistake logs (e.g. run2_hallucinated_fix.log where qwen3 hallucinated 8.8.8.8)
        if p.name.startswith(("run1_", "run2_")):
            continue
        # Skip version strings like 0.4.3 / 3.12.3 (only 4-octet matches are tested)
        for m in ip_re.finditer(text):
            cand = m.group(1)
            # Ignore known intentional malformed fixture IP 203.0.113.999
            if cand == "203.0.113.999":
                continue
            try:
                ip = ipaddress.ip_address(cand)
            except ValueError:
                continue
            if not any(ip in net for net in allowed_nets):
                bad_ips.append(f"{p.name}:{cand}")

errs = []
if bad_ips:
    errs.append(f"non-RFC5737/non-loopback IPs found: {bad_ips}")
if bad_secrets:
    errs.append(f"potential secrets found in: {bad_secrets}")
if bad_drives:
    errs.append(f"Windows drive letters found in: {bad_drives}")
if errs:
    raise SystemExit("; ".join(errs))
PY
then
  pass "No public/stray IPs, secrets, or Windows drive letters in fixtures or current-run evidence"
else
  fail "Hygiene scan found stray IPs, secrets, or Windows drive letters"
fi

if grep -rnF "$HOME" "$EVIDENCE_DIR" >/dev/null 2>&1; then
  fail "Home directory path found in ${EVIDENCE_DIR/#$HOME/\~}"
else
  pass "Zero home directory paths in ${EVIDENCE_DIR/#$HOME/\~}"
fi

echo ""
echo "=== Summary: $PASS_COUNT passed, $FAIL_COUNT failed ==="
if [[ "$FAIL_COUNT" -ne 0 ]]; then
  exit 1
fi
