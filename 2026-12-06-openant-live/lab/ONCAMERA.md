# On-Camera Live Runbook (`~/openant-lab`)

Ordered shell commands for recording the live install, configuration, local HTTP checks, and OpenAnt two-stage scans inside a fresh `~/openant-lab` workspace on Ubuntu 24.04 with local Ollama (`qwen3:8b`).

> **Scope notice (state on screen):** Every command and HTTP check below targets **only `127.0.0.1`** inside this isolated lab vee em. Never run these tests against third-party or public systems.

---

## Rough Durations (from our verified CPU-only run on 8 vCPU / 15 GiB RAM)

| Step | Observed Duration | Notes |
| --- | --- | --- |
| 1. Install `python3-venv` & `python3-pip` | ~15–25s | Apt packages on fresh base |
| 2. Clone `knostic/OpenAnt` + checkout pinned commit | ~5s | Commit `22c2003a1cc181a4a564ce55aba575f1a77afb85` |
| 3. Create venv + `pip install ./libs/openant-core` + Flask | ~30–45s | Installs `openant==0.1.0`, `Flask==3.1.0`, `Werkzeug==3.1.3` |
| 4. Configure `~/.config/openant/config.json` + start proxy + warm `qwen3:8b` | ~12s | Cold load ~10s, warm probe ~1s |
| 5. Live HTTP smoke test (`app_vuln` on `127.0.0.1:5050`) | ~3s | 6 requests (SQLi returns 6 rows, CMDi prints `lab-marker-ok`, `/api/status` rejects with 400) |
| 6. `openant scan` on `app_vuln` (`--verify --workers 1`) | ~56.5 min (3,390s) | Parse 0.1s, App-Context 81s, Enhance 17m51s, Stage 1 Detect 11m41s, Stage 2 Verify 15m36s, Report 9m56s |
| 7. Live HTTP smoke test (`app_fixed` on `127.0.0.1:5050`) | ~3s | SQLi and CMDi both rejected with HTTP 400 |
| 8. `openant scan` on `app_fixed` (`--verify --workers 1`) | ~49.4 min (2,965s) | Parse 0.1s, App-Context 54s, Enhance 18m15s, Stage 1 Detect 12m08s, Stage 2 Verify 12m02s, Report 6m01s |

*Recording tip:* For on-camera pacing, show the live start of each `openant scan`, let a couple of units print progress, and edit/speed through the CPU-bound middle of Enhance/Detect/Verify while showing the exact elapsed timestamps in the terminal.

---

## 1. Create Workspace & Install System Prerequisites

```bash
mkdir -p ~/openant-lab/{src,lab/app_vuln,lab/app_fixed,testdata,out}
cd ~/openant-lab

sudo apt-get update
sudo apt-get install -y python3-venv python3-pip
```

Copy `lab/` (`pins.env`, `requirements.txt`, `openant_config.json`, `ollama_proxy.py`, `app_vuln/app.py`, `app_fixed/app.py`, `run_demo.sh`) and `testdata/` (`devices.json`, `sample_queries.json`) into `~/openant-lab/`.

---

## 2. Clone OpenAnt (Pinned Commit) & Install `openant-core`

Do **not** run `pip install openant` from PyPI (that is an unrelated ANT+ fitness library). Install directly from the cloned repository:

```bash
git clone https://github.com/knostic/OpenAnt.git ~/openant-lab/src/OpenAnt
git -C ~/openant-lab/src/OpenAnt checkout 22c2003a1cc181a4a564ce55aba575f1a77afb85

python3 -m venv ~/openant-lab/venv
source ~/openant-lab/venv/bin/activate
pip install --upgrade pip
pip install ~/openant-lab/src/OpenAnt/libs/openant-core
pip install -r ~/openant-lab/lab/requirements.txt

openant --help | head -n 20
pip show openant Flask Werkzeug
```

---

## 3. Configure Local Ollama (`qwen3:8b`) & Start the Thinking-Off Proxy

Verify Ollama is running locally with `qwen3:8b`, install OpenAnt's v2 config, and launch the local `127.0.0.1:11435` proxy (which injects `"reasoning_effort": "none"` on `/v1/chat/completions` and logs every call to `out/model_timings.jsonl`):

