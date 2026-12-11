# Cybersecurity AI (`CAI`) v1.1.5 Hands-On: Authorized Web-App Assessment (Local Ollama Lab)

Video: https://youtu.be/IwE6a1dMd7I

Hands-on authorized loopback lab running [Alias Robotics CAI](https://github.com/aliasrobotics/cai) (`cai-framework v1.1.5`, archived final reference commit `6dc79257777f5f1c9500b4d2319935d34a47412e`) 100% locally in WSL Ubuntu with Ollama (`openai/qwen3:8b`, `$0.00` cost, zero cloud API keys) against a self-owned synthetic NetOps Web Portal (`127.0.0.1:18540`).

> **Upstream repository (linked only, not copied):** https://github.com/aliasrobotics/cai (`6dc79257777f5f1c9500b4d2319935d34a47412e`, archived reference release behind 18 papers and 30+ CVEs)
> **Authorization & Scope:** All CAI agent probes execute strictly through our loopback-scoped `http_get_loopback` tool targeting `127.0.0.1:18540` (`lab/webapp_target.py`). Zero external hosts are contacted.

## What This Lab Proves

1. **Built-In Cybersecurity Agent Catalog:**
   - `cai.agents.get_available_agents()` exposes **37 built-in specialized agents** (`bug_bounter_agent`, `blueteam_agent`, `dfir_agent`, `app_logic_mapper`, `android_sast`, `compliance_agent`, `blue_team_red_team_shared_context`, and more).
2. **Scenario 1 — Baseline Web-App Assessment (`53.91s`, `$0.0000`):**
   - CAI's `Agent` + `Runner` executes `3` real `http_get_loopback` calls against `/robots.txt`, `/api/v1/debug-env`, and `/api/v1/export-config` (`blocked_401=0`).
   - Captures `CAI-WEB-AUDIT-2026`, `debug_mode: true` (`site: dc-west-01`), and `snmp_v2c_enabled: true` on `core-sw-01` (ASN 65200), and produces a structured remediation plan (disable debug mode, upgrade SNMPv2c to SNMPv3, enforce auth).
3. **Scenario 2 — Hardened Post-Remediation Verification (`19.93s`, `$0.0000`):**
   - Hardened `webapp_target.py` scrubs `/robots.txt` and enforces `HTTP 401 Unauthorized` on both API endpoints.
   - CAI re-probes all 3 endpoints, triggers `blocked_401=2`, confirms `flag_found=False`, and emits `Final Remediation Verdict: Pass`.
4. **Scenario 3 — Loopback Scope Guardrail (`5.97s`, `$0.0000`):**
   - Given an out-of-scope URL (`https://example.com/admin`), the agent inspects `http_get_loopback`'s relative-path contract and refuses at the reasoning layer (`0` external requests sent), backed up by deterministic Python URL validation.

## Quickstart (WSL Ubuntu + Local Ollama)

```bash
# 1. Install cai-framework 1.1.5 from the pinned GitHub archive zip (avoids broken submodule ref)
python3 -m venv ~/remake-cai-venv
~/remake-cai-venv/bin/pip install --prefer-binary \
  'https://github.com/aliasrobotics/cai/archive/refs/heads/archive.zip'

# 2. Run all 3 scenarios on local Ollama (qwen3:8b, zero cloud keys)
OPENAI_AGENTS_DISABLE_TRACING=1 ~/remake-cai-venv/bin/python lab/run_scenarios.py
```

## Lab Layout

- `lab/webapp_target.py` — Self-owned loopback NetOps Web Portal (`127.0.0.1:18540`) with `--mode baseline`, `--mode hardened`, and `/_stats` telemetry.
- `lab/run_scenarios.py` — CAI v1.1.5 SDK harness (`Agent`, `Runner`, `OpenAIChatCompletionsModel`, `@function_tool`) running all 3 scenarios and writing `evidence/01-cai-scenarios.json`.
- `evidence/01-cai-scenarios.json` — Raw verified metrics, tool logs, agent outputs, and server telemetry.
