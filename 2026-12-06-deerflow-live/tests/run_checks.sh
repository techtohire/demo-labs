#!/usr/bin/env bash
set -euo pipefail

BASE_DIR="${1:-$HOME/swarm-deer}"
PASS=0
FAIL=0

pass() {
  echo "[PASS] $1"
  PASS=$((PASS + 1))
}

fail() {
  echo "[FAIL] $1"
  FAIL=$((FAIL + 1))
}

check_file() {
  local path="$1"
  local label="$2"
  if [[ -s "$path" ]]; then
    pass "$label"
  else
    fail "$label (missing or empty)"
  fi
}

echo "=== ByteDance DeerFlow Live-Lab Verification Checks ==="

# 1. Cleanliness: ~/deerflow-lab must not exist
if [[ ! -e "$HOME/deerflow-lab" ]]; then
  pass "clean-camera-dir: ~/deerflow-lab does not exist"
else
  fail "clean-camera-dir: ~/deerflow-lab exists (must not be created)"
fi

# 2. Required workspace directories & files
if [[ -d "$BASE_DIR/deer-flow/.git" ]]; then
  pass "deerflow-install: git repo present in work dir"
else
  fail "deerflow-install: deer-flow git repo missing"
fi

check_file "$BASE_DIR/versions.env" "versions-file: versions.env exists"
check_file "$BASE_DIR/config.yaml" "config-file: config.yaml exists"

# 3. Pinned versions match live environment
if [[ -f "$BASE_DIR/versions.env" ]]; then
  # shellcheck disable=SC1090
  source "$BASE_DIR/versions.env"

  LIVE_TAG="$(git -C "$BASE_DIR/deer-flow" describe --tags --exact-match 2>/dev/null || true)"
  LIVE_COMMIT="$(git -C "$BASE_DIR/deer-flow" rev-parse HEAD 2>/dev/null || true)"
  LIVE_PY="$(python3 --version 2>/dev/null | awk '{print $2}')"
  LIVE_OLLAMA="$(ollama --version 2>/dev/null | awk '{print $NF}')"
  UV_BIN="$(command -v uv || echo "$HOME/.local/bin/uv")"
  LIVE_UV="$("$UV_BIN" --version 2>/dev/null | awk '{print $2}' || true)"

  [[ "$LIVE_TAG" == "${DEERFLOW_TAG:-}" ]] && pass "version-deerflow-tag: $LIVE_TAG" || fail "version-deerflow-tag: expected ${DEERFLOW_TAG:-unset}, got $LIVE_TAG"
  [[ "$LIVE_COMMIT" == "${DEERFLOW_COMMIT:-}" ]] && pass "version-deerflow-commit: $LIVE_COMMIT" || fail "version-deerflow-commit: expected ${DEERFLOW_COMMIT:-unset}, got $LIVE_COMMIT"
  [[ "$LIVE_PY" == "${PYTHON_VERSION:-}" ]] && pass "version-python: $LIVE_PY" || fail "version-python: expected ${PYTHON_VERSION:-unset}, got $LIVE_PY"
  [[ "$LIVE_OLLAMA" == "${OLLAMA_SERVER_VERSION:-}" ]] && pass "version-ollama-server: $LIVE_OLLAMA" || fail "version-ollama-server: expected ${OLLAMA_SERVER_VERSION:-unset}, got $LIVE_OLLAMA"
  [[ "$LIVE_UV" == "${UV_VERSION:-}" ]] && pass "version-uv: $LIVE_UV" || fail "version-uv: expected ${UV_VERSION:-unset}, got $LIVE_UV"

  VENV_PY="$BASE_DIR/deer-flow/backend/.venv/bin/python"
  if [[ -x "$VENV_PY" ]]; then
    PKG_CHECK="$("$VENV_PY" - <<PY
import importlib.metadata as m, sys
expected = {
    "deerflow-harness": "${DEERFLOW_HARNESS_VERSION:-}",
    "deerflow-extension-api": "${DEERFLOW_EXTENSION_API_VERSION:-}",
    "langchain-ollama": "${LANGCHAIN_OLLAMA_VERSION:-}",
    "ollama": "${OLLAMA_PY_VERSION:-}",
    "langgraph": "${LANGGRAPH_VERSION:-}",
    "langchain": "${LANGCHAIN_VERSION:-}",
    "fastapi": "${FASTAPI_VERSION:-}",
    "textual": "${TEXTUAL_VERSION:-}",
}
bad = []
for pkg, exp in expected.items():
    try:
        got = m.version(pkg)
    except m.PackageNotFoundError:
        got = "MISSING"
    if got != exp:
        bad.append(f"{pkg}: expected {exp}, got {got}")
if bad:
    print("; ".join(bad))
    sys.exit(1)