```bash
ollama list

mkdir -p ~/.config/openant
cp ~/openant-lab/lab/openant_config.json ~/.config/openant/config.json
cat ~/.config/openant/config.json

OUT_DIR=~/openant-lab/out python ~/openant-lab/lab/ollama_proxy.py > ~/openant-lab/out/ollama_proxy.log 2>&1 &
PROXY_PID=$!

curl -s http://127.0.0.1:11435/health; echo
curl -s http://127.0.0.1:11435/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model":"qwen3:8b","max_tokens":4,"messages":[{"role":"user","content":"ok"}]}' | head -c 200; echo
```

---

## 4. Verify the Vulnerable Demo App Live (`127.0.0.1:5050` Only)

```bash
NETOPS_DB_PATH=~/openant-lab/out/netops_vuln.db \
DEVICES_JSON=~/openant-lab/testdata/devices.json \
PORT=5050 python ~/openant-lab/lab/app_vuln/app.py > ~/openant-lab/out/flask_vuln.log 2>&1 &
APP_PID=$!
sleep 2

# Benign device lookup (returns 1 row)
curl -s -G http://127.0.0.1:5050/api/device --data-urlencode "name=core-rtr-01.lab.test"; echo

# SQLi boolean test (returns all 6 devices)
curl -s -G http://127.0.0.1:5050/api/device --data-urlencode "name=core-rtr-01.lab.test' OR '1'='1"; echo

# Command injection marker test (output includes lab-marker-ok)
curl -s -G http://127.0.0.1:5050/api/ping --data-urlencode "host=127.0.0.1; echo lab-marker-ok"; echo

# Safe control route (rejects SQLi payload with HTTP 400)
curl -s -i -G http://127.0.0.1:5050/api/status --data-urlencode "name=edge-fw-01.lab.test' OR '1'='1"; echo

kill "$APP_PID"
```

---

## 5. Run OpenAnt Two-Stage Scan on `app_vuln`

Exit code `0` = clean, `1` = vulnerabilities found (expected), `2` = error.

```bash
openant scan ~/openant-lab/lab/app_vuln \
  -l python --verify --llm-config local --workers 1 \
  -o ~/openant-lab/out/scan_vuln
echo "exit_code=$?"
```

Inspect Stage 1 vs Stage 2 results and the generated summary report:

```bash
cat ~/openant-lab/out/scan_vuln/report/SUMMARY_REPORT.md
ls -la ~/openant-lab/out/scan_vuln/report/disclosures/
```

---

## 6. Verify the Remediated App Live (`127.0.0.1:5050` Only) & Re-Scan

```bash
NETOPS_DB_PATH=~/openant-lab/out/netops_fixed.db \
DEVICES_JSON=~/openant-lab/testdata/devices.json \
PORT=5050 python ~/openant-lab/lab/app_fixed/app.py > ~/openant-lab/out/flask_fixed.log 2>&1 &
APP_PID=$!
sleep 2

# Same SQLi and CMDi payloads are now rejected with HTTP 400
curl -s -i -G http://127.0.0.1:5050/api/device --data-urlencode "name=core-rtr-01.lab.test' OR '1'='1"; echo
curl -s -i -G http://127.0.0.1:5050/api/ping --data-urlencode "host=127.0.0.1; echo lab-marker-ok"; echo

# Benign requests still succeed (HTTP 200)
curl -s -G http://127.0.0.1:5050/api/device --data-urlencode "name=core-rtr-01.lab.test"; echo
curl -s -G http://127.0.0.1:5050/api/ping --data-urlencode "host=127.0.0.1"; echo

kill "$APP_PID"

openant scan ~/openant-lab/lab/app_fixed \
  -l python --verify --llm-config local --workers 1 \
  -o ~/openant-lab/out/scan_fixed
echo "exit_code=$?"
```

---

## 7. Inspect Model Timings & Clean Up

```bash
wc -l ~/openant-lab/out/model_timings.jsonl
tail -n 5 ~/openant-lab/out/model_timings.jsonl
kill "$PROXY_PID"
```

---

## One-Command Automated Run (Off-Camera / Verification)

```bash
LAB_DIR=~/openant-lab bash ~/openant-lab/lab/run_demo.sh
```
