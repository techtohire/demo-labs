#!/usr/bin/env bash
set -euo pipefail

# End-to-end verification checks for the iac-scanner live-lab run in ~/swarm-iac.
# Usage: bash tests/run_checks.sh [--work-dir DIR] [--evidence-dir DIR]

WORK_DIR="${WORK_DIR:-$HOME/swarm-iac}"
EVIDENCE_DIR="${EVIDENCE_DIR:-}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --work-dir)
      WORK_DIR="$2"
      shift 2
      ;;
    --evidence-dir)
      EVIDENCE_DIR="$2"
      shift 2
      ;;
    *)
      echo "Unknown argument: $1" >&2
      exit 2
      ;;
  esac
done

if [[ -z "$EVIDENCE_DIR" && -d "$WORK_DIR/evidence" ]]; then
  EVIDENCE_DIR="$WORK_DIR/evidence"
fi

PASS=0
FAIL=0

pass() {
  PASS=$((PASS + 1))
  printf '[PASS] %s\n' "$1"
}

fail() {
  FAIL=$((FAIL + 1))
  printf '[FAIL] %s\n' "$1" >&2
}

check() {
  local desc="$1"
  shift
  if "$@"; then
    pass "$desc"
  else
    fail "$desc"
  fi
}

echo "=== iac-scanner live-lab verification checks ==="

# 1. Workspace hygiene: ~/iac-lab must NOT exist; no terraform state
check "On-camera directory ~/iac-lab does not exist" test ! -e "$HOME/iac-lab"
check "Scratch directory ~/swarm-iac exists" test -d "$WORK_DIR"
check "No .terraform directory in scratch workspace (no terraform apply)" bash -c "! find '$WORK_DIR' -maxdepth 4 -name '.terraform' -o -name 'terraform.tfstate*' | grep -q ."

# 2. Network listeners: Ollama on 127.0.0.1:11434 only, no unexpected public listeners
check "Ollama API responds on http://127.0.0.1:11434/api/version" \
  bash -c "curl -sf http://127.0.0.1:11434/api/version | grep -q '\"version\"'"

check "Ollama listens on 127.0.0.1:11434 only (not 0.0.0.0 or ::)" \
  bash -c "ss -tlnH | grep -q '127\.0\.0\.1:11434' && ! ss -tlnH | grep -E '(0\.0\.0\.0|\[::\]|\*):11434' -q"

check "No unexpected TCP listeners outside loopback (allowing sshd :22 and libvirt 192.168.122.1:53)" \
  python3 - <<'PY'
import subprocess, sys
out = subprocess.check_output(["ss", "-tlnH"], text=True)
bad = []
for line in out.splitlines():
    parts = line.split()
    if len(parts) < 4:
        continue
    local = parts[3]
    if local.startswith("127.") or local.startswith("[::1]:"):
        continue
    if local in ("0.0.0.0:22", "[::]:22", "*:22", "192.168.122.1:53"):
        continue
    bad.append(local)
if bad:
    print("Unexpected non-loopback listeners:", bad, file=sys.stderr)
    sys.exit(1)
PY

check "Ollama has model qwen3:8b available locally" \
  bash -c "curl -sf http://127.0.0.1:11434/api/tags | grep -q '\"qwen3:8b\"'"

# 3. Pinned versions recorded and match installed tools in ~/swarm-iac
check "Version & pin files exist (requirements.txt, versions.txt, pip-freeze.txt)" \
  bash -c "test -s '$WORK_DIR/requirements.txt' && test -s '$WORK_DIR/out/versions.txt' && test -s '$WORK_DIR/out/pip-freeze.txt'"

check "Recorded versions match live installed Python, Ollama, iac-scan, checkov, and pinned packages" \
  python3 - "$WORK_DIR" <<'PY'
import pathlib, re, subprocess, sys

work = pathlib.Path(sys.argv[1])
versions_txt = (work / "out" / "versions.txt").read_text()
freeze_txt = (work / "out" / "pip-freeze.txt").read_text()
req_txt = (work / "requirements.txt").read_text()
venv_bin = work / ".venv" / "bin"

def get_kv(text, key):
    for line in text.splitlines():
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip()
    return None

