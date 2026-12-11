#!/usr/bin/env bash
set -euo pipefail

# Hands-on verification suite for the GPT Researcher local-only live lab.
# Usage: ./tests/run_checks.sh [LAB_DIR]

LAB_DIR="${1:-$HOME/swarm-gptr}"
OUT_DIR="$LAB_DIR/outputs"

if [ -d "$LAB_DIR/corpus" ]; then
  CORPUS_DIR="$LAB_DIR/corpus"
elif [ -d "$LAB_DIR/lab/corpus" ]; then
  CORPUS_DIR="$LAB_DIR/lab/corpus"
else
  echo "FAIL: corpus directory not found under $LAB_DIR" >&2
  exit 1
fi

if [ -f "$LAB_DIR/requirements.txt" ]; then
  REQ_FILE="$LAB_DIR/requirements.txt"
elif [ -f "$LAB_DIR/lab/requirements.txt" ]; then
  REQ_FILE="$LAB_DIR/lab/requirements.txt"
else
  echo "FAIL: requirements.txt not found under $LAB_DIR" >&2
  exit 1
fi

if [ -f "$LAB_DIR/verify_citations.py" ]; then
  VERIFY_SCRIPT="$LAB_DIR/verify_citations.py"
elif [ -f "$LAB_DIR/lab/verify_citations.py" ]; then
  VERIFY_SCRIPT="$LAB_DIR/lab/verify_citations.py"
else
  echo "FAIL: verify_citations.py not found under $LAB_DIR" >&2
  exit 1
fi

VENV_PY="$LAB_DIR/.venv/bin/python"
if [ ! -x "$VENV_PY" ]; then
  echo "FAIL: virtualenv python not found at $VENV_PY" >&2
  exit 1
fi

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

PASS_COUNT=0
pass() {
  PASS_COUNT=$((PASS_COUNT + 1))
  printf 'PASS [%02d]: %s\n' "$PASS_COUNT" "$1"
}

fail() {
  printf 'FAIL: %s\n' "$1" >&2
  exit 1
}

echo "=== GPT Researcher Local-Only Lab Verification ==="

# 1. Verify pinned versions in outputs/versions.txt match requirements.txt (including gpt-researcher==0.17.0)
[ -f "$OUT_DIR/versions.txt" ] || fail "Missing $OUT_DIR/versions.txt"
"$VENV_PY" - "$REQ_FILE" "$OUT_DIR/versions.txt" <<'PY' || fail "Pinned versions mismatch between requirements.txt and outputs/versions.txt"
import sys
from pathlib import Path

req_lines = [
    ln.strip() for ln in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
    if ln.strip() and not ln.strip().startswith("#")
]
ver_lines = [
    ln.strip() for ln in Path(sys.argv[2]).read_text(encoding="utf-8").splitlines()
    if ln.strip()
]

assert "gpt-researcher==0.17.0" in req_lines, "gpt-researcher==0.17.0 missing from requirements.txt"
assert "gpt-researcher==0.17.0" in ver_lines, "gpt-researcher==0.17.0 missing from versions.txt"

ver_set = set(ver_lines)
missing = [r for r in req_lines if r not in ver_set]
assert not missing, f"Missing pinned versions in outputs/versions.txt: {missing}"
PY
pass "outputs/versions.txt matches all pinned deps in requirements.txt (including gpt-researcher==0.17.0)"

# 2. Verify virtualenv actually has gpt-researcher==0.17.0 and all pinned deps installed
"$VENV_PY" - "$REQ_FILE" <<'PY' || fail "Virtualenv installed package versions do not match requirements.txt"
import importlib.metadata as m
import sys
from pathlib import Path

req_lines = [
    ln.strip() for ln in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
    if ln.strip() and not ln.strip().startswith("#")
]
assert m.version("gpt-researcher") == "0.17.0", f"Expected gpt-researcher==0.17.0, got {m.version('gpt-researcher')}"
for req in req_lines:
    if "==" in req:
        pkg, expected = req.split("==", 1)
        actual = m.version(pkg)
        assert actual == expected, f"{pkg}: expected {expected}, installed {actual}"
PY
pass "Virtualenv has gpt-researcher==0.17.0 and all pinned requirements installed"

# 3. Verify Ollama is running on 127.0.0.1:11434 (loopback only, not 0.0.0.0 or [::])
OLLAMA_SOCKETS="$(ss -H -tln sport = :11434 2>/dev/null || ss -tln | grep ':11434' || true)"
[ -n "$OLLAMA_SOCKETS" ] || fail "No process listening on port 11434"
echo "$OLLAMA_SOCKETS" | grep -q '127\.0\.0\.1:11434' || fail "Ollama is not bound to 127.0.0.1:11434"
if echo "$OLLAMA_SOCKETS" | awk '{print $4}' | grep -Eq '^(0\.0\.0\.0|\*|\[::\]):11434$'; then
  fail "Ollama is bound to a non-loopback address: $OLLAMA_SOCKETS"
