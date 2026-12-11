#!/usr/bin/env bash
# CTIParsor live-lab verification checks
# Runs inside the Ubuntu 24.04 lab vee em against ~/cti-lab/out/ and the pinned CTIParsor container.
set -euo pipefail

WORKDIR="${WORKDIR:-$HOME/cti-lab}"
OUT_DIR="${OUT_DIR:-$WORKDIR/out}"
INPUT_DIR="${INPUT_DIR:-$WORKDIR/input}"
CTI_VERSION="1.0.0"
CTI_DIGEST="sha256:93fc081530d1f7f014221935ffb05ba2ecf3fa166e4de6af483806c5621af28d"
CTI_IMAGE="ghcr.io/stixaly/ctiparsor@${CTI_DIGEST}"

PASS_COUNT=0
FAIL_COUNT=0

pass() {
    echo "[PASS] $1"
    PASS_COUNT=$((PASS_COUNT + 1))
}

fail() {
    echo "[FAIL] $1" >&2
    FAIL_COUNT=$((FAIL_COUNT + 1))
}

echo "============================================================"
echo "CTIParsor Live-Lab Automated Checks"
echo "============================================================"

# ------------------------------------------------------------
# 1. Installed CTIParsor version, image digest & pinned packages
# ------------------------------------------------------------
echo ""
echo "--- [Check 1] Versions & pinned dependencies ---"

if [ -s "$OUT_DIR/versions.txt" ]; then
    pass "versions.txt exists and is non-empty"
else
    fail "versions.txt is missing or empty at $OUT_DIR/versions.txt"
fi

if grep -qx "ctiparsor_version=${CTI_VERSION}" "$OUT_DIR/versions.txt" 2>/dev/null; then
    pass "Recorded CTIParsor version is ${CTI_VERSION}"
else
    fail "Recorded CTIParsor version does not match ${CTI_VERSION}"
fi

if grep -qx "ctiparsor_image=${CTI_IMAGE}" "$OUT_DIR/versions.txt" 2>/dev/null; then
    pass "Recorded CTIParsor image digest matches pinned GHCR digest"
else
    fail "Recorded CTIParsor image digest does not match ${CTI_IMAGE}"
fi

if docker image inspect "$CTI_IMAGE" >/dev/null 2>&1; then
    pass "Pinned container image is present in local Docker engine"
else
    fail "Pinned container image ${CTI_IMAGE} not found in local Docker engine"
fi

if grep -q "ollama_model=qwen3:8b" "$OUT_DIR/versions.txt" 2>/dev/null && ollama list | awk '$1=="qwen3:8b"{found=1} END{exit !found}'; then
    pass "Local Ollama qwen3:8b is installed and recorded"
else
    fail "Local Ollama qwen3:8b missing or not recorded in versions.txt"
fi

# Verify pinned Python packages in container match lab/requirements.txt and versions.txt
PINNED_PKGS=(
    "fastapi==0.141.1"
    "openai==2.54.0"
    "pydantic==2.13.5"
    "pydantic_core==2.46.5"
    "spacy==3.8.16"
    "spacy-legacy==3.0.12"
    "spacy-loggers==1.0.5"
    "stix2==3.0.2"
    "stix2-patterns==2.1.2"
    "stix2-validator==3.3.1"
    "uvicorn==0.54.0"
)

LIVE_FREEZE="$(docker run --rm --entrypoint pip "$CTI_IMAGE" list --format=freeze)"
PKG_MISMATCH=0
for pin in "${PINNED_PKGS[@]}"; do
    if ! printf '%s\n' "$LIVE_FREEZE" | grep -qx "$pin"; then
        fail "Container pip freeze missing expected pin: $pin"
        PKG_MISMATCH=1
    fi
    if ! grep -qx "$pin" "$OUT_DIR/versions.txt" 2>/dev/null; then
        fail "versions.txt missing expected pin: $pin"
        PKG_MISMATCH=1
    fi
done
if [ "$PKG_MISMATCH" -eq 0 ]; then
    pass "All ${#PINNED_PKGS[@]} pinned Python packages match live container and versions.txt"
fi

# ------------------------------------------------------------
# 2. Deterministic no-LLM STIX 2.1 bundle & live validation
# ------------------------------------------------------------
echo ""
echo "--- [Check 2] Deterministic no-LLM STIX 2.1 bundle ---"

