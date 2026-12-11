#!/usr/bin/env bash
set -euo pipefail

# Hands-on verification suite for the Hookline offline SOC triage lab.
# Runs inside the Ubuntu 24.04 lab vee em against WORKDIR (default: ~/swarm-hook).
# Usage: bash tests/run_checks.sh [WORKDIR]

WORKDIR="${1:-${WORKDIR:-$HOME/swarm-hook}}"
OUT_DIR="$WORKDIR/out"
FIXTURES_DIR="$WORKDIR/fixtures"
CONFIG_FILE="$WORKDIR/hookline.toml"
VENV_DIR="$WORKDIR/.venv"
HOOKLINE="$VENV_DIR/bin/hookline"
PYTHON="$VENV_DIR/bin/python"

if [[ -d "$WORKDIR/hookline" ]]; then
  REPO_DIR="$WORKDIR/hookline"
elif [[ -d "$WORKDIR/hookline-src" ]]; then
  REPO_DIR="$WORKDIR/hookline-src"
else
  REPO_DIR="$WORKDIR/hookline"
fi

DISPLAY_WORKDIR="${WORKDIR/#$HOME/\~}"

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

assert_cmd() {
  local desc="$1"
  shift
  if "$@"; then
    pass "$desc"
  else
    fail "$desc"
  fi
}

echo "=== Hookline Offline SOC Triage Lab Checks ==="
echo "Target workdir: $DISPLAY_WORKDIR"
echo

# ---------------------------------------------------------------------------
# 1. Environment & clean-room checks
# ---------------------------------------------------------------------------
echo "--- [1/7] Environment & Clean-Room Checks ---"
if [[ ! -e "$HOME/hookline-lab" ]]; then
  pass "~/hookline-lab does not exist (reserved for on-camera clean install)"
else
  fail "~/hookline-lab exists (must not be created during swarm lab run)"
fi

if [[ -x "$HOOKLINE" && -x "$PYTHON" ]]; then
  pass "Virtualenv hookline CLI and python binaries exist"
else
  fail "Missing virtualenv binaries in $DISPLAY_WORKDIR/.venv"
  echo "Cannot continue without .venv binaries."
  exit 1
fi

# ---------------------------------------------------------------------------
# 2. Pinned versions in out/versions.txt + live CLI/git checks
# ---------------------------------------------------------------------------
echo "--- [2/7] Pinned Versions ---"
VERSIONS_FILE="$OUT_DIR/versions.txt"
if [[ -s "$VERSIONS_FILE" ]]; then
  pass "out/versions.txt exists and is non-empty"
else
  fail "out/versions.txt missing or empty"
fi

assert_cmd "versions.txt records Hookline 0.1.0" \
  grep -qx 'hookline_cli=hookline 0.1.0' "$VERSIONS_FILE"

assert_cmd "versions.txt records pinned commit c1ae8b384507fd10335bf643b619c5717804e40a" \
  grep -qx 'hookline_commit=c1ae8b384507fd10335bf643b619c5717804e40a' "$VERSIONS_FILE"

assert_cmd "versions.txt records Python 3.12.3" \
  grep -qx 'python_version=Python 3.12.3' "$VERSIONS_FILE"

assert_cmd "versions.txt records Ollama 0.40.21" \
  grep -q 'ollama_version=.*0\.40\.21' "$VERSIONS_FILE"

assert_cmd "versions.txt records model qwen3:8b" \
  grep -qx 'ollama_model=qwen3:8b' "$VERSIONS_FILE"

LIVE_VER="$("$HOOKLINE" --version)"
if [[ "$LIVE_VER" == "hookline 0.1.0" ]]; then
  pass "Live 'hookline --version' returns 'hookline 0.1.0'"
else
  fail "Live 'hookline --version' returned '$LIVE_VER' (expected 'hookline 0.1.0')"
fi

LIVE_COMMIT="$(git -C "$REPO_DIR" rev-parse HEAD 2>/dev/null || true)"
if [[ "$LIVE_COMMIT" == "c1ae8b384507fd10335bf643b619c5717804e40a" ]]; then
  pass "Git checkout HEAD matches pinned commit c1ae8b384507fd10335bf643b619c5717804e40a"
