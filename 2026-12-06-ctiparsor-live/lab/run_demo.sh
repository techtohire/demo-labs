#!/usr/bin/env bash
# CTIParsor live-lab end-to-end demo script
# Runs inside the Ubuntu 24.04 lab vee em (user: demo, host: demo-lab).
# Defensive-only offline CTI engineering using a fictional threat advisory.
set -euo pipefail

CTI_VERSION="1.0.0"
CTI_DIGEST="sha256:93fc081530d1f7f014221935ffb05ba2ecf3fa166e4de6af483806c5621af28d"
CTI_IMAGE="ghcr.io/stixaly/ctiparsor@${CTI_DIGEST}"
OLLAMA_URL="http://127.0.0.1:11434"
OLLAMA_MODEL="qwen3:8b"

WORKDIR="${WORKDIR:-$HOME/cti-lab}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FIXTURE_SRC="${FIXTURE_SRC:-$SCRIPT_DIR/fixtures/fictional_advisory.md}"
PATCH_SRC="${PATCH_SRC:-$SCRIPT_DIR/patches/ollama-reasoning-effort.patch}"

INSTALL_DIR="$WORKDIR/ctiparsor-${CTI_VERSION}"
INPUT_DIR="$WORKDIR/input"
PATCHED_DIR="$WORKDIR/patched"
OUT_DIR="$WORKDIR/out"

mkdir -p "$WORKDIR" "$INPUT_DIR" "$PATCHED_DIR" "$OUT_DIR"
chmod 0777 "$OUT_DIR"

# Copy fixture into working input directory
if [ -f "$FIXTURE_SRC" ]; then
    if [ "$(realpath "$FIXTURE_SRC")" != "$(realpath -m "$INPUT_DIR/fictional_advisory.md")" ]; then
        cp "$FIXTURE_SRC" "$INPUT_DIR/fictional_advisory.md"
    fi
elif [ ! -f "$INPUT_DIR/fictional_advisory.md" ]; then
    echo "ERROR: fictional_advisory.md not found at $FIXTURE_SRC or $INPUT_DIR" >&2
    exit 1
fi

# 1. Official upstream release install (idempotent for fresh or existing WORKDIR)
if [ ! -d "$INSTALL_DIR" ]; then
    echo "=== [Install] Downloading CTIParsor v${CTI_VERSION} official release ==="
    (
        cd "$WORKDIR"
        curl -fsSLO "https://github.com/Stixaly/CTIParsor/releases/download/v${CTI_VERSION}/ctiparsor-${CTI_VERSION}.tar.gz"
        curl -fsSLO "https://github.com/Stixaly/CTIParsor/releases/download/v${CTI_VERSION}/SHA256SUMS"
        sha256sum -c --ignore-missing SHA256SUMS
        tar xzf "ctiparsor-${CTI_VERSION}.tar.gz"
    )
fi

if [ ! -f "$INSTALL_DIR/.env" ]; then
    (
        cd "$INSTALL_DIR"
        bash setup.sh < /dev/null
        echo "CTI_IMAGE=${CTI_IMAGE}" >> .env
    )
fi

if ! docker image inspect "$CTI_IMAGE" >/dev/null 2>&1; then
    echo "=== [Install] Pulling pinned container image ==="
    docker pull "$CTI_IMAGE"
fi

# Ensure named volumes exist (matches official compose.yaml volume names)
docker volume create ctiparsor_cti-state >/dev/null
docker volume create ctiparsor_cti-cache >/dev/null

# Apply small disclosed patch to a copy of pipeline/stage3_llm.py (never modifies upstream archive)
cp "$INSTALL_DIR/pipeline/stage3_llm.py" "$PATCHED_DIR/stage3_llm.py"
if [ -f "$PATCH_SRC" ]; then
    patch -p2 -d "$PATCHED_DIR" < "$PATCH_SRC" >/dev/null
elif [ -f "$WORKDIR/patches/ollama-reasoning-effort.patch" ]; then
    patch -p2 -d "$PATCHED_DIR" < "$WORKDIR/patches/ollama-reasoning-effort.patch" >/dev/null
