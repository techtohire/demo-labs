# Splunk MCP Server Hands-On Lab (End-to-End SOC Alert Triage & Guardrails)

Video: https://youtu.be/V9JMItE774Y

## Upstream Repository
- **Repo:** https://github.com/splunk/splunk-mcp-server2
- **Pinned Commit:** `fac6cbb37be057a68607642d8d60d9c19ba5a060`
- **Upstream Copy:** Included under `upstream/splunk-mcp-server2/` (without `.git`).

## What This Lab Proves
- Connects to `splunk/splunk-mcp-server2` (Python FastMCP) over `stdio` exposing all **7 tools** (`validate_spl`, `search_oneshot`, `search_export`, `get_indexes`, `get_saved_searches`, `run_saved_search`, `get_config`) against an isolated loopback Splunk 9.4 HTTPS REST simulator (`127.0.0.1:18089`).
- Reconstructs a 3-stage synthetic RFC 5737 kill chain across `web_access` (`198.51.100.77` POST `/api/v1/upload?cmd=id`), `linux_secure` (SSH `svc-deploy` pivot `192.0.2.25` -> `db-prod-01.lab.internal`), and `netsec` (`ET EXFIL` 84MB outbound to `203.0.113.99:8443`).
- Proves automatic PII sanitization on `search_oneshot` (`card=****-****-****-0366` and `ssn=***-**-****`, `pii_raw_card_present: false`).
- Generates a 2,675-character SOC incident brief locally using Ollama `qwen3:8b` with zero cloud egress.
- Proves SPL risk guardrails block `index=netsec | delete` (score `100 > 75`, `search_executed: false`) and `index=* * | transaction host` (score `100 > 75`).
- Documents two real observed upstream caveats: pinning `"mcp[cli]==1.6.0"` + `"pydantic==2.10.6"` for FastMCP compatibility, and `run_saved_search` not applying `sanitize_output` by default.

## Quick Start (Isolated 127.0.0.1 Lab)
```bash
python -m venv .venv
.venv/Scripts/pip install -e ./upstream/splunk-mcp-server2/python
.venv/Scripts/pip install "mcp[cli]==1.6.0" "pydantic==2.10.6" fastapi uvicorn cryptography
.venv/Scripts/python -u lab/run_scenarios.py
```

## Contents
- `upstream/splunk-mcp-server2/` — Pinned upstream source (`fac6cbb`).
- `lab/sim_splunk.py` — Loopback Splunk 9.4 HTTPS management REST simulator (`127.0.0.1:18089`) with synthetic RFC 5737 logs.
- `lab/run_scenarios.py` — End-to-end MCP stdio scenario runner + Ollama SOC triage + guardrail negative tests.
- `evidence/01-splunk-scenarios.json` — Raw captured MCP tool outputs, Ollama brief, and guardrail results.