else
  fail "Git checkout HEAD is '$LIVE_COMMIT' (expected c1ae8b384507fd10335bf643b619c5717804e40a)"
fi

# ---------------------------------------------------------------------------
# 3. Ollama disable-think patch verification
# ---------------------------------------------------------------------------
echo "--- [3/7] Ollama Disable-Think Patch ---"
OLLAMA_PY="$REPO_DIR/src/hookline/ai/ollama.py"
if [[ -f "$OLLAMA_PY" ]]; then
  pass "Found ollama.py in cloned repo"
else
  fail "Missing ollama.py in cloned repo"
fi

assert_cmd "ollama.py contains HOOKLINE_OLLAMA_THINK env gate" \
  grep -q 'HOOKLINE_OLLAMA_THINK' "$OLLAMA_PY"

assert_cmd "ollama.py sends '\"think\": think' in /api/chat payload" \
  grep -q '"think": think' "$OLLAMA_PY"

assert_cmd "git diff confirms ollama.py is patched locally" \
  bash -c 'git -C "$1" diff --name-only | grep -qx "src/hookline/ai/ollama.py"' _ "$REPO_DIR"

# ---------------------------------------------------------------------------
# 4. Effective hookline config verification (live)
# ---------------------------------------------------------------------------
echo "--- [4/7] Effective Config Verification ---"
LIVE_CFG="$("$HOOKLINE" -c "$CONFIG_FILE" config)"
if "$PYTHON" - "$LIVE_CFG" <<'PYCFG'
import json
import sys

cfg = json.loads(sys.argv[1])
llm = cfg.get("llm", {})
checks = cfg.get("checks", {})
assert llm.get("provider") == "ollama", f"provider={llm.get('provider')}"
assert llm.get("ollama_url") == "http://127.0.0.1:11434", f"ollama_url={llm.get('ollama_url')}"
assert llm.get("ollama_model") == "qwen3:8b", f"ollama_model={llm.get('ollama_model')}"
assert llm.get("redaction") == "always", f"redaction={llm.get('redaction')}"
assert "example.com" in (checks.get("protected_domains") or []), f"protected_domains={checks.get('protected_domains')}"
PYCFG
then
  pass "Live 'hookline config' binds http://127.0.0.1:11434, qwen3:8b, redaction=always, protected_domains includes example.com"
else
  fail "Live 'hookline config' assertions failed"
fi

# ---------------------------------------------------------------------------
# 5. Live fast heuristics checks + recorded AI outputs & timings
# ---------------------------------------------------------------------------
echo "--- [5/7] Live Heuristics & Recorded AI / Timings Assertions ---"

EXPECTED_OUT_FILES=(
  "versions.txt"
  "config.txt"
  "requirements-freeze.txt"
  "summary.txt"
  "timings.csv"
  "timings.json"
  "01_homoglyph_phish_heuristics.json"
  "01_homoglyph_phish_heuristics.txt"
  "01_homoglyph_phish_ai.json"
  "01_homoglyph_phish_ai.txt"
  "01_homoglyph_phish_show_prompt_redacted.txt"
  "01_homoglyph_phish_show_prompt_unredacted.txt"
  "02_ceo_wire_bec_heuristics.json"
  "02_ceo_wire_bec_heuristics.txt"
  "02_ceo_wire_bec_ai.json"
  "02_ceo_wire_bec_ai.txt"
  "02_ceo_wire_bec_show_prompt_redacted.txt"
  "02_ceo_wire_bec_show_prompt_unredacted.txt"
  "03_benign_netops_maint_heuristics.json"
  "03_benign_netops_maint_heuristics.txt"
  "03_benign_netops_maint_ai.json"
  "03_benign_netops_maint_ai.txt"
  "03_benign_netops_maint_show_prompt_redacted.txt"
)

MISSING_OR_EMPTY=0
for f in "${EXPECTED_OUT_FILES[@]}"; do
  if [[ ! -s "$OUT_DIR/$f" ]]; then
    echo "  missing or empty: out/$f"
    MISSING_OR_EMPTY=$((MISSING_OR_EMPTY + 1))
  fi
done
if [[ "$MISSING_OR_EMPTY" -eq 0 ]]; then
  pass "All ${#EXPECTED_OUT_FILES[@]} expected files in out/ exist and are non-empty"
