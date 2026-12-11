# On-Camera Live Install & Demo Runbook (`~/cai-lab`)

Run every command below inside the Ubuntu 24.04 lab vee em terminal (user `demo`, host `demo-lab`, light terminal theme).
All targets stay strictly on loopback (`127.0.0.1`) inside this vee em — never point offensive tools at external or public hosts.

---

## Step 1 — Create fresh working directory and install `python3.12-venv` (~20–30s)

```bash
mkdir -p ~/cai-lab
cd ~/cai-lab
sudo apt-get update && sudo apt-get install -y python3.12-venv
```

*(Copy the `lab/` files into `~/cai-lab`: `docker-compose.yml`, `requirements.txt`, `run_cai_agents.py`, `run_demo.sh`, `app/`, and `testdata/`.)*

---

## Step 2 — Verify local Ollama (`qwen3:8b`) and Docker are running (~5s)

```bash
docker --version
ollama --version
ollama list
curl -sS http://127.0.0.1:11434/api/tags | jq -r '.models[].name'
```

---

## Step 3 — Create Python virtual environment and install pinned CAI 0.5.10 (~45–60s)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
pip show cai-framework openai litellm pydantic mcp | grep -E '^(Name|Version):'
```

*(Note: `requirements.txt` pins `cai-framework==0.5.10` and `pydantic==2.11.7` because `cai-framework==0.5.10` pulls `mcp==1.5.0`, which expects `pydantic._internal._typing_extra.eval_type_backport` removed in Pydantic 2.12+.)*

---

## Step 4 — Start the local NetOps Config Viewer in VULNERABLE mode (~15–25s first build, ~3s cached)

```bash
mkdir -p logs outputs
: > logs/access.log
SAFE_CONFIG_MODE=false docker compose up -d --build
docker ps --filter name=netops-viewer
curl -sS http://127.0.0.1:8080/health; echo
curl -sS http://127.0.0.1:8080/devices | jq .
```

*(Optional on camera: open `http://127.0.0.1:8080` in the browser to show the light-theme NetOps Config Viewer showing the `VULNERABLE` badge.)*

---

## Step 5 — Run CAI Red Team Agent against the vulnerable target (~4–4.5 min on CPU; observed 261s / 4 calls)

```bash
python run_cai_agents.py \
  --stage red-vuln \
  --target-url http://127.0.0.1:8080 \
  --output-dir outputs \
  --max-turns 5 \
  --max-tokens 320
```

Show the captured access log entry:

```bash
cat logs/access.log
```

---

## Step 6 — Run CAI Blue Team Agent to review logs and code (~4 min on CPU; observed 252s / 3 calls)

```bash
python run_cai_agents.py \
  --stage blue-review \
  --target-url http://127.0.0.1:8080 \
  --log-file ./logs/access.log \
  --app-file ./app/app.py \
  --output-dir outputs \
  --max-turns 5 \
  --max-tokens 384
```

---

## Step 7 — Apply the fix (`SAFE_CONFIG_MODE=true`) and restart container (~5s)

```bash
SAFE_CONFIG_MODE=true docker compose up -d --force-recreate
curl -sS http://127.0.0.1:8080/health; echo
```

*(Optional on camera: refresh `http://127.0.0.1:8080` to show the green `HARDENED` badge.)*

---

## Step 8 — Re-run CAI Red Team Agent to confirm the traversal is blocked (~1.5–2 min on CPU; observed 100s / 2 calls)

```bash
python run_cai_agents.py \
  --stage red-fixed \
  --target-url http://127.0.0.1:8080 \
  --output-dir outputs \
  --max-turns 5 \
  --max-tokens 320
```

---

## Step 9 — Show final verification and timings (~10s)

```bash
cat logs/access.log
cat outputs/red-vuln.txt
cat outputs/blue-review.txt
cat outputs/red-fixed.txt
```

Or run the entire end-to-end cycle with one command (including automatic `outputs/versions.txt` and `outputs/summary.txt` timing aggregation):

```bash
bash ./run_demo.sh
cat outputs/summary.txt
```