if [ -s "$OUT_DIR/nollm_bundle.json" ]; then
    pass "nollm_bundle.json exists and is non-empty"
else
    fail "nollm_bundle.json is missing or empty"
fi

if docker run --rm --entrypoint stix2_validator -v "$OUT_DIR:/out:ro" "$CTI_IMAGE" /out/nollm_bundle.json >/dev/null 2>&1; then
    pass "nollm_bundle.json passes live stix2_validator (STIX 2.1)"
else
    fail "nollm_bundle.json failed live stix2_validator"
fi

if python3 - "$OUT_DIR/nollm_bundle.json" "$OUT_DIR/nollm_run.log" <<'PYEOF'
import collections, json, pathlib, re, sys

bundle_path = pathlib.Path(sys.argv[1])
log_path = pathlib.Path(sys.argv[2])

data = json.loads(bundle_path.read_text(encoding="utf-8"))
assert data.get("type") == "bundle", f"Expected type=bundle, got {data.get('type')}"
objs = data.get("objects", [])
assert isinstance(objs, list) and len(objs) > 0, "Bundle has no objects"

# Verify STIX 2.1 spec_version on objects
spec_versions = {o.get("spec_version") for o in objs if "spec_version" in o}
assert "2.1" in spec_versions, f"No STIX 2.1 objects found; spec_versions={spec_versions}"
assert all(v == "2.1" for v in spec_versions), f"Unexpected spec_versions={spec_versions}"

counts = collections.Counter(o.get("type") for o in objs)
assert counts.get("indicator", 0) > 0, "Expected non-zero indicator objects"
assert counts.get("ipv4-addr", 0) >= 3, f"Expected >=3 ipv4-addr objects, got {counts.get('ipv4-addr', 0)}"
assert counts.get("domain-name", 0) >= 2, f"Expected >=2 domain-name objects, got {counts.get('domain-name', 0)}"

raw = bundle_path.read_text(encoding="utf-8")
for expected in ("192.0.2.44", "198.51.100.77", "203.0.113.19", "c2.example.net", "updates.example.org", "CVE-2099-0001"):
    assert expected in raw, f"Expected indicator {expected} missing from nollm_bundle.json"

log_text = log_path.read_text(encoding="utf-8", errors="replace")
assert re.search(r"Validation complete .* validated", log_text), "nollm_run.log missing validation confirmation"

print(f"  nollm_bundle.json: total_objects={len(objs)}, types={dict(sorted(counts.items()))}")
PYEOF
then
    pass "nollm_bundle.json structure, STIX 2.1 spec_version, expected indicators, and object counts verified"
else
    fail "nollm_bundle.json structural/content assertions failed"
fi

# ------------------------------------------------------------
# 3. Local Ollama qwen3:8b enriched STIX 2.1 bundle & evidence stage
# ------------------------------------------------------------
echo ""
echo "--- [Check 3] Local Ollama qwen3:8b enriched STIX 2.1 bundle ---"

if [ -s "$OUT_DIR/ollama_bundle.json" ]; then
    pass "ollama_bundle.json exists and is non-empty"
else
    fail "ollama_bundle.json is missing or empty"
fi

if docker run --rm --entrypoint stix2_validator -v "$OUT_DIR:/out:ro" "$CTI_IMAGE" /out/ollama_bundle.json >/dev/null 2>&1; then
    pass "ollama_bundle.json passes live stix2_validator (STIX 2.1)"
else
    fail "ollama_bundle.json failed live stix2_validator"
fi

if python3 - "$OUT_DIR/ollama_bundle.json" "$OUT_DIR/ollama_run.log" "$OUT_DIR/summary.json" <<'PYEOF'
import collections, json, pathlib, re, sys

bundle_path = pathlib.Path(sys.argv[1])
log_path = pathlib.Path(sys.argv[2])
summary_path = pathlib.Path(sys.argv[3])

data = json.loads(bundle_path.read_text(encoding="utf-8"))
assert data.get("type") == "bundle", f"Expected type=bundle, got {data.get('type')}"
objs = data.get("objects", [])
assert isinstance(objs, list) and len(objs) > 0, "Ollama bundle has no objects"