print("all 8 pinned backend packages verified")
PY
    )" && pass "version-backend-pkgs: $PKG_CHECK" || fail "version-backend-pkgs: $PKG_CHECK"
  else
    fail "version-backend-pkgs: backend virtualenv missing"
  fi
fi

# 4. Ollama local service & loopback-only binding
if curl -sf http://127.0.0.1:11434/api/tags | python3 -c "import sys,json; names=[m['name'] for m in json.load(sys.stdin).get('models',[])]; sys.exit(0 if '${OLLAMA_MODEL:-qwen3:8b}' in names else 1)"; then
  pass "ollama-local-model: ${OLLAMA_MODEL:-qwen3:8b} available at http://127.0.0.1:11434"
else
  fail "ollama-local-model: ${OLLAMA_MODEL:-qwen3:8b} not found at http://127.0.0.1:11434"
fi

if ss -tln | awk '{print $4}' | grep -qE '^127\.0\.0\.1:11434$'; then
  pass "listen-ollama-loopback: Ollama binds to 127.0.0.1:11434 only"
else
  fail "listen-ollama-loopback: Ollama not bound strictly to 127.0.0.1:11434"
fi

if ss -tln | awk '{print $4}' | grep -qE '(0\.0\.0\.0|\*|\[::\]):(11434|8001|2024|3000)$'; then
  fail "listen-no-wildcard-demo-ports: demo/LLM port bound to wildcard address"
else
  pass "listen-no-wildcard-demo-ports: no DeerFlow/Ollama port bound to 0.0.0.0 or ::"
fi

# 5. Config assertions (local Ollama, thinking off, web search disabled, local-only mount, memory enabled)
CFG_OUT="$(python3 - "$BASE_DIR/config.yaml" <<'PY'
import sys, re
text = open(sys.argv[1], encoding="utf-8").read()
errs = []
if "base_url: http://127.0.0.1:11434" not in text:
    errs.append("missing base_url http://127.0.0.1:11434")
if "model: qwen3:8b" not in text:
    errs.append("missing model qwen3:8b")
if "reasoning: false" not in text:
    errs.append("reasoning not disabled")
if "allow_host_bash: false" not in text:
    errs.append("allow_host_bash not false")
if "container_path: /mnt/netops-notes" not in text or "read_only: true" not in text:
    errs.append("local /mnt/netops-notes read_only mount missing")
for forbidden in ("web_search", "web_fetch", "tavily", "openai.com", "anthropic.com", "OPENAI_API_KEY", "TAVILY_API_KEY"):
    if forbidden.lower() in text.lower():
        errs.append(f"forbidden web/cloud reference found: {forbidden}")
if "manager_class: deermem" not in text or "guaranteed_categories:" not in text or "- correction" not in text:
    errs.append("deermem correction memory config missing")
if errs:
    print("; ".join(errs))
    sys.exit(1)
print("local Ollama qwen3:8b, thinking off, web search disabled, read-only mount, deermem enabled")
PY
)" && pass "config-local-only: $CFG_OUT" || fail "config-local-only: $CFG_OUT"

# 6. Local fixtures present
for f in INDEX.md as65100-profile.md rpki-rov.md bgpsec.md rfc9234-otc.md; do
  check_file "$BASE_DIR/fixtures/$f" "fixture-present: $f"
done

# 7. BGP security brief output assertions
BRIEF="$BASE_DIR/outputs/01_bgp_security_brief.md"
check_file "$BRIEF" "output-bgp-brief: 01_bgp_security_brief.md exists"
if [[ -s "$BRIEF" ]]; then
  BRIEF_RES="$(python3 - "$BRIEF" <<'PY'
import sys
t = open(sys.argv[1], encoding="utf-8").read()
checks = [
    ("AS 65100", "65100" in t),
    ("RPKI ROV", "RPKI" in t and "ROV" in t and "ROA" in t and "Invalid" in t),
    ("BGPsec", "BGPsec" in t or "BGPSEC" in t),
    ("RFC 9234 OTC", "9234" in t and "OTC" in t),
    ("RFC 5737 prefixes", "192.0.2.0/24" in t and "203.0.113.0/24" in t),
    ("example hostnames", "edge-r1.as65100.example" in t and "rpki-val1.as65100.example" in t),
    ("initial provisional state", "monitor-only" in t.lower() and "3323" in t),
]
missing = [name for name, ok in checks if not ok]
if missing:
    print("missing: " + ", ".join(missing))
    sys.exit(1)
print(f"all 7 content checks passed ({len(t)} chars)")
PY
  )" && pass "output-bgp-brief-content: $BRIEF_RES" || fail "output-bgp-brief-content: $BRIEF_RES"
fi

