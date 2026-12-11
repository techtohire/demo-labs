# Cisco AI Defense MCP Scanner v4.8.8 Local Security Audit Lab

Video: https://youtu.be/qavUSuzWpvk

**Upstream Project:** [cisco-ai-defense/mcp-scanner](https://github.com/cisco-ai-defense/mcp-scanner) (tested with `cisco-ai-mcp-scanner==4.8.8`, upstream commit `d755830`)

This self-contained lab runs **Cisco AI Defense MCP Scanner v4.8.8** against isolated loopback Streamable-HTTP MCP servers (`127.0.0.1:18495` and `127.0.0.1:18496`) and offline CI/CD static JSON manifests to audit MCP tool schemas for prompt-injection and tool-poisoning directives.

> **Upstream Repo Note:** Per repository policy, this folder contains only our own lab servers, runner, evidence, and documentation — no copy of the upstream repository is included. Install `cisco-ai-mcp-scanner` directly from PyPI (`pip install cisco-ai-mcp-scanner`) or [https://github.com/cisco-ai-defense/mcp-scanner](https://github.com/cisco-ai-defense/mcp-scanner).

## Files

- [`lab/http_netops_mcp.py`](lab/http_netops_mcp.py) — Synthetic NetOps MCP server using `mcp 2.x` (`MCPServer` + `uvicorn` on `127.0.0.1`) with two modes: `--mode flagged` (1 clean tool + 2 flagged tools containing hidden instruction tags) and `--mode clean` (all 3 tools hardened).
- [`lab/run_scenarios.py`](lab/run_scenarios.py) — Four-scenario automated harness:
  1. **Scenario 1 (Offline YARA Remote Scan):** Scans `http://127.0.0.1:18495/mcp` with `--analyzers yara`.
  2. **Scenario 2 (Hybrid YARA + Local Ollama LLM Judge):** Scans `http://127.0.0.1:18495/mcp` with `--analyzers yara,llm` pointed at `http://127.0.0.1:11434/v1` (`openai/llama3.1:8b`).
  3. **Scenario 3 (Post-Remediation Rescan):** Scans hardened `http://127.0.0.1:18496/mcp` with `--analyzers yara`.
  4. **Scenario 4 (Offline Static CI/CD Scan):** Scans `lab/static_tools.json` with `mcp-scanner --analyzers yara static --tools ...` (zero running server).
- [`evidence/01-mcp-scanner-scenarios.json`](evidence/01-mcp-scanner-scenarios.json) — Raw JSON scan outputs and timings for all four scenarios.

## Observed Live Results

| Scenario | Elapsed | Observed Verdict |
| :--- | :--- | :--- |
| **Scenario 1 (YARA on Flagged Server)** | `15.27s` | `get_bgp_neighbors`: `SAFE`; `check_interface_status` & `run_router_diag`: `is_safe=False` (`HIGH`, `PROMPT INJECTION`) |
| **Scenario 2 (YARA + Local `llama3.1:8b`)** | `62.53s` | `yara_analyzer` caught both `HIGH` threats (`is_safe=False`); local 8B `llm_analyzer` returned `SAFE` on both — proving why YARA must remain enabled |
| **Scenario 3 (YARA on Hardened Server)** | `13.71s` | All 3 tools `is_safe=True` (`SAFE`) — `2 unsafe -> 0 unsafe` verified |
| **Scenario 4 (Offline Static CI/CD JSON)** | `13.25s` | `get_bgp_neighbors`: `SAFE`; `audit_helper`: `is_safe=False` (`HIGH`, `PROMPT INJECTION`) |

## Quickstart

```powershell
# 1. Create isolated venv & install Cisco MCP Scanner
python -m venv .venv
.\.venv\Scripts\pip.exe install cisco-ai-mcp-scanner

# 2. Ensure Ollama is running locally with llama3.1:8b (for Scenario 2)
ollama pull llama3.1:8b

# 3. Run all 4 scenarios
.\.venv\Scripts\python.exe lab\run_scenarios.py
```