fi
curl -fsS "http://127.0.0.1:11434/api/tags" > "$TMP_DIR/ollama_tags.json" || fail "Ollama HTTP API unreachable on 127.0.0.1:11434"
pass "Ollama is listening on 127.0.0.1:11434 only (loopback-only) and responding to /api/tags"

# 4. Verify Ollama has qwen3:8b and nomic-embed-text models present
"$VENV_PY" - "$TMP_DIR/ollama_tags.json" <<'PY' || fail "Required Ollama models missing"
import json
import sys
from pathlib import Path

data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
names = [m.get("name", "") for m in data.get("models", [])]
has_qwen = any(n == "qwen3:8b" or n.startswith("qwen3:8b") for n in names)
has_embed = any(n == "nomic-embed-text" or n.startswith("nomic-embed-text:") for n in names)
assert has_qwen, f"qwen3:8b not found in Ollama models: {names}"
assert has_embed, f"nomic-embed-text not found in Ollama models: {names}"
PY
pass "Ollama has both qwen3:8b and nomic-embed-text models present"

# 5. Verify ~/gptr-lab does NOT exist
if [ -e "$HOME/gptr-lab" ]; then
  fail "~/gptr-lab exists (must not be created during verification)"
fi
pass "~/gptr-lab does not exist"

# 6. Verify outputs/timings.json metrics and strict local-only settings
[ -f "$OUT_DIR/timings.json" ] || fail "Missing $OUT_DIR/timings.json"
"$VENV_PY" - "$OUT_DIR/timings.json" <<'PY' || fail "outputs/timings.json validation failed"
import json
import sys
from pathlib import Path

t = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
assert t.get("mode") == "local_only", f"mode={t.get('mode')}"
assert t.get("ollama_base_url") == "http://127.0.0.1:11434", f"ollama_base_url={t.get('ollama_base_url')}"
assert t.get("web_searches_executed") == 0, f"web_searches_executed={t.get('web_searches_executed')}"
assert t.get("reasoning_disabled") is True, f"reasoning_disabled={t.get('reasoning_disabled')}"

llm = t.get("llm_model", "")
emb = t.get("embedding_model", "")
assert llm in ("qwen3:8b", "ollama:qwen3:8b"), f"unexpected llm_model={llm}"
assert emb in ("nomic-embed-text", "ollama:nomic-embed-text"), f"unexpected embedding_model={emb}"

phases = t.get("phases", {})
assert phases.get("conduct_research_seconds", 0) > 0, f"conduct_research_seconds={phases.get('conduct_research_seconds')}"
assert phases.get("write_report_seconds", 0) > 0, f"write_report_seconds={phases.get('write_report_seconds')}"
assert phases.get("total_seconds", 0) > 0, f"total_seconds={phases.get('total_seconds')}"

summary = t.get("summary", {})
assert summary.get("think_tags_detected") == 0, f"think_tags_detected={summary.get('think_tags_detected')}"
assert summary.get("llm_call_count", 0) > 0, f"llm_call_count={summary.get('llm_call_count')}"
PY
pass "outputs/timings.json confirms 0 web searches, 0 think tags, positive phase timings, and ollama:qwen3:8b + ollama:nomic-embed-text"

# 7. Verify outputs/brief.md exists, is non-empty, discusses OSPF and IS-IS, has no <think> tags, and has no /home/ paths
[ -s "$OUT_DIR/brief.md" ] || fail "Missing or empty $OUT_DIR/brief.md"
"$VENV_PY" - "$OUT_DIR/brief.md" <<'PY' || fail "outputs/brief.md content/hygiene check failed"
import re
import sys
from pathlib import Path

text = Path(sys.argv[1]).read_text(encoding="utf-8")
assert len(text.strip()) > 200, f"brief.md too short ({len(text.strip())} chars)"
assert re.search(r"\bOSPF\b", text), "brief.md does not discuss OSPF"
assert re.search(r"\bIS-IS\b", text), "brief.md does not discuss IS-IS"
assert "<think>" not in text.lower() and "</think>" not in text.lower(), "brief.md contains <think> tags"
assert "/home/" not in text, "brief.md leaks a /home/ path"
PY
pass "outputs/brief.md is non-empty, discusses OSPF and IS-IS, has no <think> tags, and leaks no /home/ paths"

# 8. Actively re-run verify_citations.py against brief.md and corpus (positive test)
POS_JSON="$TMP_DIR/pos_citation_report.json"
"$VENV_PY" "$VERIFY_SCRIPT" --brief "$OUT_DIR/brief.md" --corpus "$CORPUS_DIR" --json "$POS_JSON" >/dev/null \
  || fail "Positive citation verification exited non-zero"
"$VENV_PY" - "$POS_JSON" <<'PY' || fail "Positive citation report assertions failed"
import json
import sys
from pathlib import Path

r = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
assert r.get("passed") is True, f"passed={r.get('passed')}"
assert r.get("matched_count", 0) > 0, f"matched_count={r.get('matched_count')}"
assert r.get("unmatched_count") == 0, f"unmatched_count={r.get('unmatched_count')}"
PY
pass "verify_citations.py positive test passed (exit 0, matched > 0, unmatched == 0)"

