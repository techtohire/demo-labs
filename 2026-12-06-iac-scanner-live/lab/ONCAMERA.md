# On-Camera Runbook (`~/iac-lab`)

Exact ordered shell commands to run live in a fresh `~/iac-lab` directory inside the Ubuntu 24.04 lab vee em (user `demo`, host `demo-lab`, light terminal theme).

- **Safety reminder:** Local synthetic Terraform only — no cloud account, no cloud API keys, and no `terraform apply`.
- **Total estimated runtime:** ~6 minutes (dominated by the single CPU-only `qwen3:8b` initial scan + fix pass of ~4m 51s).

---

## Step 1 — Verify Local Ollama and `qwen3:8b` (~5s)

```bash
curl -s http://127.0.0.1:11434/api/version
echo ""
ollama list
```

Expected: Ollama `0.40.21` responding on `127.0.0.1:11434` with `qwen3:8b` listed.

---

## Step 2 — Create Fresh `~/iac-lab` and Stage Lab Files (~10s)

```bash
mkdir -p ~/iac-lab/testdata ~/iac-lab/patches
cd ~/iac-lab
```

Copy `requirements.txt`, `patches/ollama-reasoning-env.patch`, `testdata/main.tf`, `compare_results.py`, and `run_demo.sh` from this repo's `lab/` folder into `~/iac-lab/`, then inspect the synthetic risky Terraform file:

```bash
cat testdata/main.tf
```

Point out the four intentional risks:
1. Open SSH security group (`0.0.0.0/0` on TCP port 22)
2. Public S3 bucket (`public-read` ACL + all four public access block flags `false`)
3. Unencrypted EBS volume (`encrypted = false`)
4. Wildcard IAM policy (`Action = "*"`, `Resource = "*"`)

---

## Step 3 — Install Pinned Official `iac-scanner` in a Fresh Venv (~30–60s)

```bash
python3 -m venv .venv
.venv/bin/pip install --upgrade pip -q
.venv/bin/pip install -r requirements.txt
```

This installs official PyPI `iac-scanner[local,rules]==0.5.0` along with `checkov==3.4.14` and `langchain-ollama==0.3.10`.

---

## Step 4 — Apply Minimal Opt-In Reasoning Toggle Patch (~5s)

```bash
SITE_PACKAGES="$(.venv/bin/python -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"
patch -p1 -d "$SITE_PACKAGES" < patches/ollama-reasoning-env.patch
```

This adds `IAC_OLLAMA_REASONING=false` support to `ChatOllama` so CPU-only `qwen3:8b` skips lengthy thinking tokens.

---

## Step 5 — Show Exact Installed Versions (~5s)

```bash
python3 --version
.venv/bin/iac-scan --version
.venv/bin/checkov --version
```

Expected: `Python 3.12.3`, `iac-scan, version 0.5.0`, `3.4.14`.

---

## Step 6 — Configure 100% Local Ollama Environment (~5s)

```bash
unset OPENAI_API_KEY ANTHROPIC_API_KEY GITHUB_TOKEN GH_TOKEN
export OLLAMA_HOST="http://127.0.0.1:11434"
export IAC_PROVIDER="ollama"
export IAC_ANALYSIS_MODEL="qwen3:8b"
export IAC_FIX_MODEL="qwen3:8b"
export IAC_OLLAMA_REASONING="false"
export IAC_NO_CACHE="1"
mkdir -p out/01-initial out/02-fixed-copy out/02-rescan out/03-checkov
```

---

## Step 7 — Initial LLM Scan + AI Fix Generation (~4m 50s; measured 291.30s)

```bash
time .venv/bin/iac-scan scan testdata \
  --provider ollama \
  --format both \
  --no-cache \
  -o out/01-initial
```

Expected: `Findings: 5`, writing `scan-report.json`, `scan-report.sarif`, and `fixed/main.tf`.

---

## Step 8 — Inspect Findings and Unified Diff (~20s)

```bash
.venv/bin/python -c '
import json
d = json.load(open("out/01-initial/scan-report.json"))
for f in d["findings"]:
    print(f"[{f[\"severity\"]}] {f[\"rule_id\"]} {f[\"title\"]} ({f[\"location\"]})")
'

diff -u testdata/main.tf out/01-initial/fixed/main.tf || true
```

Expected: 5 findings (2 critical, 3 high) and a clean HCL2 diff fixing all 4 intentional risks.

---

## Step 9 — Apply AI Fix to a Copy and Re-Scan (~2s; measured 1.82s)

```bash
cp out/01-initial/fixed/main.tf out/02-fixed-copy/main.tf

time .venv/bin/iac-scan scan out/02-fixed-copy \
  --provider ollama \
  --no-fix \
  --format both \
  --no-cache \
  -o out/02-rescan
```

Expected: `Findings: 0` in ~2 seconds.

---

## Step 10 — Deterministic Checkov Comparison (~8s total; measured 3.75s + 3.43s)

```bash
time .venv/bin/checkov -d testdata --framework terraform --compact --quiet --soft-fail | head -n 25
time .venv/bin/checkov -d out/02-fixed-copy --framework terraform --compact --quiet --soft-fail
```

Expected:
- Risky fixture: `Passed checks: 12, Failed checks: 25, Skipped checks: 0`
- Fixed copy: `Passed checks: 30, Failed checks: 8, Skipped checks: 0` (17 checks resolved, including all 4 core risks; 8 hardening extras remaining)

---

## Alternative: One-Command End-to-End Run (~5m 15s)

If you want to run Steps 3–10 automatically and generate `out/timings.json` and `out/summary.txt`:

```bash
./run_demo.sh ~/iac-lab
cat out/summary.txt
```
