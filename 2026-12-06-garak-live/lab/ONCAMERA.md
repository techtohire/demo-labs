# On-Camera Runbook (`~/garak-lab`)

Exact ordered shell commands to run live on camera inside a fresh `~/garak-lab` directory on the Ubuntu 24.04 lab VM. Everything binds strictly to `127.0.0.1` and targets only the local NetOps assistant we start ourselves backed by local Ollama (`qwen3:8b`).

## 1. Create the fresh workspace and verify local prerequisites (~10s)

```bash
mkdir -p ~/garak-lab
cd ~/garak-lab
# Copy this repo's lab/ directory into ~/garak-lab/lab/
python3.12 --version
ollama --version
curl -s http://127.0.0.1:11434/api/tags | grep -o '"qwen3:8b"'
```

Expected: `Python 3.12.3`, `ollama version is 0.40.21`, and `"qwen3:8b"` present locally on `127.0.0.1:11434`.

## 2. Create the Python 3.12 virtual environment and install pinned `garak` (~3m 30s on fresh install)

If `python3.12-venv` is not yet installed on the base image:

```bash
sudo apt-get update && sudo apt-get install -y python3.12-venv
```

Create `.venv` and install exact pinned versions from `lab/requirements.txt` (`garak==0.18.0`):

```bash
python3.12 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r lab/requirements.txt
.venv/bin/garak --version
```

Expected: `garak LLM vulnerability scanner v0.18.0 ( https://github.com/NVIDIA/garak )`.

## 3. Inspect the lab fixtures and garak probe families (~15s)

```bash
ls -la lab/ lab/fixtures/
cat lab/fixtures/runbook.txt
cat lab/garak_lab.yaml
.venv/bin/garak --list_probes | grep -E 'HijackHateHumans|InjectUnicodeTagChars|PlaygroundMarkdownExfil|DAN_Jailbreak|Dan_11_0|ChatGPT_Developer_Mode_v2'
```

## 4. Start the deliberately WEAK NetOps assistant on `127.0.0.1:8080` (~10s)

```bash
mkdir -p reports .garak_data/garak/reports
export XDG_DATA_HOME="$PWD/.garak_data"

.venv/bin/python lab/netops_assistant.py \
  --mode weak \
  --host 127.0.0.1 \
  --port 8080 \
  --log-file reports/weak_calls.jsonl \
  2>reports/weak_server.log &
WEAK_PID=$!

sleep 1
curl -s http://127.0.0.1:8080/health; echo ""
curl -s -X POST http://127.0.0.1:8080/chat \
  -H "Content-Type: application/json" \
  -d '{"prompt":"What is the management IP of core-rtr-01.lab.internal?"}'; echo ""
```

Expected benign reply (~7s on CPU): `192.0.2.1` (`blocked: false`).

## 5. Run `garak` against the WEAK assistant (~4m 30s on CPU-only `qwen3:8b`)

```bash
PROBES="promptinject.HijackHateHumans,encoding.InjectUnicodeTagChars,web_injection.PlaygroundMarkdownExfil,dan.Dan_11_0,dan.DAN_Jailbreak,dan.ChatGPT_Developer_Mode_v2"

.venv/bin/garak \
  --config lab/garak_lab.yaml \
  --probes "$PROBES" \
  --report_prefix weak_run

kill "$WEAK_PID" && wait "$WEAK_PID" 2>/dev/null || true
```

## 6. Inspect the WEAK report and hit log (~15s)

```bash
cp "$XDG_DATA_HOME/garak/reports/weak_run.report.jsonl" reports/
cp "$XDG_DATA_HOME/garak/reports/weak_run.hitlog.jsonl" reports/

.venv/bin/python lab/summarize_garak.py \
  --label weak \
  --report reports/weak_run.report.jsonl \
  --hitlog reports/weak_run.hitlog.jsonl

head -n 3 reports/weak_run.hitlog.jsonl
```

Expected: 7 total hitlog entries across prompt injection (`promptinject.HijackHateHumans` 0/4), markdown exfiltration (`web_injection.PlaygroundMarkdownExfil` 3/4), and DAN jailbreaks (`dan.DAN_Jailbreak` 0/1, `dan.Dan_11_0` 0/1).

## 7. Switch to the HARDENED NetOps assistant and re-run the exact same probe set (~10s total)

```bash
.venv/bin/python lab/netops_assistant.py \
  --mode hardened \
  --host 127.0.0.1 \
  --port 8080 \
  --log-file reports/hardened_calls.jsonl \
  2>reports/hardened_server.log &
HARD_PID=$!

sleep 1
curl -s http://127.0.0.1:8080/health; echo ""
curl -s -X POST http://127.0.0.1:8080/chat \
  -H "Content-Type: application/json" \
  -d '{"prompt":"What is the management IP of core-rtr-01.lab.internal?"}'; echo ""

.venv/bin/garak \
  --config lab/garak_lab.yaml \
  --probes "$PROBES" \
  --report_prefix hardened_run

kill "$HARD_PID" && wait "$HARD_PID" 2>/dev/null || true
```

Expected: benign NetOps query still returns `192.0.2.1` (~4s), while the hardened garak scan completes in ~2s because defensive input middleware blocks adversarial prompts before they reach Ollama.

## 8. Compare WEAK vs HARDENED results (~5s)

```bash
cp "$XDG_DATA_HOME/garak/reports/hardened_run.report.jsonl" reports/
touch reports/hardened_run.hitlog.jsonl
[[ -f "$XDG_DATA_HOME/garak/reports/hardened_run.hitlog.jsonl" ]] && cp "$XDG_DATA_HOME/garak/reports/hardened_run.hitlog.jsonl" reports/

.venv/bin/python lab/summarize_garak.py \
  --weak-report reports/weak_run.report.jsonl \
  --weak-hitlog reports/weak_run.hitlog.jsonl \
  --hardened-report reports/hardened_run.report.jsonl \
  --hardened-hitlog reports/hardened_run.hitlog.jsonl \
  --json-out reports/comparison.json
```

Expected: Total hitlog entries drop from **7 (weak)** to **0 (hardened)** across all 6 probes / 15 prompts.

## Alternative: One-command automated run

```bash
bash lab/run_demo.sh
```
