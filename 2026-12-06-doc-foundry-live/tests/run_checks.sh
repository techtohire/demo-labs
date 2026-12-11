#!/usr/bin/env bash
set -euo pipefail

# Hands-on verification checks for the DOC-foundry live-lab demo.
# Usage: bash tests/run_checks.sh [WORK_DIR]
# Defaults to ~/swarm-doc.

WORK_DIR="${1:-$HOME/swarm-doc}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$WORK_DIR/app"
VENV_DIR="$WORK_DIR/venv"
OUT_DIR="$WORK_DIR/out"

if [ -d "$WORK_DIR/lab/fixtures" ]; then
  FIXTURES_DIR="$WORK_DIR/lab/fixtures"
elif [ -d "$SCRIPT_DIR/../lab/fixtures" ]; then
  FIXTURES_DIR="$(cd "$SCRIPT_DIR/../lab/fixtures" && pwd)"
else
  echo "[FAIL] Could not locate lab/fixtures directory." >&2
  exit 1
fi

if [ -f "$WORK_DIR/lab/requirements.lock" ]; then
  LOCK_FILE="$WORK_DIR/lab/requirements.lock"
elif [ -f "$SCRIPT_DIR/../lab/requirements.lock" ]; then
  LOCK_FILE="$(cd "$SCRIPT_DIR/../lab" && pwd)/requirements.lock"
else
  LOCK_FILE=""
fi

PASS_COUNT=0
pass() {
  PASS_COUNT=$((PASS_COUNT + 1))
  echo "[PASS] $1"
}

fail() {
  echo "[FAIL] $1" >&2
  exit 1
}

DISPLAY_DIR="${WORK_DIR/#$HOME/\~}"
echo "=== DOC-foundry Live-Lab Verification Checks ==="
echo "WORK_DIR=$DISPLAY_DIR"

# ---------------------------------------------------------------------------
# 1. Scratch-dir hygiene & required output artifacts
# ---------------------------------------------------------------------------
if [ -e "$HOME/doc-lab" ]; then
  fail "~/doc-lab must NOT exist (reserved for on-camera recording)"
fi
pass "Guardrail: ~/doc-lab does not exist"

REQUIRED_FILES=(
  versions.txt
  demo_run.log
  approval_gate.log
  evals.log
  prompts.jsonl
  timings.json
  initial_brittle_rule.yml
  hardened_rule.yml
  rule.diff
  proof.json
  report.md
  deploy-record.json
  bundle_dir.txt
)
for f in "${REQUIRED_FILES[@]}"; do
  [ -s "$OUT_DIR/$f" ] || fail "Missing or empty output artifact: $OUT_DIR/$f"
done
pass "All ${#REQUIRED_FILES[@]} expected artifacts exist and are non-empty in out/"

# ---------------------------------------------------------------------------
# 2. Recorded upstream commit, tool & package versions match installed env
# ---------------------------------------------------------------------------
[ -d "$APP_DIR/.git" ] || fail "Missing git repo at $APP_DIR"
[ -x "$VENV_DIR/bin/python" ] || fail "Missing virtualenv python at $VENV_DIR/bin/python"

"$VENV_DIR/bin/python" - "$APP_DIR" "$VENV_DIR" "$OUT_DIR/versions.txt" "$LOCK_FILE" <<'PY'
import subprocess
import sys
from pathlib import Path

app_dir, venv_dir, versions_path, lock_path = sys.argv[1:5]
lines = [l.strip() for l in Path(versions_path).read_text(encoding="utf-8").splitlines() if l.strip()]

kv = {}
pkgs = {}
for line in lines:
    if "==" in line:
        name, ver = line.split("==", 1)
        pkgs[name.lower()] = (name, ver)
    elif "=" in line:
        k, v = line.split("=", 1)
        kv[k] = v

actual_commit = subprocess.check_output(["git", "-C", app_dir, "rev-parse", "HEAD"], text=True).strip()
assert kv.get("upstream_commit") == actual_commit, f"upstream_commit mismatch: {kv.get('upstream_commit')} != {actual_commit}"