else
    echo "ERROR: ollama-reasoning-effort.patch not found" >&2
    exit 1
fi

# 2. Record exact installed versions
echo "=== [Step 1] Recording exact versions ==="
{
    echo "ctiparsor_version=${CTI_VERSION}"
    echo "ctiparsor_image=${CTI_IMAGE}"
    echo "upstream_url=https://github.com/Stixaly/CTIParsor"
    echo "docker_version=$(docker --version)"
    echo "docker_compose_version=$(docker compose version)"
    echo "ollama_version=$(ollama --version 2>&1 | head -n 1)"
    echo "ollama_model=${OLLAMA_MODEL}"
    echo "ollama_model_list=$(ollama list | awk '$1=="qwen3:8b"{print $1, $2, $3, $4}')"
    echo "container_python=$(docker run --rm --entrypoint python3 "$CTI_IMAGE" --version)"
    echo "--- container_packages ---"
    docker run --rm --entrypoint pip "$CTI_IMAGE" list --format=freeze \
        | grep -iE '^(stix2|openai|spacy|pydantic|fastapi|uvicorn)' | sort
} > "$OUT_DIR/versions.txt"
cat "$OUT_DIR/versions.txt"

# Detect whether HuggingFace NLP models are already cached in ctiparsor_cti-cache
HF_OFFLINE_FLAG="0"
if docker run --rm --entrypoint sh -v ctiparsor_cti-cache:/app/cache "$CTI_IMAGE" \
    -c 'ls /app/cache/hub/models--sentence-transformers--all-MiniLM-L6-v2 >/dev/null 2>&1 && ls /app/cache/hub/models--urchade--gliner_large-v2.1 >/dev/null 2>&1'; then
    HF_OFFLINE_FLAG="1"
fi

# 3. Deterministic no-LLM run
echo "=== [Step 2] Running CTIParsor in deterministic no-LLM mode ==="
rm -f "$OUT_DIR/nollm_bundle.json"
NOLLM_START=$(date +%s)
set +e
docker run --rm --network host --read-only \
    --tmpfs /tmp:mode=1777 \
    --tmpfs /home/ctiparsor:uid=1001,gid=1001,mode=0700 \
    -e VISION_PROVIDER=none \
    -e HF_HUB_OFFLINE="$HF_OFFLINE_FLAG" \
    -v ctiparsor_cti-state:/app/state \
    -v ctiparsor_cti-cache:/app/cache \
    -v "$INPUT_DIR:/input:ro" \
    -v "$OUT_DIR:/out" \
    "$CTI_IMAGE" \
    cli /input/fictional_advisory.md --no-llm --policy none --disable-stage 2f --output /out/nollm_bundle.json \
    >"$OUT_DIR/nollm_run.log" 2>&1
NOLLM_RC=$?
set -e
NOLLM_END=$(date +%s)
NOLLM_ELAPSED=$((NOLLM_END - NOLLM_START))
echo "Deterministic no-LLM exit_code=${NOLLM_RC} elapsed=${NOLLM_ELAPSED}s"
if [ "$NOLLM_RC" -ne 0 ] || [ ! -f "$OUT_DIR/nollm_bundle.json" ]; then
    echo "ERROR: Deterministic no-LLM run failed" >&2
    tail -n 30 "$OUT_DIR/nollm_run.log" >&2
    exit 1
fi

# After Step 2, HuggingFace models are guaranteed cached; run remaining steps fully offline
HF_OFFLINE_FLAG="1"