spec_versions = {o.get("spec_version") for o in objs if "spec_version" in o}
assert "2.1" in spec_versions and all(v == "2.1" for v in spec_versions), f"Unexpected spec_versions={spec_versions}"

summary = json.loads(summary_path.read_text(encoding="utf-8"))
ol = summary.get("ollama_enriched", {})
nl = summary.get("deterministic_nollm", {})

assert ol.get("exit_code") == 0, f"Expected ollama exit_code=0, got {ol.get('exit_code')}"
assert isinstance(ol.get("elapsed_seconds"), int) and ol["elapsed_seconds"] > 0, "Ollama elapsed_seconds not recorded"
assert ol.get("stix_valid") is True, "summary.json does not record ollama stix_valid=true"

log_text = log_path.read_text(encoding="utf-8", errors="replace")
assert re.search(r"Validation complete .* validated", log_text), "ollama_run.log missing validation confirmation"

# Confirm enrichment over no-LLM baseline and Stage 3d/3f evidence verification
assert ol.get("stage3d_relationships_total") is not None, "Stage 3d relationship verification metrics missing"
assert ol.get("stage3f_ttps_rejected") is not None, "Stage 3f TTP verification metrics missing"
assert ol.get("stage3f_ttps_rejected", 0) > 0, f"Expected Stage 3f to reject ungrounded TTPs, got {ol.get('stage3f_ttps_rejected')}"

counts = collections.Counter(o.get("type") for o in objs)
nollm_total = nl.get("total_objects", 0)
assert len(objs) > nollm_total, f"Expected enriched bundle ({len(objs)}) > no-LLM bundle ({nollm_total})"
assert counts.get("threat-actor", 0) >= 1, "Expected Ollama enrichment to add threat-actor objects"
assert counts.get("malware", 0) >= 1, "Expected Ollama enrichment to add malware objects"
print(
    f"  ollama_bundle.json: total_objects={len(objs)} (vs nollm={nollm_total}), "
    f"elapsed={ol['elapsed_seconds']}s, "
    f"stage3d_verified={ol.get('stage3d_relationships_verified')}/{ol.get('stage3d_relationships_total')} "
    f"(refuted={ol.get('stage3d_relationships_refuted')}, held={ol.get('stage3d_relationships_held')}), "
    f"stage3f_ttps_accepted={ol.get('stage3f_ttps_accepted')}, "
    f"stage3f_ttps_rejected={ol.get('stage3f_ttps_rejected')}"
)
print(f"  ollama types={dict(sorted(counts.items()))}")
PYEOF
then
    pass "ollama_bundle.json structure, timing, and Stage 3d/3f evidence-verification metrics verified"
else
    fail "ollama_bundle.json enrichment/evidence assertions failed"
fi

# ------------------------------------------------------------
# 4. Fail-closed CI guardrail (--require-stage 3)
# ------------------------------------------------------------
echo ""
echo "--- [Check 4] Fail-closed CI guardrail (--require-stage 3) ---"

if [ -s "$OUT_DIR/ci_guardrail_result.txt" ] && [ -s "$OUT_DIR/ci_guardrail_fail.log" ]; then
    pass "CI guardrail result and log files exist"
else
    fail "CI guardrail result or log file missing"
fi

if grep -qx "ci_guardrail_pass_exit_code=0" "$OUT_DIR/ci_guardrail_result.txt" 2>/dev/null; then
    pass "CI guardrail PASS case (--require-stage 3 with Ollama) recorded exit code 0"
else
    fail "CI guardrail PASS case did not record exit code 0"
fi

RECORDED_FAIL_RC="$(awk -F= '$1=="ci_guardrail_fail_exit_code"{print $2}' "$OUT_DIR/ci_guardrail_result.txt" 2>/dev/null || echo 0)"
if [ -n "$RECORDED_FAIL_RC" ] && [ "$RECORDED_FAIL_RC" -ne 0 ] && grep -qx "ci_fail_bundle_written=no" "$OUT_DIR/ci_guardrail_result.txt" 2>/dev/null; then
    pass "CI guardrail FAIL case recorded non-zero exit (${RECORDED_FAIL_RC}) and wrote no bundle"
else
    fail "CI guardrail FAIL case did not fail closed properly (rc=${RECORDED_FAIL_RC})"
fi