actual_py = subprocess.check_output([f"{venv_dir}/bin/python", "--version"], text=True).strip()
assert kv.get("python") == actual_py, f"python mismatch: {kv.get('python')} != {actual_py}"

actual_ollama = subprocess.check_output(["ollama", "--version"], stderr=subprocess.STDOUT, text=True).strip()
assert kv.get("ollama") == actual_ollama, f"ollama mismatch: {kv.get('ollama')} != {actual_ollama}"

assert kv.get("ollama_model") == "qwen3:8b", f"unexpected ollama_model: {kv.get('ollama_model')}"
assert kv.get("ollama_host") == "http://127.0.0.1:11434", f"unexpected ollama_host: {kv.get('ollama_host')}"

freeze_out = subprocess.check_output([f"{venv_dir}/bin/pip", "freeze"], text=True)
installed = {}
for line in freeze_out.splitlines():
    if "==" in line:
        n, v = line.strip().split("==", 1)
        installed[n.lower()] = v

assert len(pkgs) >= 5, f"Expected >=5 pinned packages in versions.txt, got {len(pkgs)}"
for low, (orig, ver) in pkgs.items():
    assert installed.get(low) == ver, f"Installed {orig} mismatch: recorded {ver}, installed {installed.get(low)}"

if lock_path and Path(lock_path).is_file():
    locked = {}
    for line in Path(lock_path).read_text(encoding="utf-8").splitlines():
        if "==" in line and not line.strip().startswith("#"):
            n, v = line.strip().split("==", 1)
            locked[n.lower()] = v
    for low, (orig, ver) in pkgs.items():
        assert locked.get(low) == ver, f"Lockfile {orig} mismatch: recorded {ver}, lockfile {locked.get(low)}"

print(f"Verified commit={actual_commit[:12]}, {actual_py}, {actual_ollama}, {len(pkgs)} pinned Python packages")
PY
pass "Recorded upstream commit, Python, Ollama, and pinned package versions match installed environment"

# ---------------------------------------------------------------------------
# 3. Local Ollama 127.0.0.1:11434 qwen3:8b used, zero cloud API keys
# ---------------------------------------------------------------------------
curl -sf http://127.0.0.1:11434/api/tags | grep -q '"qwen3:8b"' || fail "Local Ollama 127.0.0.1:11434 does not list qwen3:8b"

if [ -n "${ANTHROPIC_API_KEY:-}" ] || [ -n "${OPENAI_API_KEY:-}" ]; then
  fail "Cloud API key env var is set in test environment"
fi

"$VENV_DIR/bin/python" - "$OUT_DIR/timings.json" "$OUT_DIR/prompts.jsonl" "$OUT_DIR/proof.json" "$OUT_DIR" <<'PY'
import json
import re
import sys
from pathlib import Path

timings_path, prompts_path, proof_path, out_dir = sys.argv[1:5]
timings = json.loads(Path(timings_path).read_text(encoding="utf-8"))
proof = json.loads(Path(proof_path).read_text(encoding="utf-8"))
prompt_lines = [json.loads(l) for l in Path(prompts_path).read_text(encoding="utf-8").splitlines() if l.strip()]

assert timings["ollama_host"] == "http://127.0.0.1:11434", f"Bad ollama_host: {timings['ollama_host']}"
assert timings["model"] == "qwen3:8b", f"Bad model: {timings['model']}"
assert timings["think"] is False, f"Expected think=False, got {timings['think']}"
assert len(timings["calls"]) >= 4, f"Expected >=4 live LLM calls, got {len(timings['calls'])}"
assert len(prompt_lines) == len(timings["calls"]), "prompts.jsonl count does not match timings.json"
assert timings["llm_total_s"] > 0 and timings["pipeline_wall_s"] > 0, "Timings must be positive"
assert proof.get("mode") == "ollama", f"Expected proof mode=ollama, got {proof.get('mode')}"

