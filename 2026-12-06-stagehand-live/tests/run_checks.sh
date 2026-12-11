#!/usr/bin/env bash
# Hands-on verification suite for the Stagehand NetOps Firewall Audit live lab.
# Run from the lab root directory (e.g. ~/swarm-stagehand):
#   bash tests/run_checks.sh          # verify existing out/ (runs demo if missing)
#   bash tests/run_checks.sh --rerun  # force a fresh lab/run_demo.sh run first

set -uo pipefail

RERUN=0
if [[ "${1:-}" == "--rerun" ]]; then
  RERUN=1
fi

PASS_COUNT=0
FAIL_COUNT=0
CHECK_SERVER_PID=""

cleanup() {
  if [[ -n "${CHECK_SERVER_PID}" ]] && kill -0 "${CHECK_SERVER_PID}" 2>/dev/null; then
    kill "${CHECK_SERVER_PID}" 2>/dev/null || true
    wait "${CHECK_SERVER_PID}" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

pass() {
  PASS_COUNT=$((PASS_COUNT + 1))
  printf 'PASS: %s\n' "$1"
}

fail() {
  FAIL_COUNT=$((FAIL_COUNT + 1))
  printf 'FAIL: %s\n' "$1"
}

echo "=== Stagehand NetOps Live-Lab Verification Checks ==="

# 1. Workspace layout check (relative paths only)
if [[ -f "lab/run_demo.sh" && -f "lab/fw_gui_server.py" && -f "lab/stagehand_audit.py" && -f "lab/requirements.txt" && -d "lab/fixtures" ]]; then
  pass "Lab directory structure present under current working directory"
else
  fail "Missing required lab/ files; run from lab root directory"
  echo "SUMMARY: ${PASS_COUNT} passed, ${FAIL_COUNT} failed"
  exit 1
fi

# 2. Ensure ~/stagehand-lab does NOT exist in the vee em
if [[ ! -e "${HOME}/stagehand-lab" ]]; then
  pass "On-camera install directory does not exist (reserved for live recording)"
else
  fail "Found unexpected stagehand-lab directory in user home"
fi

# 3. Run lab/run_demo.sh if requested or if any required output artifact is missing
REQUIRED_OUTS=(
  "out/nat_rules.csv"
  "out/firewall_rules.csv"
  "out/ollama_audit.jsonl"
  "out/run_summary.json"
  "out/versions.txt"
)
MISSING_OUT=0
for f in "${REQUIRED_OUTS[@]}"; do
  if [[ ! -s "${f}" ]]; then
    MISSING_OUT=1
    break
  fi
done

if [[ "${RERUN}" -eq 1 || "${MISSING_OUT}" -eq 1 ]]; then
  echo "[checks] Running lab/run_demo.sh end-to-end..."
  if bash lab/run_demo.sh; then
    pass "lab/run_demo.sh completed with exit code 0"
  else
    fail "lab/run_demo.sh exited with non-zero status"
  fi
else
  pass "Existing out/ artifacts present from completed lab/run_demo.sh run"
fi

ALL_OUTS_OK=1
for f in "${REQUIRED_OUTS[@]}"; do
  if [[ ! -s "${f}" ]]; then
    fail "Missing or empty output artifact: ${f}"
    ALL_OUTS_OK=0
  fi
done
if [[ "${ALL_OUTS_OK}" -eq 1 ]]; then
  pass "All 5 required output artifacts exist and are non-empty"
fi

# 4. Pinned & installed versions check (Stagehand, Chrome, Ollama qwen3:8b)
if [[ -x ".venv/bin/python" ]]; then
  if .venv/bin/python - <<'PY'
import importlib.metadata
import json
import subprocess
import sys
from pathlib import Path
import urllib.request

req_lines = [
    ln.strip() for ln in Path("lab/requirements.txt").read_text(encoding="utf-8").splitlines()
    if ln.strip() and not ln.strip().startswith("#")
]
if not req_lines:
    print("lab/requirements.txt has no requirements", file=sys.stderr)
    sys.exit(1)

pinned = {}
for ln in req_lines:
    if "==" not in ln:
        print(f"Unpinned requirement in lab/requirements.txt: {ln}", file=sys.stderr)
        sys.exit(1)
    pkg, ver = ln.split("==", 1)
    pinned[pkg.strip().lower()] = ver.strip()

if "stagehand" not in pinned:
    print("stagehand not pinned in lab/requirements.txt", file=sys.stderr)
    sys.exit(1)

recorded = {}
for ln in Path("out/versions.txt").read_text(encoding="utf-8").splitlines():
    if "=" in ln:
        k, v = ln.split("=", 1)
        recorded[k.strip()] = v.strip()

for pkg in ("stagehand", "pydantic", "httpx", "browserbase", "websockets"):
    installed = importlib.metadata.version(pkg)
    if pinned.get(pkg) != installed:
        print(f"Pin mismatch for {pkg}: pinned={pinned.get(pkg)} installed={installed}", file=sys.stderr)
        sys.exit(1)
    if recorded.get(pkg) != installed:
        print(f"Recorded version mismatch for {pkg}: recorded={recorded.get(pkg)} installed={installed}", file=sys.stderr)
        sys.exit(1)

chrome_ver = subprocess.check_output(["google-chrome-stable", "--version"], stderr=subprocess.DEVNULL, text=True).strip()
if recorded.get("google_chrome") != chrome_ver:
    print(f"Chrome version mismatch: recorded={recorded.get('google_chrome')} installed={chrome_ver}", file=sys.stderr)
    sys.exit(1)

ollama_ver = subprocess.check_output(["ollama", "--version"], stderr=subprocess.DEVNULL, text=True).strip().splitlines()[-1].strip()
if recorded.get("ollama") != ollama_ver:
    print(f"Ollama version mismatch: recorded={recorded.get('ollama')} installed={ollama_ver}", file=sys.stderr)
    sys.exit(1)

if recorded.get("ollama_model") != "qwen3:8b":
    print(f"Unexpected recorded ollama_model: {recorded.get('ollama_model')}", file=sys.stderr)
    sys.exit(1)

with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=10) as resp:
    tags = json.loads(resp.read().decode("utf-8"))