# 4. Local Ollama qwen3:8b enriched run (with --require-stage 3 CI guardrail PASS)
echo "=== [Step 3] Running CTIParsor with local Ollama ${OLLAMA_MODEL} (thinking off, --require-stage 3) ==="
rm -f "$OUT_DIR/ollama_bundle.json"
OLLAMA_START=$(date +%s)
set +e
docker run --rm --network host --read-only \
    --tmpfs /tmp:mode=1777 \
    --tmpfs /home/ctiparsor:uid=1001,gid=1001,mode=0700 \
    -e LLM_PROVIDER=ollama \
    -e OLLAMA_BASE_URL="$OLLAMA_URL" \
    -e OLLAMA_MODEL="$OLLAMA_MODEL" \
    -e OLLAMA_REASONING_EFFORT=none \
    -e LLM_MAX_OUTPUT_TOKENS=1024 \
    -e LLM_PARALLELISM=1 \
    -e LLM_TIMEOUT=600 \
    -e LLM_TEMPERATURE=0 \
    -e LLM_SEED=13 \
    -e VISION_PROVIDER=none \
    -e ENABLE_STIX_VERIFICATION=true \
    -e ENABLE_TTP_VERIFICATION=true \
    -e TTP_MODE=select \
    -e HF_HUB_OFFLINE="$HF_OFFLINE_FLAG" \
    -v ctiparsor_cti-state:/app/state \
    -v ctiparsor_cti-cache:/app/cache \
    -v "$PATCHED_DIR/stage3_llm.py:/app/pipeline/stage3_llm.py:ro" \
    -v "$INPUT_DIR:/input:ro" \
    -v "$OUT_DIR:/out" \
    "$CTI_IMAGE" \
    cli /input/fictional_advisory.md --policy none --disable-stage 2f,3doc --require-stage 3 --output /out/ollama_bundle.json \
    >"$OUT_DIR/ollama_run.log" 2>&1
OLLAMA_RC=$?
set -e
OLLAMA_END=$(date +%s)
OLLAMA_ELAPSED=$((OLLAMA_END - OLLAMA_START))
echo "Ollama qwen3:8b exit_code=${OLLAMA_RC} elapsed=${OLLAMA_ELAPSED}s"
if [ "$OLLAMA_RC" -ne 0 ] || [ ! -f "$OUT_DIR/ollama_bundle.json" ]; then
    echo "ERROR: Ollama enriched run failed" >&2
    tail -n 30 "$OUT_DIR/ollama_run.log" >&2
    exit 1
fi

# 5. Fail-closed CI guardrail demonstration (--require-stage 3 with --no-llm -> must exit non-zero)
echo "=== [Step 4] Demonstrating fail-closed CI guardrail (--require-stage 3 with --no-llm) ==="
rm -f "$OUT_DIR/ci_fail_bundle.json"
CI_START=$(date +%s)
set +e
docker run --rm --network host --read-only \
    --tmpfs /tmp:mode=1777 \
    --tmpfs /home/ctiparsor:uid=1001,gid=1001,mode=0700 \
    -e VISION_PROVIDER=none \
    -e HF_HUB_OFFLINE="$HF_OFFLINE_FLAG" \
    -v ctiparsor_cti-state:/app/state \
    -v ctiparsor_cti-cache:/app/cache \
    -v "$INPUT_DIR:/input:ro" \
    -v "$OUT_DIR:/out" \
    "$CTI_IMAGE" \
    cli /input/fictional_advisory.md --no-llm --policy none --disable-stage 2f --require-stage 3 --output /out/ci_fail_bundle.json \
    >"$OUT_DIR/ci_guardrail_fail.log" 2>&1
CI_FAIL_RC=$?
set -e
CI_END=$(date +%s)
CI_ELAPSED=$((CI_END - CI_START))
echo "CI guardrail fail-closed exit_code=${CI_FAIL_RC} elapsed=${CI_ELAPSED}s"
if [ "$CI_FAIL_RC" -eq 0 ]; then
    echo "ERROR: Expected non-zero exit code for fail-closed CI guardrail" >&2
    exit 1
fi

{
    echo "ci_guardrail_pass_exit_code=${OLLAMA_RC}"
    echo "ci_guardrail_fail_exit_code=${CI_FAIL_RC}"
    echo "ci_guardrail_fail_elapsed_s=${CI_ELAPSED}"
    echo "ci_guardrail_fail_message=$(grep -m1 'stage 3' "$OUT_DIR/ci_guardrail_fail.log" | tr -s ' ')"
    echo "ci_fail_bundle_written=$(test -f "$OUT_DIR/ci_fail_bundle.json" && echo yes || echo no)"
} > "$OUT_DIR/ci_guardrail_result.txt"