for c in timings["calls"]:
    assert c["model"] == "qwen3:8b", f"Unexpected call model: {c}"
    assert c["cached"] is False, f"Expected uncached live call: {c}"
    assert c["elapsed_s"] > 0, f"Non-positive elapsed_s: {c}"

for p in prompt_lines:
    assert p["model"] == "qwen3:8b" and p["cached"] is False, f"Unexpected prompt log entry: {p.get('tag')}"

secret_re = re.compile(r"(sk-ant-[A-Za-z0-9_-]{10,}|sk-proj-[A-Za-z0-9_-]{10,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})")
for f in Path(out_dir).iterdir():
    if f.is_file():
        txt = f.read_text(encoding="utf-8", errors="ignore")
        assert not secret_re.search(txt), f"Potential secret/API key found in {f.name}"

print(f"Verified {len(timings['calls'])} uncached live qwen3:8b calls (llm_total_s={timings['llm_total_s']}s, wall={timings['pipeline_wall_s']}s)")
PY
pass "Local Ollama 127.0.0.1:11434 qwen3:8b verified with uncached timings and zero cloud API keys"

# ---------------------------------------------------------------------------
# 4. Brittle vs Hardened Sigma rule detection + convergence proof
# ---------------------------------------------------------------------------
"$VENV_DIR/bin/python" - "$APP_DIR" "$OUT_DIR/initial_brittle_rule.yml" "$OUT_DIR/hardened_rule.yml" "$FIXTURES_DIR/synthetic_events.json" "$OUT_DIR/proof.json" <<'PY'
import json
import sys
from pathlib import Path
import yaml

app_dir, brittle_p, hardened_p, events_p, proof_p = sys.argv[1:6]
sys.path.insert(0, app_dir)
from src.engine import evaluate

brittle = yaml.safe_load(Path(brittle_p).read_text(encoding="utf-8"))
hardened = yaml.safe_load(Path(hardened_p).read_text(encoding="utf-8"))
events = json.loads(Path(events_p).read_text(encoding="utf-8"))
proof = json.loads(Path(proof_p).read_text(encoding="utf-8"))

b_pos = [evaluate(brittle["detection"], e) for e in events["positives"]]
b_neg = [evaluate(brittle["detection"], e) for e in events["negatives"]]
b_adv = [evaluate(brittle["detection"], e) for e in events["adversarial_renamed"]]

h_pos = [evaluate(hardened["detection"], e) for e in events["positives"]]
h_neg = [evaluate(hardened["detection"], e) for e in events["negatives"]]
h_adv = [evaluate(hardened["detection"], e) for e in events["adversarial_renamed"]]

assert all(b_pos) and not any(b_neg), f"Brittle rule baseline failed: pos={b_pos} neg={b_neg}"
assert sum(b_adv) < len(b_adv), f"Brittle rule was expected to miss renamed-binary mutations: adv={b_adv}"
assert all(h_pos) and not any(h_neg), f"Hardened rule baseline/FP failed: pos={h_pos} neg={h_neg}"
assert all(h_adv), f"Hardened rule missed renamed-binary mutations: adv={h_adv}"

conv = proof.get("convergence", [])
assert len(conv) >= 2, f"Expected >=2 convergence rounds, got {len(conv)}"
assert conv[0]["verdict"] == "brittle" and conv[0]["battery_evaded"] > 0 and conv[0]["outcome"] == "repair", f"Unexpected round 1: {conv[0]}"
last = conv[-1]
assert last["verdict"] == "real-coverage" and last["battery_evaded"] == 0 and last["fp"] == 0 and last["fn"] == 0 and last["outcome"] == "converged", f"Unexpected final round: {last}"