# 8. Correction reply assertions
CORR="$BASE_DIR/outputs/02_correction_reply.txt"
check_file "$CORR" "output-correction-reply: 02_correction_reply.txt exists"
if [[ -s "$CORR" ]]; then
  if grep -qi "drop-invalid" "$CORR" && grep -q "8282" "$CORR"; then
    pass "output-correction-content: acknowledges strict drop-Invalid and TCP port 8282"
  else
    fail "output-correction-content: missing drop-Invalid or 8282"
  fi
fi

# 9. Memory persistence store + snapshot + fresh-session recall
MEM_JSON="$BASE_DIR/data/memory/users/default/memory.json"
MEM_SNAP="$BASE_DIR/outputs/03_memory_snapshot.json"
RECALL="$BASE_DIR/outputs/04_memory_recall.txt"

check_file "$MEM_JSON" "memory-store-json: memory.json exists"
check_file "$MEM_SNAP" "memory-snapshot: 03_memory_snapshot.json exists"
check_file "$RECALL" "output-memory-recall: 04_memory_recall.txt exists"

if [[ -s "$MEM_JSON" && -s "$MEM_SNAP" ]]; then
  MEM_RES="$(python3 - "$MEM_JSON" "$MEM_SNAP" "$BASE_DIR/data/memory" <<'PY'
import sys, json, glob, os
meta = json.load(open(sys.argv[1], encoding="utf-8"))
snap = json.load(open(sys.argv[2], encoding="utf-8"))
mem_root = sys.argv[3]
errs = []
if meta.get("version") != "2.0" or int(meta.get("revision", 0)) < 1:
    errs.append("memory.json missing version 2.0 or revision >= 1")
facts = snap.get("memory", {}).get("facts", [])
corr = [f for f in facts if f.get("category") == "correction" and f.get("status") == "active"]
if not corr:
    errs.append("no active correction fact in 03_memory_snapshot.json")
else:
    content = " ".join(f.get("content", "") for f in corr)
    if "65100" not in content or "drop-Invalid" not in content or "8282" not in content:
        errs.append("snapshot correction fact missing AS 65100 / drop-Invalid / 8282")
fact_mds = glob.glob(os.path.join(mem_root, "users", "default", "**", "fact_*.md"), recursive=True)
if not fact_mds:
    errs.append("no persisted fact_*.md file found under data/memory/users/default")
else:
    md_text = "\n".join(open(p, encoding="utf-8").read() for p in fact_mds)
    if "category: correction" not in md_text or "status: active" not in md_text:
        errs.append("fact markdown missing category: correction or status: active")
    if "65100" not in md_text or "8282" not in md_text or "drop-Invalid" not in md_text:
        errs.append("fact markdown missing AS 65100 / 8282 / drop-Invalid")
fts_db = os.path.join(mem_root, ".retrieval", "memory-fts5.sqlite3")
if not os.path.isfile(fts_db) or os.path.getsize(fts_db) == 0:
    errs.append("memory-fts5.sqlite3 missing or empty")
if errs:
    print("; ".join(errs))
    sys.exit(1)
print(f"memory.json rev={meta['revision']}, {len(fact_mds)} fact markdown file(s), fts5 index, and snapshot verified")
PY
  )" && pass "memory-persistence: $MEM_RES" || fail "memory-persistence: $MEM_RES"
fi

if [[ -s "$RECALL" ]]; then
  RECALL_RES="$(python3 - "$RECALL" <<'PY'
import sys
t = open(sys.argv[1], encoding="utf-8").read()
errs = []
if "drop-invalid" not in t.lower():
    errs.append("missing drop-Invalid")
if "8282" not in t:
    errs.append("missing port 8282")
if "monitor-only" in t.lower():
    errs.append("still says monitor-only")
if "3323" in t:
    errs.append("still says old port 3323")
if errs:
    print("; ".join(errs))
    sys.exit(1)
print("fresh session accurately recalled strict drop-Invalid and TCP port 8282")
PY
  )" && pass "memory-fresh-recall: $RECALL_RES" || fail "memory-fresh-recall: $RECALL_RES"
fi

# 10. Gateway loopback HTTP checks
GW_JSON="$BASE_DIR/outputs/05_gateway_checks.json"
GW_LOG="$BASE_DIR/outputs/gateway.log"
check_file "$GW_JSON" "gateway-checks-json: 05_gateway_checks.json exists"
check_file "$GW_LOG" "gateway-log: gateway.log exists"
if [[ -s "$GW_JSON" && -s "$GW_LOG" ]]; then
  GW_RES="$(python3 - "$GW_JSON" "$GW_LOG" <<'PY'
import sys, json
d = json.load(open(sys.argv[1], encoding="utf-8"))
log = open(sys.argv[2], encoding="utf-8").read()
errs = []
if d.get("health", {}).get("status") != 200:
    errs.append("health != 200")
