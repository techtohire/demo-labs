#!/usr/bin/env bash
set -uo pipefail

# Hands-on verification suite for the QodeX CLI NetOps live-lab artifacts.
# Usage: bash run_checks.sh [OUT_DIR] [TESTDATA_DIR]
#   OUT_DIR      defaults to $HOME/swarm-qodex/out
#   TESTDATA_DIR defaults to $HOME/swarm-qodex/assets/testdata (fallback: demo-run/testdata, ./testdata)

export PATH="$HOME/.local/bin:$PATH"
export QODEX_AUDIT_KEY="${QODEX_AUDIT_KEY:-demo-netops-audit-key-local-only}"

OUT_DIR="${1:-$HOME/swarm-qodex/out}"
TESTDATA_DIR="${2:-}"
if [ -z "$TESTDATA_DIR" ]; then
  for candidate in \
    "$HOME/swarm-qodex/assets/testdata" \
    "$HOME/swarm-qodex/demo-run/testdata" \
    "$(dirname "$OUT_DIR")/assets/testdata" \
    "$(dirname "$OUT_DIR")/demo-run/testdata" \
    "./testdata"; do
    if [ -d "$candidate" ] && ls "$candidate"/*.cfg >/dev/null 2>&1; then
      TESTDATA_DIR="$candidate"
      break
    fi
  done
fi

PASS=0
FAIL=0

record_pass() {
  PASS=$((PASS + 1))
  printf '[PASS] %s\n' "$1"
}

record_fail() {
  FAIL=$((FAIL + 1))
  printf '[FAIL] %s -- %s\n' "$1" "$2"
}

run_py_check() {
  local name="$1"
  local script="$2"
  shift 2
  local err
  if err=$(python3 -c "$script" "$@" 2>&1); then
    record_pass "$name"
  else
    record_fail "$name" "$err"
  fi
}

echo "=== QodeX Live-Lab Verification Suite ==="
echo "OUT_DIR=$OUT_DIR"
echo "TESTDATA_DIR=${TESTDATA_DIR:-<not found>}"
echo ""

# ---------------------------------------------------------------------------
# 1. Versions recorded
# ---------------------------------------------------------------------------
run_py_check "1. versions.txt exists and records pinned toolchain" '
import sys
from pathlib import Path

p = Path(sys.argv[1]) / "versions.txt"
assert p.is_file(), f"missing {p}"
txt = p.read_text(encoding="utf-8")
required = [
    ("qodex 2.40.0", "2.40.0"),
    ("commit 498d4cd", "498d4cd"),
    ("node", "node="),
    ("python3", "python3="),
    ("ollama", "ollama="),
    ("qwen3:8b", "qwen3:8b"),
]
missing = [label for label, needle in required if needle not in txt]
assert not missing, f"missing in versions.txt: {missing}"
' "$OUT_DIR"

# ---------------------------------------------------------------------------
# 2. Timings & summary recorded
# ---------------------------------------------------------------------------
run_py_check "2a. timings.txt exists with positive numeric wall-clock timings" '
import sys
from pathlib import Path

p = Path(sys.argv[1]) / "timings.txt"
assert p.is_file(), f"missing {p}"
kv = {}
for line in p.read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if "=" in line:
        k, v = line.split("=", 1)
        kv[k.strip()] = float(v.strip())
for key in ("prewarm_sec", "green_sec", "rollback_sec"):
    assert key in kv, f"missing {key} in timings.txt"
    assert kv[key] > 0, f"{key} must be > 0, got {kv[key]}"
' "$OUT_DIR"

run_py_check "2b. summary.json exists with positive numeric wall-clock timings" '
import json, sys
from pathlib import Path

p = Path(sys.argv[1]) / "summary.json"
assert p.is_file(), f"missing {p}"
data = json.loads(p.read_text(encoding="utf-8"))
timings = data.get("timings_sec", {})
for key in ("prewarm", "green", "rollback"):
    val = timings.get(key)
    assert isinstance(val, (int, float)) and val > 0, f"timings_sec.{key} invalid: {val!r}"
' "$OUT_DIR"

# ---------------------------------------------------------------------------
# 3. Baseline run
# ---------------------------------------------------------------------------
run_py_check "3. baseline tests failed (exit 1, missing no-snmpv2c-community)" '
import json, sys
from pathlib import Path

out = Path(sys.argv[1])
summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
rc = summary.get("exit_codes", {}).get("baseline_tests")
assert rc == 1, f"expected baseline_tests exit 1, got {rc!r}"

log_path = out / "00-baseline-tests.log"
assert log_path.is_file(), f"missing {log_path}"
log = log_path.read_text(encoding="utf-8")
assert "FAILED" in log, "expected FAILED in 00-baseline-tests.log"
assert "no-snmpv2c-community" in log, "expected missing no-snmpv2c-community in 00-baseline-tests.log"
' "$OUT_DIR"

# ---------------------------------------------------------------------------
# 4. GREEN run
# ---------------------------------------------------------------------------
run_py_check "4a. GREEN summary fields (green_qodex=0, green_tests=0, outside_scope_files=\"\")" '
import json, sys
from pathlib import Path

summary = json.loads((Path(sys.argv[1]) / "summary.json").read_text(encoding="utf-8"))
ec = summary.get("exit_codes", {})
gq = ec.get("green_qodex")
gt = ec.get("green_tests")
osf = summary.get("outside_scope_files")
assert gq == 0, f"green_qodex={gq!r}"
assert gt == 0, f"green_tests={gt!r}"
assert osf == "", f"outside_scope_files={osf!r}"
' "$OUT_DIR"

run_py_check "4b. green.receipt.json verdict==GREEN and reverted==false" '
import json, sys
from pathlib import Path

p = Path(sys.argv[1]) / "green.receipt.json"
assert p.is_file(), f"missing {p}"
r = json.loads(p.read_text(encoding="utf-8"))
verdict = r.get("verdict")
assert verdict == "GREEN", f"verdict={verdict!r}"
files = r.get("files", [])
assert len(files) >= 1, "expected at least one file entry in green.receipt.json"
assert all(f.get("reverted") is False for f in files), f"unexpected reverted flags: {files}"
' "$OUT_DIR"

run_py_check "4c. 01-green.diff modifies ONLY auditor/audit.py and adds no-snmpv2c-community" '
import re, sys
from pathlib import Path

p = Path(sys.argv[1]) / "01-green.diff"
assert p.is_file(), f"missing {p}"
diff = p.read_text(encoding="utf-8")
headers = re.findall(r"^diff --git a/(\S+) b/(\S+)$", diff, flags=re.M)
assert headers == [("auditor/audit.py", "auditor/audit.py")], f"unexpected modified files: {headers}"
added_lines = [ln for ln in diff.splitlines() if ln.startswith("+") and not ln.startswith("+++")]
assert any("no-snmpv2c-community" in ln for ln in added_lines), "no-snmpv2c-community not added in 01-green.diff"
' "$OUT_DIR"

run_py_check "4d. 01-green-tests.log shows OK" '
import re, sys
from pathlib import Path

p = Path(sys.argv[1]) / "01-green-tests.log"
assert p.is_file(), f"missing {p}"
log = p.read_text(encoding="utf-8")
assert re.search(r"^OK$", log, flags=re.M), "OK not found in 01-green-tests.log"
assert "FAILED" not in log, "unexpected FAILED in 01-green-tests.log"
' "$OUT_DIR"

run_py_check "4e. 01-green-cli.json reports 9 findings (0 core-sw-01, 5 edge-rtr-01, 4 branch-rtr-02)" '
import json, sys
from pathlib import Path

p = Path(sys.argv[1]) / "01-green-cli.json"
assert p.is_file(), f"missing {p}"
data = json.loads(p.read_text(encoding="utf-8"))
total = data.get("total_findings")
assert total == 9, f"total_findings={total!r}"
results = data.get("results", {})
expected = {
    "core-sw-01.cfg": 0,
    "edge-rtr-01.cfg": 5,
    "branch-rtr-02.cfg": 4,
}
for cfg, count in expected.items():
    assert cfg in results, f"missing {cfg} in 01-green-cli.json"
    actual = len(results[cfg])
    assert actual == count, f"{cfg}: expected {count} findings, got {actual}"
' "$OUT_DIR"

# ---------------------------------------------------------------------------
# 5. Fail-closed rollback run
# ---------------------------------------------------------------------------
run_py_check "5a. rollback summary fields (rollback_qodex!=0, rollback_post_tests=0, rollback_diff_bytes=0)" '
import json, sys
from pathlib import Path

summary = json.loads((Path(sys.argv[1]) / "summary.json").read_text(encoding="utf-8"))
ec = summary.get("exit_codes", {})
rq = ec.get("rollback_qodex", 0)
rpt = ec.get("rollback_post_tests")
rdb = summary.get("rollback_diff_bytes")
assert rq != 0, f"expected rollback_qodex != 0, got {rq!r}"
assert rpt == 0, f"rollback_post_tests={rpt!r}"
assert rdb == 0, f"rollback_diff_bytes={rdb!r}"
' "$OUT_DIR"

run_py_check "5b. rollback.receipt.json verdict==ROLLED-BACK and reverted==true" '
import json, sys
from pathlib import Path

p = Path(sys.argv[1]) / "rollback.receipt.json"
assert p.is_file(), f"missing {p}"
r = json.loads(p.read_text(encoding="utf-8"))
verdict = r.get("verdict")
assert verdict == "ROLLED-BACK", f"verdict={verdict!r}"
files = r.get("files", [])
assert len(files) >= 1, "expected at least one file entry in rollback.receipt.json"
assert all(f.get("reverted") is True for f in files), f"expected all reverted==True, got {files}"
' "$OUT_DIR"

run_py_check "5c. 02-rollback-post.diff exists and is empty" '
import sys
from pathlib import Path

p = Path(sys.argv[1]) / "02-rollback-post.diff"
assert p.is_file(), f"missing {p}"
size = p.stat().st_size
assert size == 0, f"expected empty 02-rollback-post.diff, got {size} bytes"
' "$OUT_DIR"

# ---------------------------------------------------------------------------
# 6. Live offline receipt verification via qodex receipt verify --json
# ---------------------------------------------------------------------------
VERIFY_GREEN_OUT=$(qodex receipt verify --json "$OUT_DIR/green.receipt.json" 2>&1)
VERIFY_GREEN_RC=$?
run_py_check "6a. live offline verify green.receipt.json (exit 0, PASS, valid, INTACT)" '
import json, sys

rc = int(sys.argv[1])
raw = sys.argv[2]
assert rc == 0, f"expected exit 0, got {rc}: {raw}"
data = json.loads(raw)
overall = data.get("overall")
sig = data.get("signature")
chain = data.get("chain")
assert overall == "PASS", f"overall={overall!r}"
assert sig == "valid", f"signature={sig!r}"
assert chain == "INTACT", f"chain={chain!r}"
' "$VERIFY_GREEN_RC" "$VERIFY_GREEN_OUT"

VERIFY_ROLLBACK_OUT=$(qodex receipt verify --json "$OUT_DIR/rollback.receipt.json" 2>&1)
VERIFY_ROLLBACK_RC=$?
run_py_check "6b. live offline verify rollback.receipt.json (exit 0, PASS, valid, INTACT)" '
import json, sys

rc = int(sys.argv[1])
raw = sys.argv[2]
assert rc == 0, f"expected exit 0, got {rc}: {raw}"
data = json.loads(raw)
overall = data.get("overall")
sig = data.get("signature")
chain = data.get("chain")
assert overall == "PASS", f"overall={overall!r}"
assert sig == "valid", f"signature={sig!r}"
assert chain == "INTACT", f"chain={chain!r}"
' "$VERIFY_ROLLBACK_RC" "$VERIFY_ROLLBACK_OUT"

VERIFY_TAMPERED_OUT=$(qodex receipt verify --json "$OUT_DIR/tampered.receipt.json" 2>&1)
VERIFY_TAMPERED_RC=$?
run_py_check "6c. live offline verify tampered.receipt.json (non-zero, FAIL, invalid)" '
import json, sys

rc = int(sys.argv[1])
raw = sys.argv[2]
assert rc != 0, f"expected non-zero exit, got {rc}: {raw}"
data = json.loads(raw)
overall = data.get("overall")
sig = data.get("signature")
assert overall == "FAIL", f"overall={overall!r}"
assert sig == "invalid", f"signature={sig!r}"
' "$VERIFY_TAMPERED_RC" "$VERIFY_TAMPERED_OUT"

# ---------------------------------------------------------------------------
# 7. Hygiene checks
# ---------------------------------------------------------------------------
if [ ! -e "$HOME/qodex-lab" ]; then
  record_pass "7a. hygiene: ~/qodex-lab does not exist"
else
  record_fail "7a. hygiene: ~/qodex-lab does not exist" "$HOME/qodex-lab exists!"
fi

run_py_check "7b. hygiene: all host IPs in testdata/*.cfg are strictly RFC 5737" '
import ipaddress, re, sys
from pathlib import Path

td = Path(sys.argv[1]) if sys.argv[1] else None
assert td and td.is_dir(), f"testdata dir not found: {sys.argv[1]!r}"
cfgs = sorted(td.glob("*.cfg"))
assert len(cfgs) >= 3, f"expected >= 3 .cfg fixtures in {td}, found {len(cfgs)}"

rfc5737 = [
    ipaddress.IPv4Network("192.0.2.0/24"),
    ipaddress.IPv4Network("198.51.100.0/24"),
    ipaddress.IPv4Network("203.0.113.0/24"),
]

def is_netmask(addr: ipaddress.IPv4Address) -> bool:
    bits = f"{int(addr):032b}"
    return "01" not in bits and bits.startswith("1")

bad = []
ip_re = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
for cfg in cfgs:
    for lineno, line in enumerate(cfg.read_text(encoding="utf-8").splitlines(), 1):
        for token in ip_re.findall(line):
            addr = ipaddress.IPv4Address(token)
            if token == "0.0.0.0" and line.strip().startswith("ip route 0.0.0.0 0.0.0.0 "):
                continue
            if is_netmask(addr):
                continue
            if not any(addr in net for net in rfc5737):
                bad.append(f"{cfg.name}:{lineno}:{token}")

assert not bad, f"non-RFC-5737 IPs found: {bad}"
' "$TESTDATA_DIR"

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
TOTAL=$((PASS + FAIL))
echo ""
echo "SUMMARY: ${PASS}/${TOTAL} checks passed (${FAIL} failed)"
if [ "$FAIL" -ne 0 ]; then
  exit 1
fi
exit 0