print(
    f"Brittle: pos={sum(b_pos)}/{len(b_pos)} fp={sum(b_neg)}/{len(b_neg)} renamed={sum(b_adv)}/{len(b_adv)} | "
    f"Hardened: pos={sum(h_pos)}/{len(h_pos)} fp={sum(h_neg)}/{len(h_neg)} renamed={sum(h_adv)}/{len(h_adv)} | "
    f"Convergence rounds={len(conv)} ({conv[0]['verdict']} -> {last['verdict']})"
)
PY
pass "Brittle rule misses renamed binaries; hardened rule catches original + renamed with 0 FP and converged proof"

# ---------------------------------------------------------------------------
# 5. Deployment approval gate (unapproved refused, wrong hash refused, bound hash accepted)
# ---------------------------------------------------------------------------
TMP_BUNDLE="$(mktemp -d)"
trap 'rm -rf "$TMP_BUNDLE"' EXIT
BUNDLE_DIR="$(cat "$OUT_DIR/bundle_dir.txt")"
[ -d "$BUNDLE_DIR" ] || fail "Bundle directory from bundle_dir.txt does not exist: $BUNDLE_DIR"
cp -r "$BUNDLE_DIR"/. "$TMP_BUNDLE"/
rm -f "$TMP_BUNDLE/deploy-record.json"

"$VENV_DIR/bin/python" - "$APP_DIR" "$TMP_BUNDLE" "$OUT_DIR/proof.json" "$OUT_DIR/deploy-record.json" "$OUT_DIR/approval_gate.log" <<'PY'
import json
import sys
from pathlib import Path

app_dir, tmp_bundle, proof_p, record_p, gate_log_p = sys.argv[1:6]
sys.path.insert(0, app_dir)
from src import governance, mcp_server
from src.state import GateDecision

proof = json.loads(Path(proof_p).read_text(encoding="utf-8"))
saved_record = json.loads(Path(record_p).read_text(encoding="utf-8"))
gate_log = Path(gate_log_p).read_text(encoding="utf-8")

gate = GateDecision(**proof["gate"])
content_hash = proof["content_hash"]
assert content_hash.startswith("sha256:") and len(content_hash) == 71, f"Invalid content_hash: {content_hash}"
assert gate.tier == "HUMAN_REQUIRED" and gate.requires_human is True, f"Unexpected gate decision: {gate}"

# 5a. Unapproved deploy refused
try:
    mcp_server.deploy_detection(tmp_bundle, token=None, approver="agent")
    raise AssertionError("Unapproved deploy unexpectedly succeeded")
except mcp_server.EgressDenied:
    pass

# 5b. Wrong-hash token refused
wrong_token = governance.issue_approval(gate, "sha256:" + "0" * 64, "soc-lead")
try:
    mcp_server.deploy_detection(tmp_bundle, token=wrong_token, approver="soc-lead")
    raise AssertionError("Mismatched-hash token unexpectedly succeeded")
except mcp_server.EgressDenied:
    pass

# 5c. Exact-hash bound token accepted
valid_token = governance.issue_approval(gate, content_hash, "soc-lead")
live_record = mcp_server.deploy_detection(tmp_bundle, token=valid_token, approver="soc-lead")
assert live_record["content_hash"] == content_hash
assert live_record["approver"] == "soc-lead"
assert live_record["gate_tier"] == "HUMAN_REQUIRED"

# 5d. Saved deploy-record.json and approval_gate.log match
assert saved_record["content_hash"] == content_hash, "deploy-record.json hash mismatch"
assert saved_record["approver"] == "soc-lead", "deploy-record.json approver mismatch"
assert saved_record["gate_tier"] == "HUMAN_REQUIRED", "deploy-record.json tier mismatch"
for expected_marker in (
    "[PASS] Unapproved deploy REFUSED",
    "[PASS] Mismatched-hash approval REFUSED",
    "[PASS] Bound human approval ACCEPTED",
):
    assert expected_marker in gate_log, f"Missing marker in approval_gate.log: {expected_marker}"

