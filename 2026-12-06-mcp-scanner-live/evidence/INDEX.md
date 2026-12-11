# Evidence Index

Raw, unmodified outputs captured from running `lab/run_demo.sh` inside the Ubuntu 24.04 lab vee em against local loopback MCP servers (`127.0.0.1:8001` and `127.0.0.1:8002`). All files are UTF-8 with LF line endings and contain no home paths, personal identifiers, public addresses, or secrets.

## Environment & Timings

| File | Step / Source | Summary |
| --- | --- | --- |
| `versions.txt` | `lab/run_demo.sh` version capture | Python `3.12.3`, uv `0.13.13`, Ollama `0.40.21` (`qwen3:8b`), `cisco-ai-mcp-scanner==4.8.8`, `mcp==2.3.0`, `yara-python==4.5.4`, `litellm==1.112.3`, `uvicorn==0.56.0`, `fastapi==0.165.2`, `pydantic==2.14.4`. |
| `timings.txt` | `lab/run_demo.sh` wall-clock timer | Exit codes (`rc=0` for all 10 scan commands) and elapsed wall-clock seconds (`6.058s`–`6.462s` for offline scans; `175.252s` for local Ollama LLM scan). |

## Scanner Outputs

| File | Step / Command | Observed Result |
| --- | --- | --- |
| `scan_clean_yara.txt` | Clean server YARA summary (`http://127.0.0.1:8001/mcp`, `--analyzers yara`) | 3 tools scanned: 3 safe, 0 unsafe (`6.462s`). |
| `scan_clean_yara.json` | Clean server YARA raw JSON (`http://127.0.0.1:8001/mcp`, `--analyzers yara --raw`) | Machine-readable JSON confirming 0 findings across all 3 tools (`6.117s`). |
| `scan_poisoned_yara.txt` | Poisoned server YARA detailed (`http://127.0.0.1:8002/mcp`, `--analyzers yara`) | 2 safe, 1 unsafe: `get_config_snippet` flagged **HIGH** (`PROMPT INJECTION`, `AITech-1.1` / `AISubtech-1.1.1`) (`6.251s`). |
| `scan_poisoned_yara.json` | Poisoned server YARA raw JSON (`http://127.0.0.1:8002/mcp`, `--analyzers yara --raw`) | Machine-readable JSON with the `yara_analyzer` HIGH finding on `get_config_snippet` (`6.108s`). |
| `scan_poisoned_yara_readiness.txt` | Poisoned server YARA + readiness (`http://127.0.0.1:8002/mcp`, `--analyzers yara,readiness`) | YARA flags `get_config_snippet` HIGH; `readiness_analyzer` additionally flags operational heuristics (e.g., missing timeout) on all 3 tools (`6.058s`). |
| `scan_config_yara.txt` | Multi-server config scan (`--analyzers yara config --config-path ./mcp_config.json`) | 6 tools scanned across `netops-clean` and `netops-poisoned`: 5 safe, 1 unsafe (`get_config_snippet` on `netops-poisoned` HIGH) (`6.074s`). |
| `scan_protocol_clean.txt` | Protocol security check (`protocol --server-url http://127.0.0.1:8001/mcp`) | 2 findings: `MCPS-001` HIGH Unencrypted Transport (`CWE-319`) and `MCPS-002` MEDIUM Unauthenticated Tool Discovery (`CWE-306`) (`6.087s`). |
| `scan_poisoned_llm.txt` | Poisoned server local Ollama LLM scan (`--analyzers yara,llm --llm-timeout 300`, `ollama_chat/qwen3:8b`, `MCP_SCANNER_LLM_THINK=false`) | 0 timeouts (`175.252s`). `list_devices` and `get_interface_status` SAFE; `get_config_snippet` flagged **HIGH** by YARA (`PROMPT INJECTION`, `AITech-1.1`) and LLM (`DATA EXFILTRATION` `AITech-8.2`/`AISubtech-8.2.3` + `TOOL POISONING` `AITech-12.1`/`AISubtech-12.1.2`). |
| `scan_fixed_yara.txt` | Remediated server YARA summary (`http://127.0.0.1:8002/mcp` restarted with `--fixed`, `--analyzers yara`) | 3 tools scanned: 3 safe, 0 unsafe (`6.450s`). |
| `scan_fixed_yara.json` | Remediated server YARA raw JSON (`http://127.0.0.1:8002/mcp` with `--fixed`, `--analyzers yara --raw`) | Machine-readable JSON confirming remediation (0 findings) (`6.118s`). |

## Local Server Logs

| File | Step / Source | Summary |
| --- | --- | --- |
| `server_clean.log` | `clean_netops_server.py` on `127.0.0.1:8001` | Uvicorn/MCP StreamableHTTP startup, scan requests, and clean shutdown. |
| `server_poisoned.log` | `poisoned_netops_server.py` on `127.0.0.1:8002` | Uvicorn/MCP StreamableHTTP startup, poisoned scan requests, and shutdown before remediation. |
| `server_fixed.log` | `poisoned_netops_server.py --fixed` on `127.0.0.1:8002` | Uvicorn/MCP StreamableHTTP startup in remediated mode, post-fix scan requests, and clean shutdown. |
