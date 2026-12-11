# On-Camera Runbook: Browser Use + Local Ollama (`qwen3:8b`) Live Lab

Use a fresh directory `~/browseruse-lab` on the Ubuntu 24.04 desktop vee em (`demo@demo-lab`).
All commands target `127.0.0.1` only (our own synthetic router/firewall admin console); never target third-party or public systems.

---

## 1. Create a fresh lab directory and copy the lab files (~20s)

```bash
mkdir -p ~/browseruse-lab/lab/fixtures
cd ~/browseruse-lab
```

Copy `lab/requirements.txt`, `lab/router_app.py`, `lab/run_agent.py`, `lab/run_demo.sh`, `lab/fixtures/nat_rules.json`, and `lab/fixtures/router_meta.json` into `~/browseruse-lab/lab/`.

---

## 2. Create the Python 3.12 virtual environment and install pinned Browser Use + Chromium (~60-90s)

If `python3.12-venv` is not yet installed:

```bash
sudo apt-get update && sudo apt-get install -y python3.12-venv
```

Create the venv, install pinned `browser-use==1.0.9`, `playwright==1.65.3`, and `httpx==0.29.0`, and download Playwright's Chromium binary (Browser Use 1.0.9 rejects Ubuntu Snap Chromium):

```bash
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r lab/requirements.txt
.venv/bin/playwright install chromium
```

Verify installed versions and local Ollama `qwen3:8b`:

```bash
.venv/bin/pip show browser-use playwright | grep -E '^(Name|Version):'
ollama --version
ollama list | grep qwen3:8b
```

---

## 3. Start the synthetic NetOps router console on `127.0.0.1:8088` (~10s)

Generate a random ephemeral admin password in the shell (never hardcoded, never passed to the LLM) and launch the router console:

```bash
export ROUTER_ADMIN_PASSWORD="$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(18))')"
export ANONYMIZED_TELEMETRY=false
.venv/bin/python lab/router_app.py --port 8088 > router_app.log 2>&1 &
ROUTER_PID=$!
```

Verify health and inspect the BEFORE state of the NAT rules via the JSON API:

```bash
curl -s http://127.0.0.1:8088/api/health
curl -s http://127.0.0.1:8088/api/rules | python3 -m json.tool
```

Confirm `nat-rdp-3389` (`TCP 3389 -> 10.20.30.15:3389`) shows `"enabled": true`.

---

## 4. Open the router console in Firefox (BEFORE state, ~10s)

```bash
firefox http://127.0.0.1:8088/status &
```

Show the light-theme NetOps dashboard in Firefox: 4 of 6 rules enabled, with `nat-rdp-3389` (`Legacy RDP Jump Host`, `TCP 3389`) highlighted as `ENABLED`.

---

## 5. Run Browser Use with local Ollama `qwen3:8b` and local Chromium (~2.3 min on CPU)

Run the agent (no cloud API keys; thinking disabled via `reasoning_effort='none'`; password withheld from the LLM via Browser Use `sensitive_data` + `type_secret('admin_password')`):

```bash
.venv/bin/python lab/run_agent.py \
  --target-url http://127.0.0.1:8088 \
  --max-steps 8 \
  --metrics-out agent_metrics.json
```

Point out in the live output:
- Every `[llm] call #N` line shows `reasoning=False`, `secret_leaked=False`, and per-call latency in seconds.
- Step 1 logs in via `type_secret('admin_password')` and prints the Inbound NAT table.
- Step 2 identifies the RDP 3389 rule (`nat-rdp-3389`), clicks its Disable button, and prints the updated row confirming `DISABLED`.
- Step 3 calls `finish`, and the final summary asserts `password_leaked_to_llm: false`, `rdp_3389_disabled: true`, and `only_rdp_3389_changed: true`.

---

## 6. Verify the AFTER state via API and refresh Firefox (~15s)

```bash
curl -s http://127.0.0.1:8088/api/rules | python3 -m json.tool
curl -s http://127.0.0.1:8088/api/audit | python3 -m json.tool
```

Refresh Firefox (`http://127.0.0.1:8088/status`) to show `nat-rdp-3389` now marked `DISABLED` (3 of 6 rules enabled) and the audit log entry recording `rule_disabled` via `web_ui`.

---

## 7. Clean up (~5s)

```bash
kill "$ROUTER_PID"
```

---

## Shortcut: One-command automated run

To run the entire sequence automatically (install check, BEFORE capture, agent run, AFTER capture, and headless Firefox check):

```bash
chmod +x lab/run_demo.sh
./lab/run_demo.sh
```

Pass `--keep-server` (`./lab/run_demo.sh --keep-server`) to leave `http://127.0.0.1:8088/status` running afterward for live inspection in Firefox.