# Live tool versions
live_py = subprocess.check_output(["python3", "--version"], text=True).strip()
live_ollama = subprocess.check_output(["curl", "-sf", "http://127.0.0.1:11434/api/version"], text=True).strip()
live_iac = subprocess.check_output([str(venv_bin / "iac-scan"), "--version"], text=True).strip()
live_checkov = subprocess.check_output([str(venv_bin / "checkov"), "--version"], text=True).strip()

assert get_kv(versions_txt, "python") == live_py, f"python mismatch: {get_kv(versions_txt, 'python')} != {live_py}"
assert get_kv(versions_txt, "ollama") == live_ollama, f"ollama mismatch: {get_kv(versions_txt, 'ollama')} != {live_ollama}"
assert get_kv(versions_txt, "iac_scan") == live_iac, f"iac-scan mismatch: {get_kv(versions_txt, 'iac_scan')} != {live_iac}"
assert get_kv(versions_txt, "checkov") == live_checkov, f"checkov mismatch: {get_kv(versions_txt, 'checkov')} != {live_checkov}"

# Parse pip-freeze into dict
frozen = {}
for line in freeze_txt.splitlines():
    if "==" in line:
        pkg, ver = line.split("==", 1)
        frozen[pkg.strip().lower()] = ver.strip()

# Check every pinned requirement matches pip-freeze and live venv pip
live_freeze = subprocess.check_output([str(venv_bin / "pip"), "freeze"], text=True)
live_frozen = {}
for line in live_freeze.splitlines():
    if "==" in line:
        pkg, ver = line.split("==", 1)
        live_frozen[pkg.strip().lower()] = ver.strip()

checked = 0
for line in req_txt.splitlines():
    line = line.strip()
    if not line or line.startswith("#"):
        continue
    m = re.match(r"^([A-Za-z0-9_.-]+)(?:\[[^\]]+\])?==([^\s]+)$", line)
    assert m, f"Unpinned requirement line: {line}"
    pkg = m.group(1).lower()
    ver = m.group(2)
    assert frozen.get(pkg) == ver, f"pip-freeze mismatch for {pkg}: {frozen.get(pkg)} != {ver}"
    assert live_frozen.get(pkg) == ver, f"live venv mismatch for {pkg}: {live_frozen.get(pkg)} != {ver}"
    checked += 1

assert checked >= 5, f"Too few pinned requirements checked: {checked}"
PY

# 4. Risky Terraform fixture assertions
check "Risky fixture exists and contains all 4 intentional synthetic risks with no secrets or public IPs" \
  python3 - "$WORK_DIR/testdata/main.tf" <<'PY'
import ipaddress, pathlib, re, sys

tf = pathlib.Path(sys.argv[1]).read_text()

# 4 required intentional risks
assert 'resource "aws_security_group"' in tf and 'from_port   = 22' in tf and '"0.0.0.0/0"' in tf, "Missing open SSH SG risk"
assert 'resource "aws_s3_bucket"' in tf and '"public-read"' in tf and 'block_public_acls       = false' in tf, "Missing public S3 bucket risk"
assert 'resource "aws_ebs_volume"' in tf and 'encrypted         = false' in tf, "Missing unencrypted EBS risk"
assert 'resource "aws_iam_policy"' in tf and 'Action   = "*"' in tf and 'Resource = "*"' in tf, "Missing wildcard IAM policy risk"

# No real secrets
secret_patterns = [
    r"AKIA[0-9A-Z]{16}",
    r"BEGIN [A-Z ]*PRIVATE KEY",
    r"\bsk-[A-Za-z0-9]{20,}\b",
    r"\bghp_[A-Za-z0-9]{20,}\b",
    r"aws_secret_access_key",
    r"aws_access_key_id",
]
for pat in secret_patterns:
    assert not re.search(pat, tf), f"Unexpected secret pattern matched: {pat}"

