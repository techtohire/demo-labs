# On-Camera Live Install & Demo Runbook (`~/doc-lab`)

Run every command below inside a fresh `~/doc-lab` directory in the Ubuntu 24.04 lab vee em (light terminal theme). All logs and events are 100% synthetic (RFC 5737 test addresses only), defensive only, and run locally against Ollama `qwen3:8b` on `127.0.0.1:11434` with zero cloud API keys.

Assume the lab files from this folder (`lab/fixtures/`, `lab/patches/ollama-provider.patch`, `lab/requirements.lock`, `lab/verify_gate.py`) are copied into `~/doc-lab/lab/`.

---

## Step 1 — Preflight: verify local Ollama & `qwen3:8b` (~5s)

```bash
mkdir -p ~/doc-lab && cd ~/doc-lab
python3 --version
ollama --version
ollama list
curl -s http://127.0.0.1:11434/api/tags | grep -o '"qwen3:8b"'
```

Expected: `Python 3.12.3`, `ollama version is 0.40.21`, and `"qwen3:8b"` listed on `127.0.0.1:11434`.

---

## Step 2 — Clone pinned upstream DOC-foundry & apply local Ollama patch (~10s)

```bash
git clone https://github.com/mjha-arya/DOC-foundry.git ~/doc-lab/app
cd ~/doc-lab/app
git checkout 35c79340005484daf7511f12aa6ff29a65364d72
git apply ~/doc-lab/lab/patches/ollama-provider.patch
git status -s
```

Expected: clean apply touching `src/agents.py`, `src/providers.py`, and `src/run.py` (adds local Ollama provider with `think: false` and per-call timing, plus synthetic corpus/seed-rule hooks).

---

## Step 3 — Create Python 3.12 virtualenv & install pinned dependencies (~25s)

```bash
python3 -m venv ~/doc-lab/venv
~/doc-lab/venv/bin/pip install --upgrade pip
~/doc-lab/venv/bin/pip install -r ~/doc-lab/lab/requirements.lock
~/doc-lab/venv/bin/pip freeze | grep -iE '^(langgraph|pydantic|PyYAML|fastmcp)=='
```

Expected pinned versions:
- `langgraph==1.2.25`
- `pydantic==2.14.4`
- `PyYAML==6.0.4`
- `fastmcp==4.2.7`

---

## Step 4 — Inspect the brittle initial Sigma rule & synthetic T1105 events (~10s)

```bash
cat ~/doc-lab/lab/fixtures/initial_brittle_rule.yml
cat ~/doc-lab/lab/fixtures/certutil_t1105_threat.txt
```

Point out:
- The initial rule only matches `Image|endswith: '\certutil.exe'` plus `-urlcache` / `-verifyctl`.
- All URLs use RFC 5737 documentation ranges (`198.51.100.25`, `203.0.113.10`, `192.0.2.15`) and synthetic hostnames (`ws-01.lab.internal`, `srv-files-02.lab.internal`).

---

## Step 5 — Run the live Blue-vs-Red self-repair loop on local `qwen3:8b` (~4.5–5 min on CPU)

```bash
cd ~/doc-lab/app
OLLAMA_HOST=http://127.0.0.1:11434 \
OLLAMA_MODEL=qwen3:8b \
OLLAMA_THINK=0 \
FOUNDRY_NO_CACHE=1 \
FOUNDRY_CORPUS_FILE=~/doc-lab/lab/fixtures/synthetic_events.json \
FOUNDRY_SEED_RULE=~/doc-lab/lab/fixtures/initial_brittle_rule.yml \
~/doc-lab/venv/bin/python src/run.py --ollama --max-rounds 3 \
  "$(cat ~/doc-lab/lab/fixtures/certutil_t1105_threat.txt)"
```

What happens on screen:
- Each local `qwen3:8b` call prints its exact elapsed time (`ingest` ~48s, `extract` ~58s, `red_team_r1` ~66s, `author_r2` ~20s, `red_team_r2` ~84s; ~278s total).
- **Round 1**: Brittle `certutil.exe` rule passes baseline (`TP=3, FP=0`), gets evaded by renamed-binary mutations (`3/15` mechanical mutations evaded) -> verdict `brittle` -> loops back to Blue.
- **Round 2**: Local `qwen3:8b` Blue Detection Engineer repairs the rule using `OriginalFileName` + download flags -> `TP=3, FP=0, FN=0`, `0/15` battery evasions, `0/2` Red-Team evasions -> verdict `real-coverage` (converged!).
- **Kartikeya's Gate**: Computes `HUMAN_REQUIRED`, writes the proof bundle (`rule.yml`, `report.md`, `proof.json`) with a deterministic `sha256:...` content hash, and **refuses** the unapproved deploy attempt (`EgressDenied`).

---

## Step 6 — Show the rule diff & verify the hash-bound deployment approval gate (~5s)

```bash
BUNDLE_DIR=$(ls -dt ~/doc-lab/app/Outputs/* | head -n 1)
diff -u ~/doc-lab/lab/fixtures/initial_brittle_rule.yml "$BUNDLE_DIR/rule.yml" || true

~/doc-lab/venv/bin/python ~/doc-lab/lab/verify_gate.py \
  --app-dir ~/doc-lab/app \
  --bundle-dir "$BUNDLE_DIR" \
  --brittle-rule ~/doc-lab/lab/fixtures/initial_brittle_rule.yml \
  --events ~/doc-lab/lab/fixtures/synthetic_events.json \
  --approver soc-lead
```

Expected:
- Brittle rule catches `3/3` baseline positives, `0/4` benign FP, `0/2` renamed-binary attacks.
- Hardened rule catches `3/3` baseline positives, `0/4` benign FP, `2/2` renamed-binary attacks.
- Approval gate: unapproved deploy **REFUSED**, mismatched-hash token **REFUSED**, human approval bound to the exact bundle `sha256` hash **ACCEPTED** (`deploy-record.json` written).

---

## Step 7 — Run the upstream deterministic evaluation suite (~2s)

```bash
cd ~/doc-lab/app
~/doc-lab/venv/bin/python src/run.py --evals
```

Expected: `Ran 40 tests in ~0.6s — OK`.

---

## Optional one-command full run (headless verification)

```bash
bash ~/doc-lab/lab/run_demo.sh ~/doc-lab
```
