# CAMEL-AI Multi-Agent Red-vs-Blue Tabletop Lab

Isolated local tabletop exercise lab built around **CAMEL-AI** (`camel-ai 0.2.90`), running a two-agent `RolePlaying` session (Red Team Exercise Facilitator vs. Blue Team SOC Architect) followed by an independent third `ChatAgent` After-Action Report (AAR) Evaluator — all against a local Ollama `llama3.1:8b` model over `http://127.0.0.1:11434/v1` with zero external cloud calls.

## Upstream Project

- Repository: https://github.com/camel-ai/camel
- Pinned upstream commit tested: `89b2949770be30ab523122555eef1079933d3c48`
- Installed package version: `camel-ai 0.2.90`

> Note: Per lab repository policy, upstream source code is not mirrored in this folder. Install `camel-ai` directly from PyPI or the upstream repository above.

## Lab Architecture

- **Scenario 1 — `RolePlaying` Tabletop (`lab/run_scenarios.py`):**
  - `user_role_name`: `Red Team Exercise Facilitator`
  - `assistant_role_name`: `Blue Team SOC Architect`
  - Prompted with a synthetic RFC 5737 jumpbox compromise targeting an out-of-band management VRF hosting core BGP routers (`AS 65100`).
  - Hard turn cap (`turn_limit = 4`) plus `CAMEL_TASK_DONE` termination check.
- **Scenario 2 — Independent AAR Evaluator (`ChatAgent`):**
  - Separate `ChatAgent` (`Security Exercise Evaluator`) scores the full transcript on a 0–100 scale, extracts MITRE ATT&CK technique IDs, and outputs concrete NetOps/SOC hardening actions.

## Setup & Reproduction

```bash
python3 -m venv ~/remake-camel-venv
~/remake-camel-venv/bin/pip install camel-ai "mcp<2"
~/remake-camel-venv/bin/python lab/run_scenarios.py
```

### Observed Dependency Compatibility Note

`camel-ai 0.2.90` imports `FastMCP` from `mcp.server.fastmcp` inside `camel.toolkits.base`. When `mcp 2.x` is installed, that symbol was renamed to `MCPServer`, causing an `ImportError` on startup. Pinning `mcp<2` resolves the mismatch cleanly without modifying upstream code.

## Verified Evidence Summary

Raw output recorded in [`evidence/01-camel-scenarios.json`](evidence/01-camel-scenarios.json):

| Metric | Observed Value |
| --- | --- |
| Package / Upstream SHA | `camel-ai 0.2.90` / `89b2949` |
| Local LLM | Ollama `llama3.1:8b` (`127.0.0.1:11434/v1`) |
| Scenario 1 Turns Completed | `4 / 4` (`37.31s` total; `16.03s`, `8.45s`, `9.01s`, `2.40s`) |
| Termination Signal | `CAMEL_TASK_DONE` emitted cleanly on Turn 4 |
| Scenario 2 Evaluator Time | `6.86s` (`1,765`-character AAR) |
| Evaluator Blue Team Score | `92 / 100` |
| Hardening Actions Produced | `5` (segmentation, logging, SSHv2/Telnet disable, flow analysis, audits) |

### Local 8B Quality Caveat (Observed)

In Scenario 2, `llama3.1:8b` correctly structured the AAR and produced actionable NetOps controls, but mis-labeled MITRE ATT&CK `T1059` as "Command and Control" (actual name: *Command and Scripting Interpreter*) and mapped SSH/Telnet to `T1204 User Execution`. Always validate ATT&CK IDs programmatically against the official STIX/TAXII catalog before publishing tabletop reports.
