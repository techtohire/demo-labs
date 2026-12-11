# On-Camera Live-Lab Runbook (`~/cti-lab`)

Ordered shell commands for the operator to type live inside the Ubuntu 24.04 lab VM (`demo@demo-lab`) in a fresh `~/cti-lab` directory.
All activity is defensive-only offline CTI engineering on a completely fictional threat advisory (RFC 5737 documentation addresses and RFC 2606 example domains). No cloud API keys are used.

---

## Step 1 — Create fresh lab workspace and verify local runtime (~10 seconds)

```bash
mkdir -p ~/cti-lab/input ~/cti-lab/patched ~/cti-lab/out
chmod 0777 ~/cti-lab/out
cd ~/cti-lab

docker --version
docker compose version
ollama --version
ollama list | grep qwen3:8b
```

---

## Step 2 — Download, verify, and configure official CTIParsor v1.0.0 release (~15 seconds)

```bash
version=1.0.0
digest=sha256:93fc081530d1f7f014221935ffb05ba2ecf3fa166e4de6af483806c5621af28d

curl -fsSLO "https://github.com/Stixaly/CTIParsor/releases/download/v${version}/ctiparsor-${version}.tar.gz"
curl -fsSLO "https://github.com/Stixaly/CTIParsor/releases/download/v${version}/SHA256SUMS"
sha256sum -c --ignore-missing SHA256SUMS
tar xzf "ctiparsor-${version}.tar.gz"

cd "ctiparsor-${version}"
bash setup.sh < /dev/null
echo "CTI_IMAGE=ghcr.io/stixaly/ctiparsor@${digest}" >> .env
```

---

## Step 3 — Pull the pinned CTIParsor container image (~1–2 minutes on fresh cache; ~2 seconds if already cached)

```bash
docker pull "ghcr.io/stixaly/ctiparsor@${digest}"
docker volume create ctiparsor_cti-state
docker volume create ctiparsor_cti-cache
```

Verify the pinned Python and STIX package versions inside the container (~5 seconds):

```bash
docker run --rm --entrypoint python3 "ghcr.io/stixaly/ctiparsor@${digest}" --version
docker run --rm --entrypoint pip "ghcr.io/stixaly/ctiparsor@${digest}" list --format=freeze \
  | grep -iE '^(stix2|openai|spacy|pydantic|fastapi|uvicorn)' | sort
```

---

## Step 4 — Place the fictional SOC advisory and apply the Ollama thinking-off patch (~10 seconds)

Copy `lab/fixtures/fictional_advisory.md` into `~/cti-lab/input/fictional_advisory.md` and `lab/patches/ollama-reasoning-effort.patch` into `~/cti-lab/ollama-reasoning-effort.patch`, then apply the 3-line patch to a copy of `pipeline/stage3_llm.py` (without modifying the upstream archive):

```bash
cd ~/cti-lab
cp ctiparsor-1.0.0/pipeline/stage3_llm.py patched/stage3_llm.py
patch -p2 -d patched < ollama-reasoning-effort.patch
diff -u ctiparsor-1.0.0/pipeline/stage3_llm.py patched/stage3_llm.py || true
```

---

## Step 5 — Run CTIParsor in deterministic no-LLM mode (~30 seconds cached; ~1m 45s on first NLP model download)

```bash
time docker run --rm --network host --read-only \
  --tmpfs /tmp:mode=1777 \
  --tmpfs /home/ctiparsor:uid=1001,gid=1001,mode=0700 \
  -e VISION_PROVIDER=none \
  -v ctiparsor_cti-state:/app/state \
  -v ctiparsor_cti-cache:/app/cache \
  -v "$HOME/cti-lab/input:/input:ro" \
  -v "$HOME/cti-lab/out:/out" \
  "ghcr.io/stixaly/ctiparsor@${digest}" \
  cli /input/fictional_advisory.md --no-llm --policy none --disable-stage 2f \
  --output /out/nollm_bundle.json
```

Inspect deterministic STIX 2.1 object counts (~2 seconds):

```bash
jq '{total: (.objects | length), by_type: (.objects | group_by(.type) | map({(.[0].type): length}) | add)}' \
  ~/cti-lab/out/nollm_bundle.json
```

---

## Step 6 — Run CTIParsor with local Ollama `qwen3:8b` enrichment and evidence verification (~12–13 minutes on CPU-only VM)

Note: Because `qwen3:8b` runs CPU-only inside the VM, `OLLAMA_REASONING_EFFORT=none` disables thinking tokens and `LLM_MAX_OUTPUT_TOKENS=1024` keeps replies concise. `--require-stage 3` enforces the fail-closed CI guardrail (PASS = exit code `0`).

```bash
time docker run --rm --network host --read-only \
  --tmpfs /tmp:mode=1777 \
  --tmpfs /home/ctiparsor:uid=1001,gid=1001,mode=0700 \
  -e LLM_PROVIDER=ollama \
  -e OLLAMA_BASE_URL=http://127.0.0.1:11434 \
  -e OLLAMA_MODEL=qwen3:8b \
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
  -e HF_HUB_OFFLINE=1 \
  -v ctiparsor_cti-state:/app/state \
  -v ctiparsor_cti-cache:/app/cache \
  -v "$HOME/cti-lab/patched/stage3_llm.py:/app/pipeline/stage3_llm.py:ro" \
  -v "$HOME/cti-lab/input:/input:ro" \
  -v "$HOME/cti-lab/out:/out" \
  "ghcr.io/stixaly/ctiparsor@${digest}" \
  cli /input/fictional_advisory.md --policy none --disable-stage 2f,3doc --require-stage 3 \
  --output /out/ollama_bundle.json
```

Inspect enriched STIX 2.1 object counts, actors, malware, and evidence-verified ATT&CK techniques (~2 seconds):

```bash
jq '{total: (.objects | length), by_type: (.objects | group_by(.type) | map({(.[0].type): length}) | add)}' \
  ~/cti-lab/out/ollama_bundle.json

jq -r '.objects[] | select(.type=="threat-actor" or .type=="malware" or .type=="attack-pattern") | [.type, .name, (.external_references[0].external_id // "")] | @tsv' \
  ~/cti-lab/out/ollama_bundle.json
```

---

## Step 7 — Demonstrate the fail-closed CI guardrail (~30 seconds)

Passing `--require-stage 3` alongside `--no-llm` (or when the LLM stage cannot run) forces CTIParsor to fail closed with a non-zero exit code and write no bundle:

```bash
docker run --rm --network host --read-only \
  --tmpfs /tmp:mode=1777 \
  --tmpfs /home/ctiparsor:uid=1001,gid=1001,mode=0700 \
  -e VISION_PROVIDER=none \
  -e HF_HUB_OFFLINE=1 \
  -v ctiparsor_cti-state:/app/state \
  -v ctiparsor_cti-cache:/app/cache \
  -v "$HOME/cti-lab/input:/input:ro" \
  -v "$HOME/cti-lab/out:/out" \
  "ghcr.io/stixaly/ctiparsor@${digest}" \
  cli /input/fictional_advisory.md --no-llm --policy none --disable-stage 2f --require-stage 3 \
  --output /out/ci_fail_bundle.json
echo "Exit code: $?"
ls -l ~/cti-lab/out/ci_fail_bundle.json || true
```

Expected result: `[ERREUR] stage 3 (LLM enrichment) was required but skipped: disabled`, exit code `1`, and no `ci_fail_bundle.json` written.