models = [m.get("name") for m in tags.get("models", [])]
if "qwen3:8b" not in models:
    print(f"qwen3:8b not found in local Ollama models: {models}", file=sys.stderr)
    sys.exit(1)
PY
  then
    pass "Pinned versions in lab/requirements.txt and out/versions.txt match installed Stagehand, Chrome, and Ollama qwen3:8b"
  else
    fail "Version check failed (Stagehand / Chrome / Ollama qwen3:8b mismatch)"
  fi
else
  fail "Virtual environment .venv/bin/python not found"
fi

# 5. Loopback-only binding check (127.0.0.1 only, never 0.0.0.0 or *)
OLLAMA_BINDS=$(ss -tlnH "sport = :11434" | awk '{print $4}')
if [[ -n "${OLLAMA_BINDS}" ]] && ! printf '%s\n' "${OLLAMA_BINDS}" | grep -Eq '^(0\.0\.0\.0|\*|\[::\]):'; then
  if printf '%s\n' "${OLLAMA_BINDS}" | grep -Eq '^127\.0\.0\.1:11434$'; then
    pass "Ollama binds strictly to 127.0.0.1:11434"
  else
    fail "Ollama not listening on 127.0.0.1:11434 (found: ${OLLAMA_BINDS})"
  fi
else
  fail "Ollama listening check failed or wildcard bind detected (${OLLAMA_BINDS:-none})"
fi

CHECK_PORT=18089
.venv/bin/python lab/fw_gui_server.py --port "${CHECK_PORT}" --fixtures-dir lab/fixtures >/dev/null 2>&1 &
CHECK_SERVER_PID=$!
HEALTH_OK=0
for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:${CHECK_PORT}/health" >/dev/null 2>&1; then
    HEALTH_OK=1
    break
  fi
  sleep 0.2
done

if [[ "${HEALTH_OK}" -eq 1 ]]; then
  FW_BINDS=$(ss -tlnH "sport = :${CHECK_PORT}" | awk '{print $4}')
  if [[ "${FW_BINDS}" == "127.0.0.1:${CHECK_PORT}" ]]; then
    pass "Synthetic firewall GUI binds strictly to 127.0.0.1:${CHECK_PORT} (no 0.0.0.0/* bind)"
  else
    fail "Firewall GUI bind mismatch: expected 127.0.0.1:${CHECK_PORT}, got '${FW_BINDS:-none}'"
  fi

  # Verify auth gate on live loopback server
  UNAUTH_CODE=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:${CHECK_PORT}/nat")
  BADLOGIN_CODE=$(curl -s -o /dev/null -w '%{http_code}' -X POST -d "username=netops&password=wrong-password" "http://127.0.0.1:${CHECK_PORT}/login")
  if [[ "${UNAUTH_CODE}" == "302" && "${BADLOGIN_CODE}" == "401" ]]; then
    pass "Firewall GUI enforces session auth (/nat->302 unauthenticated, bad login->401)"
  else
    fail "Firewall GUI auth gate unexpected responses (/nat=${UNAUTH_CODE}, bad login=${BADLOGIN_CODE})"
  fi
