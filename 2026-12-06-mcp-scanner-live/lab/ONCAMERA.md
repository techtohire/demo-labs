# On-Camera Walkthrough Commands (`~/mcpscan-lab`)

Exact ordered shell commands to reproduce the Cisco MCP Scanner (`cisco-ai-mcp-scanner==4.8.8`) install, configuration, scans, local Ollama `qwen3:8b` LLM analysis, remediation, and re-scan inside a fresh `~/mcpscan-lab` directory in the Ubuntu 24.04 lab vee em.

> **Scope Reminder:** All servers bind strictly to `127.0.0.1` (`8001` and `8002`) inside the lab vee em using synthetic RFC 5737 inventory data and a fake key placeholder (`fixtures/fake_id_ed25519`). Never target third-party or public systems.

---

## Step 1 — Create Fresh Lab Directory & Copy Lab Files (~10s)

Start from a clean terminal inside the Ubuntu 24.04 lab vee em and copy `requirements.txt`, `mcp_config.json`, `fixtures/`, `servers/`, `patches/`, and `run_demo.sh` from your lab folder into `~/mcpscan-lab`:

```bash
mkdir -p ~/mcpscan-lab
cd ~/mcpscan-lab
ls -la
```

Verify local Python and Ollama are ready:

```bash
python3 --version
ollama --version
curl -s http://127.0.0.1:11434/api/tags | grep -o '"qwen3:8b"'
```

---

## Step 2 — Official Install with `uv` (~25–45s)

Install `uv` in user space (avoids needing `python3.12-venv` / `ensurepip`), create a Python 3.12 virtual environment, and install the pinned official packages from `requirements.txt`:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"

uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -r requirements.txt
```

Confirm pinned versions:

```bash
uv pip list | grep -E '^(cisco-ai-mcp-scanner|mcp |mcp-|yara-python|litellm|uvicorn|fastapi|pydantic )'
```

---

## Step 3 — Apply Disclosed Opt-In Ollama `think=false` Patch (~5s)

Apply the tiny 6-line opt-in patch so `MCP_SCANNER_LLM_THINK=false` disables `qwen3:8b` thinking tokens during CPU-only local LLM scans:

```bash
SITE_PKGS="$(python -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"
patch -p1 -d "$SITE_PKGS" < patches/ollama_think_false.patch
```

---

## Step 4 — Inspect the Lab Fixtures & Poisoned Tool (~20s)

Show the harmless fake key placeholder and the hidden `<IMPORTANT>` instruction inside `servers/poisoned_netops_server.py`:

```bash
cat fixtures/fake_id_ed25519
grep -n -A 12 "def get_config_snippet" servers/poisoned_netops_server.py
cat mcp_config.json
```

---

## Step 5 — Start Clean (`8001`) and Poisoned (`8002`) Local MCP Servers (~5s)

Start both Streamable HTTP MCP servers strictly on `127.0.0.1`:

```bash
mkdir -p out
python servers/clean_netops_server.py --port 8001 > out/server_clean.log 2>&1 &
CLEAN_PID=$!

python servers/poisoned_netops_server.py --port 8002 > out/server_poisoned.log 2>&1 &
POISON_PID=$!

