# On-Camera Runbook — ByteDance DeerFlow v2.2.0 Live Lab (`~/deerflow-lab`)

All commands below run **inside the Ubuntu 24.04 lab vee em** in a fresh `~/deerflow-lab` directory. Nothing binds outside `127.0.0.1`, no cloud API keys are used, and web search is disabled so DeerFlow reads only our local AS 65100 reference notes.

> **CPU-only `qwen3:8b` timing heads-up:** DeerFlow's harness system prompt plus built-in tool schemas is ~6,050 tokens even with skills disabled. Set `num_ctx: 12288` (Ollama's default 4096 truncates the harness prompt) and `reasoning: false` (disables Qwen3 thinking). Expect ~5–10 minutes for the first multi-tool research turn on CPU, and ~3–5 minutes per subsequent turn.

---

## 1. Verify Local Prerequisites (~5s)

```bash
python3 --version
ollama -v
ollama list
```

Confirm `qwen3:8b` is listed locally and Ollama is listening on `127.0.0.1:11434`.

---

## 2. Install `uv` and Clone DeerFlow `v2.2.0` (~20s)

```bash
mkdir -p ~/deerflow-lab/fixtures ~/deerflow-lab/data ~/deerflow-lab/outputs
cd ~/deerflow-lab

if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
fi
export PATH="$HOME/.local/bin:$PATH"
uv --version

git clone --depth 1 --branch v2.2.0 https://github.com/bytedance/deer-flow.git ~/deerflow-lab/deer-flow
git -C ~/deerflow-lab/deer-flow rev-parse HEAD
```

Expected pinned commit: `58fc5bd5b8e6ea46538e9481ba06ca2a46e14e2a`.

---

## 3. Install Backend Dependencies with Native Ollama Extra (~15s)

```bash
cd ~/deerflow-lab/deer-flow/backend
uv sync --locked --extra ollama
```

This installs `deerflow-harness==2.2.0`, `deerflow-extension-api==0.2.9`, `langchain-ollama==1.1.0`, `langgraph==1.2.9`, `fastapi==0.136.1`, and `textual==8.2.7` from upstream's `uv.lock`.

---

## 4. Stage Local AS 65100 Fixtures and Configure `config.yaml` (~15s)

Copy our local fixtures (`INDEX.md`, `as65100-profile.md`, `rpki-rov.md`, `bgpsec.md`, `rfc9234-otc.md`), `versions.env`, and `run_demo_client.py` into `~/deerflow-lab/`, then render `config.yaml`:

```bash
# Assuming lab/ from this repo is available at ~/lab-src (or run lab/run_deerflow_demo.sh ~/deerflow-lab)
cp ~/lab-src/fixtures/*.md ~/deerflow-lab/fixtures/
cp ~/lab-src/versions.env ~/deerflow-lab/versions.env
cp ~/lab-src/run_demo_client.py ~/deerflow-lab/run_demo_client.py
sed "s|__BASE_DIR__|$HOME/deerflow-lab|g" ~/lab-src/config.yaml.tmpl > ~/deerflow-lab/config.yaml
```

Key settings to point out on camera in `~/deerflow-lab/config.yaml`:
- `use: langchain_ollama:ChatOllama`, `model: qwen3:8b`, `base_url: http://127.0.0.1:11434` (native `/api/chat`, no `/v1`)
- `reasoning: false`, `supports_thinking: false`, `num_ctx: 12288`, `keep_alive: "30m"`
- `tools:` contains **only** local sandbox file tools (`ls`, `read_file`, `glob`, `grep`, `write_file`) — `web_search`, `web_fetch`, and `bash` are removed (`allow_host_bash: false`)
- `sandbox.mounts:` mounts `~/deerflow-lab/fixtures` read-only at `/mnt/netops-notes`
- `memory:` enables `deermem` with `guaranteed_categories: [correction]`

Verify the configured model and CLI entry point:

```bash
cd ~/deerflow-lab/deer-flow/backend
DEER_FLOW_HOME="$HOME/deerflow-lab/data" \
DEER_FLOW_CONFIG_PATH="$HOME/deerflow-lab/config.yaml" \
uv run deerflow --help
```