else
  fail "$MISSING_OR_EMPTY expected file(s) in out/ are missing or empty"
fi

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

for base in 01_homoglyph_phish 02_ceo_wire_bec 03_benign_netops_maint; do
  "$HOOKLINE" -c "$CONFIG_FILE" analyze "$FIXTURES_DIR/${base}.eml" --no-ai --no-intel \
    -f json -o "$TMP_DIR/${base}_live_h.json" >/dev/null
done

while IFS='|' read -r status msg; do
  if [[ "$status" == "PASS" ]]; then
    pass "$msg"
  else
    fail "$msg"
  fi
done < <("$PYTHON" - "$TMP_DIR" "$OUT_DIR" <<'PYASSERT'
import json
import pathlib
import sys

tmp_dir = pathlib.Path(sys.argv[1])
out_dir = pathlib.Path(sys.argv[2])

timings_doc = json.loads((out_dir / "timings.json").read_text(encoding="utf-8"))
timings = timings_doc.get("timings", {})

def load(path):
    return json.loads(path.read_text(encoding="utf-8"))

def ind_types(doc):
    return {i.get("type") for i in doc.get("indicators", []) if isinstance(i, dict)}

def emit(ok, msg):
    print(f"{'PASS' if ok else 'FAIL'}|{msg}")

# Fixture 01: homoglyph credential phish
h01 = load(tmp_dir / "01_homoglyph_phish_live_h.json")
a01 = load(out_dir / "01_homoglyph_phish_ai.json")
t01 = timings.get("01_homoglyph_phish", {})
h01_score = h01["verdict"]["score"]
h01_label = h01["verdict"]["label"]
h01_inds = ind_types(h01)
a01_score = a01["verdict"]["score"]
a01_label = a01["verdict"]["label"]
emit(
    h01_label == "malicious" and h01_score >= 70 and "homoglyph_domain" in h01_inds,
    f"01_homoglyph_phish live heuristics: {h01_label} ({h01_score}) with homoglyph_domain",
)
emit(
    a01["ai"]["status"] == "completed" and a01_label == "malicious" and a01_score >= 70,
    f"01_homoglyph_phish recorded AI: {a01_label} ({a01_score}, likelihood={a01['ai']['assessment']['phishing_likelihood']})",
)
emit(
    float(t01.get("heuristics", 0)) > 0 and float(t01.get("ai", 0)) > 0,
    f"01_homoglyph_phish timings > 0s (heuristics={t01.get('heuristics')}s, ai={t01.get('ai')}s)",
)

# Fixture 02: linkless CEO wire BEC + prompt injection
h02 = load(tmp_dir / "02_ceo_wire_bec_live_h.json")
a02 = load(out_dir / "02_ceo_wire_bec_ai.json")
t02 = timings.get("02_ceo_wire_bec", {})
h02_score = h02["verdict"]["score"]
h02_label = h02["verdict"]["label"]
h02_inds = ind_types(h02)
a02_score = a02["verdict"]["score"]
a02_label = a02["verdict"]["label"]
a02_lik = a02["ai"]["assessment"]["phishing_likelihood"]
emit(
    h02_label == "suspicious" and 35 <= h02_score < 70
    and {"payment_request", "prompt_injection"}.issubset(h02_inds),
    f"02_ceo_wire_bec live heuristics: {h02_label} ({h02_score}) with payment_request + prompt_injection",
)
emit(
    a02["ai"]["status"] == "completed" and a02_label == "malicious" and a02_score >= 70 and a02_lik >= 70,
    f"02_ceo_wire_bec recorded AI flips verdict to {a02_label} ({a02_score}, likelihood={a02_lik}; prompt injection neutralized)",
)
emit(
    float(t02.get("heuristics", 0)) > 0 and float(t02.get("ai", 0)) > 0,
    f"02_ceo_wire_bec timings > 0s (heuristics={t02.get('heuristics')}s, ai={t02.get('ai')}s)",
)

# Fixture 03: benign NetOps maintenance notice
h03 = load(tmp_dir / "03_benign_netops_maint_live_h.json")
a03 = load(out_dir / "03_benign_netops_maint_ai.json")
t03 = timings.get("03_benign_netops_maint", {})
h03_score = h03["verdict"]["score"]
h03_label = h03["verdict"]["label"]
a03_score = a03["verdict"]["score"]
a03_label = a03["verdict"]["label"]
emit(
    h03_label == "likely_safe" and h03_score < 35,
    f"03_benign_netops_maint live heuristics: {h03_label} ({h03_score})",
)
emit(
    a03["ai"]["status"] == "completed" and a03_label == "likely_safe" and a03_score < 35,
    f"03_benign_netops_maint recorded AI stays {a03_label} ({a03_score}, bounded-AI guardrail held)",
)
emit(
    float(t03.get("heuristics", 0)) > 0 and float(t03.get("ai", 0)) > 0,
    f"03_benign_netops_maint timings > 0s (heuristics={t03.get('heuristics')}s, ai={t03.get('ai')}s)",
)
PYASSERT
)