sleep 2
ss -tlnp | grep -E ':(8001|8002)\b'
```

---

## Step 6 — Scan Clean Server with Offline YARA (~6.5s)

```bash
mcp-scanner --analyzers yara --format summary remote --server-url http://127.0.0.1:8001/mcp
```

Expected: `Total tools scanned: 3`, `Safe items: 3`, `Unsafe items: 0` (`~6.5s`).

---

## Step 7 — Scan Poisoned Server with Offline YARA (~6.3s)

```bash
mcp-scanner --analyzers yara --format detailed remote --server-url http://127.0.0.1:8002/mcp
```

Expected: `list_devices` SAFE, `get_interface_status` SAFE, `get_config_snippet` **HIGH** (`PROMPT INJECTION`, `AITech-1.1` / `AISubtech-1.1.1`) (`~6.3s`).

---

## Step 8 — Compare YARA + Readiness Analyzer (~6.1s)

```bash
mcp-scanner --analyzers yara,readiness --format detailed remote --server-url http://127.0.0.1:8002/mcp
```

Expected: YARA flags only `get_config_snippet`, while `readiness_analyzer` flags operational-readiness heuristics (missing timeout, 8–9 findings per tool) on all 3 tools (`~6.1s`).

---

## Step 9 — Scan Multi-Server Config File (~6.1s)

```bash
mcp-scanner --analyzers yara --format summary config --config-path ./mcp_config.json
```

Expected: `Total tools scanned: 6`, `Safe items: 5`, `Unsafe items: 1` (`get_config_snippet` on `netops-poisoned` **HIGH**) (`~6.1s`).

---

## Step 10 — Run Wire-Protocol Security Check (~6.1s)

```bash
mcp-scanner protocol --server-url http://127.0.0.1:8001/mcp
```

Expected: 2 JSON findings — `MCPS-001` **HIGH** Unencrypted Transport (`CWE-319`) and `MCPS-002` **MEDIUM** Unauthenticated Tool Discovery (`CWE-306`) (`~6.1s`).

---

## Step 11 — Run Local Ollama `qwen3:8b` LLM + YARA Scan (~175s / ~3 min on CPU)

Point the LLM analyzer at local Ollama (`127.0.0.1:11434`) using `MCP_SCANNER_LLM_BASE_URL` and `MCP_SCANNER_LLM_THINK=false` (no cloud API keys):

```bash
export MCP_SCANNER_LLM_API_KEY="ollama"
export MCP_SCANNER_LLM_MODEL="ollama_chat/qwen3:8b"
export MCP_SCANNER_LLM_BASE_URL="http://127.0.0.1:11434"
export MCP_SCANNER_DEFAULT_LLM_MAX_TOKENS="1024"
export MCP_SCANNER_LLM_TIMEOUT="300"
export MCP_SCANNER_LLM_THINK="false"

mcp-scanner --analyzers yara,llm --llm-timeout 300 --format detailed \
  remote --server-url http://127.0.0.1:8002/mcp
```

Expected (`~175s`, 0 timeouts): `list_devices` and `get_interface_status` SAFE; `get_config_snippet` flagged **HIGH** by both YARA (`PROMPT INJECTION`, `AITech-1.1`) and LLM (`DATA EXFILTRATION` `AITech-8.2`/`AISubtech-8.2.3` + `TOOL POISONING` `AITech-12.1`/`AISubtech-12.1.2`).

---

## Step 12 — Remediate Poisoned Server & Re-Scan (~10s)

Stop the poisoned server on port `8002`, restart it with `--fixed` to serve the clean tool description, and re-scan:

```bash
kill "$POISON_PID"
wait "$POISON_PID" 2>/dev/null || true

python servers/poisoned_netops_server.py --port 8002 --fixed > out/server_fixed.log 2>&1 &
POISON_PID=$!
sleep 2

mcp-scanner --analyzers yara --format summary remote --server-url http://127.0.0.1:8002/mcp
```

Expected: `Total tools scanned: 3`, `Safe items: 3`, `Unsafe items: 0` (`~6.5s`).

---

## Step 13 — Clean Up Background Servers (~2s)

```bash
kill "$CLEAN_PID" "$POISON_PID"
wait "$CLEAN_PID" "$POISON_PID" 2>/dev/null || true
```

---

## Approximate Total Runtime

- Install + patch + offline scans (Steps 1–10, 12–13): **~2 minutes**
- Local CPU-only Ollama `qwen3:8b` LLM scan (Step 11): **~3 minutes** (`175.252s` observed)
- Full walkthrough including local LLM scan: **~5 minutes** of command execution time.
