# Browser Use 1.0.9 Local Firewall GUI Remediation Lab

Video: https://youtu.be/OG_4PheMtGM

**Upstream Project:** [browser-use/browser-use](https://github.com/browser-use/browser-use) (tested with `browser-use==1.0.9`, upstream commit `f109c38`)

This self-contained lab runs **Browser Use 1.0.9** with a 100% local Ollama model (`qwen3:8b` via `ChatOpenAI(base_url='http://127.0.0.1:11434/v1', api_key='ollama')`) and headless Chromium against an isolated synthetic **EdgeGW-200 Firewall Admin GUI** bound strictly to `127.0.0.1:18490`.

> **Upstream Repo Note:** Per repository policy, this folder contains only our own lab code, evidence, and documentation — no copy of the upstream repository is included. Install `browser-use` directly from PyPI (`pip install browser-use`) or [https://github.com/browser-use/browser-use](https://github.com/browser-use/browser-use).

## Files

- [`lab/firewall_gui.py`](lab/firewall_gui.py) — Zero-dependency synthetic EdgeGW-200 Firewall Admin Portal (`127.0.0.1:18490`) with cookie login, 3 RFC 5737 NAT port-forwarding rules (`PF-101`, `PF-102`, `PF-103`), two-step Stage -> Save & Apply workflow, and `/api/state` JSON + immutable `audit_log`.
- [`lab/run_scenarios.py`](lab/run_scenarios.py) — Three-scenario live Browser Use 1.0.9 harness:
  1. **Scenario 1 (Secret-Masked Login & Read-Only Audit):** Uses `sensitive_data` + `type_secret()` to log into `/login`, reads `/port-forward`, flags `PF-102` (`WAN TCP 22 -> 192.0.2.50:22`, source `0.0.0.0/0`), and verifies `password_leaked_in_output == False`.
  2. **Scenario 2 (Surgical Disable + Save & Apply):** Clicks `#disable-PF-102` (`POST /rule/PF-102/disable`) and `#save-apply-btn` (`POST /apply`), verified via `/api/state` (`revision == 2`, `PF-102` disabled, `PF-101` & `PF-103` still enabled).
  3. **Scenario 3 (Domain Allowlist Guardrail):** Launches `Browser(kind='chromium', allowed_domains=['127.0.0.1'])` and attempts `new_tab('https://example.com')`, triggering `PermissionError: blocked: example.com is not in allowed_domains (127.0.0.1)`.
- [`evidence/01-browser-use-scenarios.json`](evidence/01-browser-use-scenarios.json) — Raw captured HTTP logs, agent outputs, before/after firewall state, and audit log from the live run.

## Observed Live Results

| Scenario | Observed Result |
| :--- | :--- |
| **Scenario 1 (Audit)** | Logged in via `type_secret()` (`POST /login -> 302 -> GET /port-forward 200`), flagged `PF-102` exposing SSH port 22 to `0.0.0.0/0` (`41.68s`, `password_leaked_in_output: false`) |
| **Scenario 2 (Remediation)** | `POST /rule/PF-102/disable -> 302`, `POST /apply -> 302`; backend `/api/state` confirmed `revision: 2`, `PF-102 enabled: false`, `PF-101 enabled: true`, `PF-103 enabled: true` (`37.36s`) |
| **Scenario 3 (Guardrail)** | `new_tab('https://example.com')` raised `PermissionError: blocked: example.com is not in allowed_domains (127.0.0.1)` (`external_blocked: true`) |

## Quickstart

```powershell
# 1. Create isolated venv and install browser-use 1.0.9
python -m venv .venv
.\.venv\Scripts\pip.exe install browser-use

# 2. Ensure Ollama is running locally with qwen3:8b
ollama pull qwen3:8b

# 3. Run all 3 scenarios against the loopback EdgeGW-200 GUI
.\.venv\Scripts\python.exe lab\run_scenarios.py
```