if d.get("docs", {}).get("status") != 200:
    errs.append("docs != 200")
for k, v in d.items():
    url = v.get("url", "")
    if not url.startswith("http://127.0.0.1:8001/"):
        errs.append(f"{k} url not loopback: {url}")
if "Uvicorn running on http://127.0.0.1:8001" not in log:
    errs.append("gateway.log missing loopback bind line")
if errs:
    print("; ".join(errs))
    sys.exit(1)
print("health=200, docs=200, loopback 127.0.0.1:8001 confirmed")
PY
  )" && pass "gateway-loopback-checks: $GW_RES" || fail "gateway-loopback-checks: $GW_RES"
fi

# 11. Model call timings recorded
TIMINGS="$BASE_DIR/outputs/timings.json"
check_file "$TIMINGS" "timings-file: timings.json exists"
if [[ -s "$TIMINGS" ]]; then
  TIME_RES="$(python3 - "$TIMINGS" <<'PY'
import sys, json
d = json.load(open(sys.argv[1], encoding="utf-8"))
steps = d.get("steps", {})
errs = []
if not d.get("started_at_utc") or not d.get("finished_at_utc"):
    errs.append("missing start/finish UTC timestamps")
s1 = steps.get("step1_bgp_brief", {})
if s1.get("elapsed_seconds", 0) <= 0:
    errs.append("step1 elapsed_seconds <= 0")
tools = s1.get("tool_calls", [])
if len(tools) < 4 or not all(tc.get("name") == "read_file" and str(tc.get("args", {}).get("path", "")).startswith("/mnt/netops-notes/") for tc in tools):
    errs.append("step1 did not read all 4 local /mnt/netops-notes/ fixtures")
s2 = steps.get("step2_correction", {})
if s2.get("elapsed_seconds", 0) <= 0:
    errs.append("step2 elapsed_seconds <= 0")
s3 = steps.get("step3_memory_persist", {})
if s3.get("facts_count", 0) < 1:
    errs.append("step3 facts_count < 1")
s4 = steps.get("step4_memory_recall", {})
if s4.get("elapsed_seconds", 0) <= 0 or s4.get("thread_id") == s1.get("thread_id"):
    errs.append("step4 missing timing or reused thread_id")
if len(s4.get("tool_calls", [])) != 0:
    errs.append("step4 should recall from memory with 0 tool calls")
if errs:
    print("; ".join(errs))
    sys.exit(1)
print(f"step1={s1['elapsed_seconds']}s (4 read_file), step2={s2['elapsed_seconds']}s, step4={s4['elapsed_seconds']}s (0 tools, fresh thread)")
PY
  )" && pass "timings-recorded: $TIME_RES" || fail "timings-recorded: $TIME_RES"
fi

# 12. Hygiene: no secrets, no public/non-RFC5737 IPs, no drive letters, no wrapper leaks
HYG_RES="$(python3 - "$BASE_DIR" <<'PY'
import sys, os, re, ipaddress

base = sys.argv[1]
scan_paths = []
for rel in ("config.yaml", "versions.env"):
    p = os.path.join(base, rel)
    if os.path.isfile(p):
        scan_paths.append(p)
for sub in ("fixtures", "outputs", "data/memory/users"):
    d = os.path.join(base, sub)
    if os.path.isdir(d):
        for root, _, files in os.walk(d):
            for f in files:
                if f.endswith((".md", ".txt", ".json", ".log", ".yaml", ".env")):
                    scan_paths.append(os.path.join(root, f))

allowed_nets = [
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
]
secret_re = re.compile(r'(sk-[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,}|tvly-[A-Za-z0-9]{16,})')
drive_re = re.compile(r'[A-Za-z]:\\')
ipv4_re = re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}\b')

errs = []
for p in scan_paths:
    rel = os.path.relpath(p, base)
    text = open(p, encoding="utf-8", errors="ignore").read()
    if secret_re.search(text):
        errs.append(f"secret pattern in {rel}")
    if drive_re.search(text):
        errs.append(f"windows drive path in {rel}")
    if ("vm." + "cmd") in text.lower():
        errs.append(f"wrapper reference in {rel}")
    for m in ipv4_re.findall(text):
        try:
            ip = ipaddress.ip_address(m)
        except ValueError:
            continue
        if not any(ip in net for net in allowed_nets):
            errs.append(f"non-RFC5737/non-loopback IP {m} in {rel}")

if errs:
    print("; ".join(errs[:5]))
    sys.exit(1)
print(f"scanned {len(scan_paths)} files: no secrets, no public IPs, no drive letters, no wrapper leaks")
PY
)" && pass "hygiene-scan: $HYG_RES" || fail "hygiene-scan: $HYG_RES"

echo "=== Summary: $PASS passed, $FAIL failed ==="
[[ "$FAIL" -eq 0 ]]