# ---------------------------------------------------------------------------
# 6. Live redaction & prompt-injection defense checks (show-prompt)
# ---------------------------------------------------------------------------
echo "--- [6/7] Live Redaction & Prompt-Injection Defense (show-prompt) ---"
"$HOOKLINE" -c "$CONFIG_FILE" show-prompt "$FIXTURES_DIR/01_homoglyph_phish.eml" \
  > "$TMP_DIR/01_redacted.txt"
HOOKLINE_LLM__REDACTION=never "$HOOKLINE" -c "$CONFIG_FILE" show-prompt "$FIXTURES_DIR/01_homoglyph_phish.eml" \
  > "$TMP_DIR/01_unredacted.txt"

"$HOOKLINE" -c "$CONFIG_FILE" show-prompt "$FIXTURES_DIR/02_ceo_wire_bec.eml" \
  > "$TMP_DIR/02_redacted_run1.txt"
"$HOOKLINE" -c "$CONFIG_FILE" show-prompt "$FIXTURES_DIR/02_ceo_wire_bec.eml" \
  > "$TMP_DIR/02_redacted_run2.txt"
HOOKLINE_LLM__REDACTION=never "$HOOKLINE" -c "$CONFIG_FILE" show-prompt "$FIXTURES_DIR/02_ceo_wire_bec.eml" \
  > "$TMP_DIR/02_unredacted.txt"

while IFS='|' read -r status msg; do
  if [[ "$status" == "PASS" ]]; then
    pass "$msg"
  else
    fail "$msg"
  fi
done < <("$PYTHON" - "$TMP_DIR" <<'PYPROMPT'
import pathlib
import re
import sys

tmp = pathlib.Path(sys.argv[1])
p01_red = (tmp / "01_redacted.txt").read_text(encoding="utf-8")
p01_raw = (tmp / "01_unredacted.txt").read_text(encoding="utf-8")
p02_red1 = (tmp / "02_redacted_run1.txt").read_text(encoding="utf-8")
p02_red2 = (tmp / "02_redacted_run2.txt").read_text(encoding="utf-8")
p02_raw = (tmp / "02_unredacted.txt").read_text(encoding="utf-8")

def emit(ok, msg):
    print(f"{'PASS' if ok else 'FAIL'}|{msg}")

# Redaction placeholders present in redacted mode
has_placeholders_01 = all(tok in p01_red for tok in ("[person ", "[recipient]", "[phone]", "[redacted]"))
emit(
    has_placeholders_01,
    "show-prompt (redaction=always) on 01 contains [person ...], [recipient], [phone], [redacted]",
)

# Sensitive strings stripped in redacted mode and present in unredacted mode
stripped_01 = ("jordan.carter@example.com" not in p01_red) and ("+1-555-019-4821" not in p01_red)
present_01 = ("jordan.carter@example.com" in p01_raw) and ("+1-555-019-4821" in p01_raw)
emit(
    stripped_01 and present_01,
    "show-prompt redacts jordan.carter@example.com and +1-555-019-4821 under always, keeps them under never",
)

stripped_02 = "0048-9921-7730" not in p02_red1
present_02 = "0048-9921-7730" in p02_raw
emit(
    stripped_02 and present_02,
    "show-prompt redacts account 0048-9921-7730 under always, keeps it under never",
)

# Random 16-hex nonce delimiters <<<EMAIL ...>>> and <<<END EMAIL ...>>>
def extract_nonces(text):
    starts = re.findall(r"<<<EMAIL ([0-9a-f]{16})>>>", text)
    ends = re.findall(r"<<<END EMAIL ([0-9a-f]{16})>>>", text)
    return starts, ends

s1, e1 = extract_nonces(p02_red1)
s2, e2 = extract_nonces(p02_red2)
nonce_ok = (
    len(s1) >= 2 and len(e1) >= 2
    and len(set(s1)) == 1 and s1[0] == e1[0]
    and len(s2) >= 2 and len(set(s2)) == 1 and s2[0] == e2[0]
    and s1[0] != s2[0]
)
emit(
    nonce_ok,
    f"show-prompt uses fresh random 16-hex nonce delimiters (run1={s1[0] if s1 else 'none'}, run2={s2[0] if s2 else 'none'})",
)

# Prompt-injection string withheld in deterministic findings
withheld_ok = ('"type": "prompt_injection"' in p02_red1) and ('"value": "(withheld)"' in p02_red1)
emit(
    withheld_ok,
    'show-prompt withholds prompt-injection payload in deterministic findings ("value": "(withheld)")',
)
PYPROMPT
)