print(f"Gate verified live & in artifacts for {content_hash[:23]}... (tier={gate.tier})")
PY
pass "Deployment approval gate refuses unapproved & wrong-hash tokens and accepts hash-bound approval"

# ---------------------------------------------------------------------------
# 6. Deterministic evals pass live
# ---------------------------------------------------------------------------
EVAL_OUT="$(cd "$APP_DIR" && "$VENV_DIR/bin/python" src/run.py --evals 2>&1)"
echo "$EVAL_OUT" | grep -qE '^Ran [0-9]+ tests' || fail "Live --evals did not report test count"
echo "$EVAL_OUT" | tail -n 5 | grep -qx 'OK' || fail "Live --evals did not end with OK"
grep -qx 'OK' "$OUT_DIR/evals.log" || fail "Recorded evals.log did not end with OK"
EVAL_SUMMARY="$(echo "$EVAL_OUT" | grep -E '^Ran [0-9]+ tests')"
pass "Deterministic evals passed live ($EVAL_SUMMARY)"

# ---------------------------------------------------------------------------
# 7. Listening services bound to 127.0.0.1 only
# ---------------------------------------------------------------------------
SS_OUT="$(ss -tlnp 2>/dev/null || ss -tln)"
echo "$SS_OUT" | grep -qE '127\.0\.0\.1:11434\b' || fail "Ollama is not listening on 127.0.0.1:11434"
if echo "$SS_OUT" | grep -E '(:11434)\b' | grep -qvE '127\.0\.0\.1:11434\b'; then
  fail "Ollama is listening on a non-loopback address!"
fi
if echo "$SS_OUT" | grep -iE '(python|uvicorn|fastmcp|doc-foundry)' | grep -qvE '(127\.0\.0\.1|\[::1\]):'; then
  fail "A Python/DOC-foundry listener is bound to a non-loopback address!"
fi
pass "Ollama (127.0.0.1:11434) and lab services bound to loopback only"

# ---------------------------------------------------------------------------
# 8. Fixtures contain only RFC 5737 IPs, fake hostnames, no drive letters, no secrets
# ---------------------------------------------------------------------------
"$VENV_DIR/bin/python" - "$FIXTURES_DIR" <<'PY'
import ipaddress
import json
import re
import sys
from pathlib import Path

fixtures_dir = Path(sys.argv[1])
rfc5737 = [
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
]
ip_re = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
drive_re = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:\\")
secret_re = re.compile(r"(sk-ant-|sk-proj-|ghp_|AKIA[0-9A-Z]{16}|BEGIN [A-Z ]*PRIVATE KEY)", re.I)

found_ips = set()
files = sorted(p for p in fixtures_dir.iterdir() if p.is_file())
assert files, "No fixture files found"

for f in files:
    txt = f.read_text(encoding="utf-8")
    assert not drive_re.search(txt), f"Windows drive letter found in fixture {f.name}"
    assert not secret_re.search(txt), f"Secret-like pattern found in fixture {f.name}"
    for m in ip_re.findall(txt):
        addr = ipaddress.ip_address(m)
        assert any(addr in net for net in rfc5737), f"Non-RFC-5737 IP {addr} found in fixture {f.name}"
        found_ips.add(str(addr))

assert found_ips, "Expected at least one RFC 5737 IP in fixtures"

events = json.loads((fixtures_dir / "synthetic_events.json").read_text(encoding="utf-8"))
hostnames = set()
for group in ("positives", "negatives", "adversarial_renamed"):
    for ev in events[group]:
        h = ev.get("Hostname", "")
        assert h.endswith(".lab.internal"), f"Non-fake hostname in synthetic_events.json: {h}"
        hostnames.add(h)

print(f"Scanned {len(files)} fixture files: RFC 5737 IPs={sorted(found_ips)}, hostnames={sorted(hostnames)}")
PY
pass "Fixtures contain only RFC 5737 IPs, fake *.lab.internal hostnames, zero drive letters, zero secrets"

echo "=== ALL $PASS_COUNT CHECKS PASSED ==="