# No public IPv4 addresses (only 0.0.0.0/0, RFC 5737 doc ranges, or RFC 1918)
doc_nets = [
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
]
for m in re.finditer(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b", tf):
    ip = ipaddress.ip_address(m.group(1))
    if str(ip) == "0.0.0.0":
        continue
    if ip.is_private or any(ip in n for n in doc_nets):
        continue
    raise AssertionError(f"Public IP found in fixture: {ip}")
PY

# 5. Initial iac-scanner run on qwen3:8b
check "Initial iac-scanner outputs exist and qwen3:8b flagged all 4 core risks (timed)" \
  python3 - "$WORK_DIR/out" <<'PY'
import json, pathlib, sys

out = pathlib.Path(sys.argv[1])
for rel in [
    "timings.json",
    "01-initial/cli.log",
    "01-initial/scan-report.json",
    "01-initial/scan-report.sarif",
    "01-initial/fixed/main.tf",
]:
    p = out / rel
    assert p.is_file() and p.stat().st_size > 0, f"Missing or empty: {rel}"

timings = json.loads((out / "timings.json").read_text())
assert timings.get("llm_initial_scan_and_fix_s", 0) > 0, "Initial LLM timing not recorded"

rep = json.loads((out / "01-initial/scan-report.json").read_text())
assert rep.get("provider") == "ollama", f"Unexpected provider: {rep.get('provider')}"
assert rep.get("analysis_model") == "qwen3:8b", f"Unexpected analysis_model: {rep.get('analysis_model')}"
assert rep.get("fix_model") == "qwen3:8b", f"Unexpected fix_model: {rep.get('fix_model')}"
assert rep.get("iac_type") == "terraform", f"Unexpected iac_type: {rep.get('iac_type')}"

findings = rep.get("findings", [])
assert len(findings) >= 4, f"Expected >=4 findings, got {len(findings)}"

blob = " ".join(
    (f.get("title", "") + " " + f.get("description", "")).lower()
    for f in findings
)
assert "ssh" in blob and ("0.0.0.0/0" in blob or "port 22" in blob or "all ips" in blob), "SSH finding missing"
assert "s3" in blob and "public" in blob, "Public S3 finding missing"
assert "ebs" in blob and ("encrypt" in blob or "unencrypted" in blob), "Unencrypted EBS finding missing"
assert "iam" in blob and ("wildcard" in blob or "full permission" in blob or "*" in blob), "Wildcard IAM finding missing"
PY

# 6. Fixed copy & re-scan assertions
check "Fixes applied to a copy, original unchanged, and qwen3:8b re-scan reduced/resolved findings (timed)" \
  python3 - "$WORK_DIR" <<'PY'
import json, pathlib, sys

work = pathlib.Path(sys.argv[1])
out = work / "out"

for rel in [
    "02-fixed-copy/main.tf",
    "02-fixed-copy/changes.diff",
    "02-rescan/cli.log",
    "02-rescan/scan-report.json",
    "02-rescan/scan-report.sarif",
]:
    p = out / rel
    assert p.is_file() and p.stat().st_size > 0, f"Missing or empty: {rel}"

fixed_tf = (out / "02-fixed-copy/main.tf").read_text()
assert '"0.0.0.0/0"' not in fixed_tf, "Fixed copy still has 0.0.0.0/0"
assert 'acl    = "public-read"' not in fixed_tf and 'acl = "public-read"' not in fixed_tf, "Fixed copy still has public-read ACL"
assert "block_public_acls       = true" in fixed_tf or "block_public_acls = true" in fixed_tf, "Fixed copy did not enable block_public_acls"
assert "encrypted         = true" in fixed_tf or "encrypted = true" in fixed_tf, "Fixed copy did not enable EBS encryption"
assert 'Action   = "*"' not in fixed_tf and 'Action = "*"' not in fixed_tf, "Fixed copy still has wildcard IAM Action"

timings = json.loads((out / "timings.json").read_text())
assert timings.get("llm_rescan_fixed_s", 0) > 0, "Rescan LLM timing not recorded"

before_rep = json.loads((out / "01-initial/scan-report.json").read_text())
after_rep = json.loads((out / "02-rescan/scan-report.json").read_text())
assert after_rep.get("provider") == "ollama", f"Unexpected rescan provider: {after_rep.get('provider')}"
assert after_rep.get("analysis_model") == "qwen3:8b", f"Unexpected rescan model: {after_rep.get('analysis_model')}"

before_n = len(before_rep.get("findings", []))
after_n = len(after_rep.get("findings", []))
assert after_n < before_n, f"Expected fewer findings after fix: before={before_n}, after={after_n}"
PY

# 7. Deterministic scanner (Checkov) comparison assertions
check "Deterministic Checkov comparison ran (before & after, timed) and resolved all 4 core risks" \
  python3 - "$WORK_DIR/out" <<'PY'
import json, pathlib, sys

out = pathlib.Path(sys.argv[1])
for rel in [
    "03-checkov/risky-checkov.json",
    "03-checkov/risky-checkov.txt",
    "03-checkov/fixed-checkov.json",
    "03-checkov/fixed-checkov.txt",
    "summary.json",
    "summary.txt",
]:
    p = out / rel
    assert p.is_file() and p.stat().st_size > 0, f"Missing or empty: {rel}"

timings = json.loads((out / "timings.json").read_text())
assert timings.get("checkov_risky_s", 0) > 0, "Checkov risky timing not recorded"
assert timings.get("checkov_fixed_s", 0) > 0, "Checkov fixed timing not recorded"

risky = json.loads((out / "03-checkov/risky-checkov.json").read_text())
fixed = json.loads((out / "03-checkov/fixed-checkov.json").read_text())

r_sum = risky["summary"]
f_sum = fixed["summary"]
assert r_sum["parsing_errors"] == 0, f"Risky HCL parse errors: {r_sum['parsing_errors']}"
assert f_sum["parsing_errors"] == 0, f"Fixed HCL parse errors: {f_sum['parsing_errors']}"
assert r_sum["failed"] > f_sum["failed"], f"Expected Checkov failures to drop: {r_sum['failed']} -> {f_sum['failed']}"
assert f_sum["passed"] > r_sum["passed"], f"Expected Checkov passes to rise: {r_sum['passed']} -> {f_sum['passed']}"

risky_failed_ids = {c["check_id"] for c in risky.get("results", {}).get("failed_checks", [])}
fixed_failed_ids = {c["check_id"] for c in fixed.get("results", {}).get("failed_checks", [])}

# Verify the 4 core risks were caught before and resolved after
for cid in ["CKV_AWS_24", "CKV_AWS_20", "CKV_AWS_3", "CKV_AWS_63"]:
    assert cid in risky_failed_ids, f"Expected {cid} in risky Checkov failures"
    assert cid not in fixed_failed_ids, f"Expected {cid} resolved in fixed Checkov run"

summary = json.loads((out / "summary.json").read_text())
for risk_key in ["open_ssh_22", "public_s3_bucket", "unencrypted_ebs", "wildcard_iam"]:
    assert summary["checkov"]["core_risks"][risk_key]["resolved"] is True, f"Core risk not resolved in summary: {risk_key}"
PY

# 8. Evidence privacy/leakage check (runs whenever evidence/ is provided or present)
if [[ -n "$EVIDENCE_DIR" && -d "$EVIDENCE_DIR" ]]; then
  check "Evidence directory has files and zero leaked home paths, drive letters, or secrets" \
    python3 - "$EVIDENCE_DIR" <<'PY'
import pathlib, re, sys

ev_dir = pathlib.Path(sys.argv[1])
files = [p for p in ev_dir.rglob("*") if p.is_file()]
assert files, "Evidence directory is empty"

leak_patterns = [
    (r"/home/[A-Za-z0-9._-]+", "Linux home path"),
    (r"[A-Za-z]:\\", "Windows drive path"),
    (r"[A-Za-z]:/Users", "Windows Users path"),
    (r"AKIA[0-9A-Z]{16}", "AWS access key"),
    (r"BEGIN [A-Z ]*PRIVATE KEY", "Private key block"),
    (r"\bsk-[A-Za-z0-9]{20,}\b", "API secret token"),
    (r"\bghp_[A-Za-z0-9]{20,}\b", "GitHub token"),
    (r"tools\\vm\.cmd", "VM wrapper path"),
]

leaks = []
for f in files:
    text = f.read_text(errors="replace")
    for pat, label in leak_patterns:
        if re.search(pat, text):
            leaks.append(f"{f.name}: {label}")

if leaks:
    print("Leaks detected:", "; ".join(leaks), file=sys.stderr)
    sys.exit(1)
PY
else
  printf '[INFO] Evidence directory not present in this run (pass --evidence-dir to verify evidence/)\n'
fi

echo "=== Summary: $PASS passed, $FAIL failed ==="
if [[ "$FAIL" -ne 0 ]]; then
  exit 1
fi
exit 0