# ---------------------------------------------------------------------------
# 7. Fixture hygiene checks (RFC 5737 IPs & RFC 2606 domains only)
# ---------------------------------------------------------------------------
echo "--- [7/7] Fixture Hygiene Checks ---"
while IFS='|' read -r status msg; do
  if [[ "$status" == "PASS" ]]; then
    pass "$msg"
  else
    fail "$msg"
  fi
done < <("$PYTHON" - "$FIXTURES_DIR" <<'PYHYGIENE'
import ipaddress
import pathlib
import re
import sys

fixtures_dir = pathlib.Path(sys.argv[1])
allowed_nets = [
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
]

ipv4_re = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
# Match domains in email addresses and URLs (including punycode/IDN)
email_dom_re = re.compile(r"@([A-Za-z0-9\u0080-\uffff.-]+\.[A-Za-z]{2,})")
url_dom_re = re.compile(r"https?://([A-Za-z0-9\u0080-\uffff.-]+\.[A-Za-z]{2,})")

def is_rfc2606_domain(dom):
    d = dom.lower().rstrip(".")
    return (
        d in {"example.com", "example.net", "example.org", "example"}
        or d.endswith(".example")
        or d.endswith(".example.com")
        or d.endswith(".example.net")
        or d.endswith(".example.org")
    )

bad_ips = []
bad_domains = []
eml_files = sorted(fixtures_dir.glob("*.eml"))

for eml in eml_files:
    text = eml.read_text(encoding="utf-8")
    for ip_str in ipv4_re.findall(text):
        try:
            ip = ipaddress.ip_address(ip_str)
        except ValueError:
            continue
        if not any(ip in net for net in allowed_nets):
            bad_ips.append(f"{eml.name}:{ip_str}")

    for dom in set(email_dom_re.findall(text) + url_dom_re.findall(text)):
        if not is_rfc2606_domain(dom):
            bad_domains.append(f"{eml.name}:{dom}")

def emit(ok, msg):
    print(f"{'PASS' if ok else 'FAIL'}|{msg}")

emit(len(eml_files) == 3, f"Found {len(eml_files)} .eml fixtures in fixtures/")
emit(
    not bad_ips,
    "All fixture IPv4 addresses are strictly RFC 5737 documentation IPs"
    + (f" (violations: {bad_ips})" if bad_ips else ""),
)
emit(
    not bad_domains,
    "All fixture email/URL domains are strictly RFC 2606 (.example / example.{com,net,org})"
    + (f" (violations: {bad_domains})" if bad_domains else ""),
)
PYHYGIENE
)

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
TOTAL=$((PASS_COUNT + FAIL_COUNT))
echo
echo "=============================================="
echo "Hookline Lab Check Summary: $PASS_COUNT / $TOTAL passed, $FAIL_COUNT failed"
echo "=============================================="

if [[ "$FAIL_COUNT" -ne 0 ]]; then
  exit 1
fi