# 6. Generate clean machine-readable and human-readable summaries
python3 - "$OUT_DIR" "$NOLLM_RC" "$NOLLM_ELAPSED" "$OLLAMA_RC" "$OLLAMA_ELAPSED" "$CI_FAIL_RC" "$CI_ELAPSED" <<'PYEOF'
import collections, json, pathlib, re, sys

out_dir = pathlib.Path(sys.argv[1])
nollm_rc, nollm_s = int(sys.argv[2]), int(sys.argv[3])
ollama_rc, ollama_s = int(sys.argv[4]), int(sys.argv[5])
ci_fail_rc, ci_fail_s = int(sys.argv[6]), int(sys.argv[7])

def summarize_bundle(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    objs = data.get("objects", [])
    counts = dict(sorted(collections.Counter(o["type"] for o in objs).items()))
    ttps = []
    actors = []
    malware = []
    for o in objs:
        t = o.get("type")
        if t == "attack-pattern":
            refs = [r.get("external_id") for r in o.get("external_references", []) if r.get("external_id")]
            ttps.append({"name": o.get("name"), "mitre_id": refs[0] if refs else ""})
        elif t == "threat-actor":
            actors.append(o.get("name"))
        elif t == "malware":
            malware.append(o.get("name"))
    return {
        "total_objects": len(objs),
        "counts_by_type": counts,
        "threat_actors": actors,
        "malware": malware,
        "attack_patterns": ttps,
    }

nollm_sum = summarize_bundle(out_dir / "nollm_bundle.json")
ollama_sum = summarize_bundle(out_dir / "ollama_bundle.json")

ollama_log = (out_dir / "ollama_run.log").read_text(encoding="utf-8", errors="replace")
m_3d = re.search(r"Verification:\s*(\d+)/(\d+)\s+relationships verified,\s*(\d+)\s+refuted,\s*(\d+)\s+held", ollama_log)
m_3f = re.search(r"3f\s+TTP verification\s+ran\s+ok=(\d+),\s*unparsed=(\d+),\s*failed=(\d+),\s*rejected=(\d+)", ollama_log)
m_val_nollm = re.search(r"5\s+validation\s+ran\s+valid=1,\s*unverified=0,\s*warnings=(\d+)", (out_dir / "nollm_run.log").read_text(encoding="utf-8", errors="replace"))
m_val_ollama = re.search(r"5\s+validation\s+ran\s+valid=1,\s*unverified=0,\s*warnings=(\d+)", ollama_log)

summary = {
    "ctiparsor_version": "1.0.0",
    "ollama_model": "qwen3:8b",
    "deterministic_nollm": {
        "exit_code": nollm_rc,
        "elapsed_seconds": nollm_s,
        "stix_valid": bool(m_val_nollm),
        "validation_warnings": int(m_val_nollm.group(1)) if m_val_nollm else None,
        **nollm_sum,
    },
    "ollama_enriched": {
        "exit_code": ollama_rc,
        "elapsed_seconds": ollama_s,
        "stix_valid": bool(m_val_ollama),
        "validation_warnings": int(m_val_ollama.group(1)) if m_val_ollama else None,
        "stage3d_relationships_verified": int(m_3d.group(1)) if m_3d else None,
        "stage3d_relationships_total": int(m_3d.group(2)) if m_3d else None,
        "stage3d_relationships_refuted": int(m_3d.group(3)) if m_3d else None,
        "stage3d_relationships_held": int(m_3d.group(4)) if m_3d else None,
        "stage3f_ttps_accepted": len(ollama_sum["attack_patterns"]),
        "stage3f_ttps_rejected": int(m_3f.group(4)) if m_3f else None,
        **ollama_sum,
    },
    "ci_guardrail": {
        "pass_exit_code": ollama_rc,
        "fail_exit_code": ci_fail_rc,
        "fail_elapsed_seconds": ci_fail_s,
        "fail_bundle_written": (out_dir / "ci_fail_bundle.json").exists(),
    },
}

(out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
print(json.dumps(summary, indent=2))
PYEOF

echo "=== [Done] All outputs written to $OUT_DIR ==="