# 9. Actively run negative citation test (bogus local filename + external URL)
NEG_BRIEF="$TMP_DIR/brief_negative.md"
NEG_JSON="$TMP_DIR/neg_citation_report.json"
cp "$OUT_DIR/brief.md" "$NEG_BRIEF"
cat >> "$NEG_BRIEF" <<'EOF'

## Synthetic Negative Test Additions
- See bogus-bgp-study.txt for unverified routing claims.
- See https://example.invalid/ospf-external-guide for external reference.
EOF

set +e
"$VENV_PY" "$VERIFY_SCRIPT" --brief "$NEG_BRIEF" --corpus "$CORPUS_DIR" --json "$NEG_JSON" >/dev/null 2>&1
NEG_RC=$?
set -e

[ "$NEG_RC" -ne 0 ] || fail "Negative citation test unexpectedly exited 0"
"$VENV_PY" - "$NEG_JSON" <<'PY' || fail "Negative citation test did not flag both bogus citations"
import json
import sys
from pathlib import Path

r = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
assert r.get("passed") is False, f"expected passed=False, got {r.get('passed')}"
unmatched = r.get("unmatched", [])
assert len(unmatched) >= 2, f"expected >=2 unmatched citations, got {len(unmatched)}"

bogus_file = any(
    "bogus-bgp-study.txt" in u.get("raw", "") and u.get("reason") == "not_found_in_corpus"
    for u in unmatched
)
bogus_url = any(
    "https://example.invalid/ospf-external-guide" in u.get("raw", "")
    and u.get("reason") == "external_url_in_local_mode"
    for u in unmatched
)
assert bogus_file, f"bogus local filename not flagged: {unmatched}"
assert bogus_url, f"external URL not flagged: {unmatched}"
PY
pass "verify_citations.py negative test exited non-zero ($NEG_RC) and flagged both bogus local filename and external URL"

# 10. Verify all corpus files use only documentation/RFC 5737/RFC 3849 IPs and contain no secrets/API keys
"$VENV_PY" - "$CORPUS_DIR" <<'PY' || fail "Corpus IP/secrets hygiene check failed"
import ipaddress
import re
import sys
from pathlib import Path

corpus_dir = Path(sys.argv[1])
files = sorted(p for p in corpus_dir.rglob("*") if p.is_file() and not p.name.startswith("."))
assert len(files) > 0, "No corpus files found"

# Allowed IPv4 networks: RFC 5737 documentation blocks + OSPF link-local multicast
allowed_v4 = [
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
    ipaddress.ip_network("224.0.0.5/32"),
    ipaddress.ip_network("224.0.0.6/32"),
]
# Allowed IPv6 networks: RFC 3849 documentation prefix + OSPFv3 link-local multicast
allowed_v6 = [
    ipaddress.ip_network("2001:db8::/32"),
    ipaddress.ip_network("ff02::5/128"),
    ipaddress.ip_network("ff02::6/128"),
]

ipv4_re = re.compile(r"(?<![0-9.])(\d{1,3}(?:\.\d{1,3}){3})(?![0-9.])")
ipv6_re = re.compile(r"(?<![A-Fa-f0-9:])((?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4})(?![A-Fa-f0-9:])")

secret_patterns = [
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"), "OpenAI-style secret key"),
    (re.compile(r"\btvly-[A-Za-z0-9_-]{12,}\b"), "Tavily API key"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "AWS access key"),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"), "Google API key"),
    (re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"), "GitHub PAT"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "Private key block"),
]

for f in files:
    text = f.read_text(encoding="utf-8")
    for m in ipv4_re.finditer(text):
        token = m.group(1)
        # Permit OSPF Area IDs like "Area 0.0.0.0", "Area 0.0.0.1", "Area 0.0.0.2"
        prefix = text[max(0, m.start() - 10):m.start()]
        if re.search(r"Area\s+`?$", prefix, re.IGNORECASE) and token.startswith("0.0.0."):
            continue
        addr = ipaddress.ip_address(token)
        assert any(addr in net for net in allowed_v4), (
            f"{f.name}: disallowed IPv4 address {token}"
        )

    for m in ipv6_re.finditer(text):
        token = m.group(1)
        if "::" not in token and token.count(":") < 3:
            continue
        try:
            addr = ipaddress.ip_address(token)
        except ValueError:
            continue
        assert any(addr in net for net in allowed_v6), (
            f"{f.name}: disallowed IPv6 address {token}"
        )

    for pat, label in secret_patterns:
        assert not pat.search(text), f"{f.name}: detected potential secret ({label})"
PY
pass "All corpus files use only RFC 5737/RFC 3849 documentation IPs (plus OSPF link-local multicast/area IDs) and contain no secrets"

echo "=== ALL CHECKS PASSED ($PASS_COUNT/$PASS_COUNT) ==="