else
  fail "Temporary firewall GUI health check failed on 127.0.0.1:${CHECK_PORT}"
fi

kill "${CHECK_SERVER_PID}" 2>/dev/null || true
wait "${CHECK_SERVER_PID}" 2>/dev/null || true
CHECK_SERVER_PID=""

# 6. Fixture hygiene check: RFC 5737 / RFC 1918 / loopback / 0.0.0.0/0 only, no public IPs or real secrets
if python3 - <<'PY'
import ipaddress
import json
import re
import sys
from pathlib import Path

allowed_nets = [
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
]

ip_re = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}(?:/\d{1,2})?\b")
secret_re = re.compile(r"(?:sk-[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,}|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})")

fixtures_dir = Path("lab/fixtures")
auth_cfg = json.loads((fixtures_dir / "auth.json").read_text(encoding="utf-8"))
if auth_cfg.get("appliance", {}).get("bind_host") != "127.0.0.1":
    print("auth.json bind_host is not 127.0.0.1", file=sys.stderr)
    sys.exit(1)
if not str(auth_cfg.get("appliance", {}).get("hostname", "")).endswith(".example.invalid"):
    print("auth.json hostname must end with .example.invalid", file=sys.stderr)
    sys.exit(1)

for path in sorted(fixtures_dir.iterdir()):
    if not path.is_file():
        continue
    text = path.read_text(encoding="utf-8")
    if secret_re.search(text):
        print(f"Potential secret or email found in {path.name}", file=sys.stderr)
        sys.exit(1)
    for match in ip_re.findall(text):
        if match == "0.0.0.0/0":
            continue
        if "/" in match:
            net = ipaddress.ip_network(match, strict=False)
            if not any(net.subnet_of(a) for a in allowed_nets):
                print(f"Disallowed CIDR {match} in {path.name}", file=sys.stderr)
                sys.exit(1)
        else:
            addr = ipaddress.ip_address(match)
            if not any(addr in a for a in allowed_nets):
                print(f"Disallowed IP {match} in {path.name}", file=sys.stderr)
                sys.exit(1)
PY
then
  pass "All fixtures use only RFC 5737 / RFC 1918 / loopback / 0.0.0.0/0 IPs and contain no public IPs or real secrets"
else
  fail "Fixture IP or secret hygiene check failed"
fi

# 7. Exact CSV match assertions
if diff -u lab/fixtures/expected_nat.csv out/nat_rules.csv >/dev/null 2>&1; then
  pass "out/nat_rules.csv matches lab/fixtures/expected_nat.csv 100% exactly"
else
  fail "out/nat_rules.csv does NOT match lab/fixtures/expected_nat.csv"
  diff -u lab/fixtures/expected_nat.csv out/nat_rules.csv || true
fi

if diff -u lab/fixtures/expected_firewall.csv out/firewall_rules.csv >/dev/null 2>&1; then
  pass "out/firewall_rules.csv matches lab/fixtures/expected_firewall.csv 100% exactly"
else
  fail "out/firewall_rules.csv does NOT match lab/fixtures/expected_firewall.csv"
  diff -u lab/fixtures/expected_firewall.csv out/firewall_rules.csv || true
fi

# 8 & 9. Privacy guarantee + LLM call timing & audit completeness
if python3 - <<'PY'
import json
import sys
from pathlib import Path

auth_cfg = json.loads(Path("lab/fixtures/auth.json").read_text(encoding="utf-8"))
password = auth_cfg["auth"]["password"]
if not password:
    print("Empty password in auth.json", file=sys.stderr)
    sys.exit(1)

# Password must never appear in any output artifact
for out_name in ("ollama_audit.jsonl", "run_summary.json", "nat_rules.csv", "firewall_rules.csv", "versions.txt"):
    content = Path("out", out_name).read_text(encoding="utf-8")
    if password in content:
        print(f"Password string leaked into out/{out_name}", file=sys.stderr)
        sys.exit(1)

summary = json.loads(Path("out/run_summary.json").read_text(encoding="utf-8"))
if summary.get("password_sent_to_llm") is not False:
    print(f"run_summary.json password_sent_to_llm is not false: {summary.get('password_sent_to_llm')}", file=sys.stderr)
    sys.exit(1)