# Live fail-closed CI guardrail re-check inside container
PROBE_TMP="$(mktemp -d)"
chmod 0777 "$PROBE_TMP"
set +e
docker run --rm --network host --read-only \
    --tmpfs /tmp:mode=1777 \
    --tmpfs /home/ctiparsor:uid=1001,gid=1001,mode=0700 \
    -e VISION_PROVIDER=none \
    -e HF_HUB_OFFLINE=1 \
    -v ctiparsor_cti-state:/app/state \
    -v ctiparsor_cti-cache:/app/cache \
    -v "$INPUT_DIR:/input:ro" \
    -v "$PROBE_TMP:/out" \
    "$CTI_IMAGE" \
    cli /input/fictional_advisory.md --no-llm --policy none --disable-stage 2f --require-stage 3 --output /out/probe_fail.json \
    >"$PROBE_TMP/probe.log" 2>&1
LIVE_CI_RC=$?
set -e

if [ "$LIVE_CI_RC" -ne 0 ] && [ ! -f "$PROBE_TMP/probe_fail.json" ]; then
    pass "Live fail-closed CI guardrail probe exited non-zero (${LIVE_CI_RC}) with no bundle written"
else
    fail "Live fail-closed CI guardrail probe failed (rc=${LIVE_CI_RC}, file_exists=$(test -f "$PROBE_TMP/probe_fail.json" && echo yes || echo no))"
fi
rm -rf "$PROBE_TMP"

# ------------------------------------------------------------
# 5. Fixture & output hygiene (RFC 5737 / loopback only, no secrets, lab dir present)
# ------------------------------------------------------------
echo ""
echo "--- [Check 5] Fixture & output hygiene ---"

if [ -d "$WORKDIR" ]; then
    pass "lab working directory exists ($WORKDIR)"
else
    fail "lab working directory missing ($WORKDIR)"
fi

if python3 - "$INPUT_DIR/fictional_advisory.md" "$OUT_DIR/nollm_bundle.json" "$OUT_DIR/ollama_bundle.json" "$OUT_DIR/summary.json" "$OUT_DIR/versions.txt" "$OUT_DIR/ci_guardrail_result.txt" <<'PYEOF'
import ipaddress, pathlib, re, sys

ALLOWED_NETS = [
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
    ipaddress.ip_network("127.0.0.1/32"),
]

IPV4_RE = re.compile(r"(?<![0-9.])(\d{1,3}(?:\.\d{1,3}){3})(?![0-9.])")
SECRET_RES = [
    ("AWS Access Key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("OpenAI-style key", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("GitHub PAT", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("Private Key block", re.compile(r"BEGIN [A-Z ]*PRIVATE KEY")),
    ("Windows drive path", re.compile(r"\b[A-Za-z]:\\")),
    ("vm wrapper leak", re.compile(r"tools\\vm\.cmd", re.IGNORECASE)),
]

all_ips = set()
errors = []

for p_str in sys.argv[1:]:
    p = pathlib.Path(p_str)
    if not p.exists():
        errors.append(f"Missing file for hygiene scan: {p}")
        continue
    text = p.read_text(encoding="utf-8", errors="replace")

    for match in IPV4_RE.finditer(text):
        candidate = match.group(1)
        try:
            addr = ipaddress.ip_address(candidate)
        except ValueError:
            continue
        all_ips.add(candidate)
        if not any(addr in net for net in ALLOWED_NETS):
            errors.append(f"Disallowed IPv4 {candidate} in {p.name}")

    for label, regex in SECRET_RES:
        if regex.search(text):
            errors.append(f"Forbidden pattern ({label}) found in {p.name}")

if errors:
    for e in errors:
        print(f"  HYGIENE ERROR: {e}", file=sys.stderr)
    sys.exit(1)

print(f"  Hygiene OK. All IPv4 addresses observed: {sorted(all_ips)}")
PYEOF
then
    pass "All IPv4 addresses are RFC 5737 or 127.0.0.1; no secrets, drive letters, or wrapper leaks found"
else
    fail "Fixture/output hygiene check failed"
fi

# ------------------------------------------------------------
# Final summary
# ------------------------------------------------------------
echo ""
echo "============================================================"
echo "Checks complete: PASS=${PASS_COUNT} FAIL=${FAIL_COUNT}"
echo "============================================================"

if [ "$FAIL_COUNT" -ne 0 ]; then
    exit 1
fi
exit 0
