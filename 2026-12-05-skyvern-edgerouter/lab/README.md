# Skyvern browser-agent demo — EdgeRouter change ticket (lab)

An LLM browser agent (Skyvern, gpt-4.1) is handed a plain-English network change ticket and drives
a mock router web console to completion, recovering from a real form validation error, then we
verify the router's backend state independently.

- Tool: Skyvern — https://github.com/Skyvern-AI/skyvern (open-source browser agent, Playwright Chromium)
- Target: a SYNTHETIC mock "EdgeRouter ER-LAB" admin console served on 127.0.0.1 only
  (doc IPs only: 192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24; fake lab credentials)
- Ticket: add firewall rule (accept tcp/443 from 198.51.100.0/24 -> DMZ web host), disable eth3, save & apply, confirm

## Files
- `lab_server.py`     — the mock router console (stdlib http.server, light theme). Persists state to state.json.
- `seed_state.json`   — initial device state (copied to state.json on server start)
- `state.json`        — FINAL backend state after the agent run (independently verified)
- `agent/run_skyvern.py` — the agent runner (Skyvern.local embedded, in-memory SQLite, gpt-4.1)
- `agent_run_excerpt.log` — trimmed real agent step log
- `INSTALL.md`        — exact install commands + versions used

## How it ran (all real captured output)
The agent logged in, opened the firewall page, and filled the add-rule form. Its first submit was
rejected (Source CIDR, then an unknown destination alias, then the port). It read each error, corrected
the destination to the real alias `dmz-web-01`, fixed the port, and resubmitted successfully. It then
disabled eth3 (-> admin-down), clicked Save & Apply, and confirmed on the status page. Independent check
of state.json: applied=true, rule present, eth3 disabled.

## No Docker / no Postgres
Skyvern runs embedded via `Skyvern.local(use_in_memory_db=True)` with a local Playwright Chromium.
See INSTALL.md for versions (skyvern 1.0.58, playwright 1.61.0 / Chromium build 1228, python 3.12.16).

## Guardrail
Only ever operate systems you own or are authorized to change. This lab is entirely synthetic and loopback-only.