if summary.get("passed") is not True:
    print(f"run_summary.json passed is not true: {summary.get('passed')}", file=sys.stderr)
    sys.exit(1)

audit_lines = [ln for ln in Path("out/ollama_audit.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()]
records = [json.loads(ln) for ln in audit_lines]
if len(records) < 3:
    print(f"Expected >= 3 Ollama audit records, got {len(records)}", file=sys.stderr)
    sys.exit(1)
if summary.get("llm_call_count") != len(records):
    print(f"llm_call_count mismatch: summary={summary.get('llm_call_count')} audit_jsonl={len(records)}", file=sys.stderr)
    sys.exit(1)

stages = set()
for rec in records:
    if rec.get("password_leaked") is not False:
        print(f"Call #{rec.get('call_index')} reported password_leaked={rec.get('password_leaked')}", file=sys.stderr)
        sys.exit(1)
    if rec.get("model") != "qwen3:8b":
        print(f"Call #{rec.get('call_index')} used unexpected model {rec.get('model')}", file=sys.stderr)
        sys.exit(1)
    if rec.get("think") is not False or rec.get("thinking_chars", -1) != 0:
        print(f"Call #{rec.get('call_index')} did not disable thinking: think={rec.get('think')} chars={rec.get('thinking_chars')}", file=sys.stderr)
        sys.exit(1)
    if not (isinstance(rec.get("wall_seconds"), (int, float)) and rec["wall_seconds"] > 0):
        print(f"Call #{rec.get('call_index')} missing positive wall_seconds", file=sys.stderr)
        sys.exit(1)
    if not (isinstance(rec.get("prompt_eval_seconds"), (int, float)) and rec["prompt_eval_seconds"] >= 0):
        print(f"Call #{rec.get('call_index')} missing prompt_eval_seconds", file=sys.stderr)
        sys.exit(1)
    if not (isinstance(rec.get("eval_seconds"), (int, float)) and rec["eval_seconds"] >= 0):
        print(f"Call #{rec.get('call_index')} missing eval_seconds", file=sys.stderr)
        sys.exit(1)
    if not (isinstance(rec.get("prompt_tokens"), int) and rec["prompt_tokens"] > 0):
        print(f"Call #{rec.get('call_index')} missing positive prompt_tokens", file=sys.stderr)
        sys.exit(1)
    if not (isinstance(rec.get("output_tokens"), int) and rec["output_tokens"] > 0):
        print(f"Call #{rec.get('call_index')} missing positive output_tokens", file=sys.stderr)
        sys.exit(1)
    stages.add(rec.get("stage"))

required_stages = {"observe_login", "extract_nat", "extract_firewall"}
missing_stages = required_stages - stages
if missing_stages:
    print(f"Missing expected stages in ollama_audit.jsonl: {sorted(missing_stages)}", file=sys.stderr)
    sys.exit(1)

if not (isinstance(summary.get("total_wall_seconds"), (int, float)) and summary["total_wall_seconds"] > 0):
    print("Missing positive total_wall_seconds in run_summary.json", file=sys.stderr)
    sys.exit(1)
PY
then
  pass "Privacy guarantee verified (password_sent_to_llm=false, password absent from all Ollama calls and outputs)"
  pass "Every LLM call timed and recorded in out/ollama_audit.jsonl and out/run_summary.json (think=false, thinking_chars=0)"
else
  fail "Privacy guarantee or LLM timing/audit check failed"
fi

# 10. Output hygiene check (no home directory or Windows drive paths in out/)
if python3 - <<'PY'
import re
import sys
from pathlib import Path

bad_re = re.compile(r"(/home/[A-Za-z0-9._-]+|[A-Za-z]:\\Users\\)")
for out_name in ("ollama_audit.jsonl", "run_summary.json", "nat_rules.csv", "firewall_rules.csv", "versions.txt"):
    content = Path("out", out_name).read_text(encoding="utf-8")
    if bad_re.search(content):
        print(f"Host/home path leaked into out/{out_name}", file=sys.stderr)
        sys.exit(1)
PY
then
  pass "Output artifacts contain no home directory or host drive paths"
else
  fail "Output artifact path hygiene check failed"
fi

echo "SUMMARY: ${PASS_COUNT} passed, ${FAIL_COUNT} failed"
if [[ "${FAIL_COUNT}" -ne 0 ]]; then
  exit 1
fi
exit 0