---

## 5. Run the End-to-End NetOps Research + Memory Demo (~18–22 min on CPU)

```bash
cd ~/deerflow-lab/deer-flow/backend
DEER_FLOW_HOME="$HOME/deerflow-lab/data" \
DEER_FLOW_CONFIG_PATH="$HOME/deerflow-lab/config.yaml" \
uv run python -u ~/deerflow-lab/run_demo_client.py ~/deerflow-lab
```

What happens step by step:
1. **BGP Security Brief (`step1_bgp_brief`, ~10 min):** DeerFlow calls `read_file` in parallel on all four local reference notes under `/mnt/netops-notes/` and synthesizes a concise BGP security brief for fictional AS 65100 (`01_bgp_security_brief.md`) citing monitor-only RPKI ROV, RTR TCP port 3323, customer AS 65200's missing ROA, BGPsec limits, and RFC 9234 OTC.
2. **Operational Correction (`step2_correction`, ~4.5 min):** Operator reports that AS 65100 cut over to strict drop-Invalid RPKI ROV and moved RTR validators to TCP port 8282 (`02_correction_reply.txt`).
3. **Memory Persistence (`step3_memory_persist`, ~3.5 min passive + <1s explicit):** DeerMem passive extraction runs on `qwen3:8b`, extracts 2 facts, and hits DeerFlow v2.2.0's strict `scope == "user"` gate (an honest 8B limitation); the runner then persists the correction explicitly via `MemoryManager.create_fact(..., category="correction", user_id="default")` and saves `03_memory_snapshot.json`.
4. **Fresh-Session Recall (`step4_memory_recall`, ~49s with warm KV cache):** A brand-new `DeerFlowClient` and brand-new thread (`as65100-recall-fresh`, zero conversation history, no file reads) recalls strict drop-Invalid mode and TCP port 8282 from persisted memory (`04_memory_recall.txt`).

Inspect the saved outputs:

```bash
cat ~/deerflow-lab/outputs/01_bgp_security_brief.md
cat ~/deerflow-lab/outputs/02_correction_reply.txt
cat ~/deerflow-lab/outputs/03_memory_snapshot.json
cat ~/deerflow-lab/outputs/04_memory_recall.txt
cat ~/deerflow-lab/outputs/timings.json
```

---

## 6. Start the FastAPI Gateway on `127.0.0.1:8001` and Inspect UI/API (~15s)

Note: The full Next.js web frontend requires Node.js and `pnpm` (not pre-installed in the base vee em), whereas the DeerFlow FastAPI Gateway and interactive Swagger UI run natively on `127.0.0.1:8001`.

```bash
cd ~/deerflow-lab/deer-flow/backend
DEER_FLOW_HOME="$HOME/deerflow-lab/data" \
DEER_FLOW_CONFIG_PATH="$HOME/deerflow-lab/config.yaml" \
uv run uvicorn app.gateway.app:app --host 127.0.0.1 --port 8001 &
GW_PID=$!
sleep 3

curl -s http://127.0.0.1:8001/health; echo
curl -sI http://127.0.0.1:8001/docs | head -n 5
curl -s -o /dev/null -w "models=%{http_code}\n" http://127.0.0.1:8001/api/models
curl -s -o /dev/null -w "memory=%{http_code}\n" http://127.0.0.1:8001/api/memory
```

Expected output: `/health` returns `200 OK` (`{"status":"healthy","service":"deer-flow-gateway"}`), `/docs` returns `200 OK` (`DeerFlow API Gateway - Swagger UI`), and `/api/models` + `/api/memory` return `401` by default under DeerFlow v2.2.0's fail-closed authentication policy. Optionally open `http://127.0.0.1:8001/docs` in the vee em browser to show the live DeerFlow Gateway Swagger UI, then stop the server:

```bash
kill "$GW_PID"
```

---

## One-Command Repro Alternative

To run all six stages automatically in a fresh directory:

```bash
bash ~/lab-src/run_deerflow_demo.sh ~/deerflow-lab
```
