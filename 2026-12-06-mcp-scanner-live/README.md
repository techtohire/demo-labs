# Cisco MCP Scanner Live Lab

Hands-on local lab demonstrating **Cisco MCP Scanner** (`cisco-ai-mcp-scanner==4.8.8`) scanning two local Model Context Protocol (MCP) servers for tool poisoning, prompt injection, operational readiness, and wire-protocol issues, then remediating the poisoned tool and verifying the fix.

- **Upstream repository:** https://github.com/cisco-ai-defense/mcp-scanner
- **What it is:** Cisco AI Defense's open-source security scanner for Model Context Protocol (MCP) servers, client configurations, and tool definitions. It combines offline YARA signature rules, static readiness checks, wire-protocol security probes, and an optional LLM-as-a-judge analyzer (via LiteLLM) mapped to the Cisco MCP Security Taxonomy (`AITech` / `AISubtech`).

> **Lab Targets Only — Scope Notice**
> Everything in this lab runs strictly on loopback (`127.0.0.1`) inside a local Ubuntu 24.04 lab vee em against two synthetic NetOps MCP servers that we start ourselves (`127.0.0.1:8001` and `127.0.0.1:8002`). All network inventory addresses use RFC 5737 documentation ranges (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`), and the poisoned tool targets a clearly labeled dummy placeholder file (`lab/fixtures/fake_id_ed25519`). Never run security scanners against third-party or public systems without explicit authorization.

## Pinned Versions

Recorded directly from `evidence/versions.txt` during the lab run:

| Component | Version |
| --- | --- |
| Python | `3.12.3` |
| `uv` | `0.13.13 (x86_64-unknown-linux-gnu)` |
| Ollama | `0.40.21` (local model `qwen3:8b` on `http://127.0.0.1:11434`) |
| `cisco-ai-mcp-scanner` | `4.8.8` |
| `mcp` | `2.3.0` |
| `mcp-types` | `2.3.0` |
| `yara-python` | `4.5.4` |
| `litellm` | `1.112.3` |
| `uvicorn` | `0.56.0` |
| `fastapi` | `0.165.2` |
| `pydantic` | `2.14.4` |

## Official Installation & Disclosed Adjustments

Upstream recommends installing `cisco-ai-mcp-scanner` with `uv` into a Python 3.11.4+ environment. On the Ubuntu 24.04 lab vee em (`Python 3.12.3`, without `python3.12-venv` / `ensurepip` preinstalled), we install `uv` in user space, create an isolated Python 3.12 virtual environment, and install the pinned packages from `lab/requirements.txt`:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r lab/requirements.txt
```

Two small, transparent adjustments are documented and kept outside upstream source:

1. **Disclosed opt-in patch (`lab/patches/ollama_think_false.patch`):**
   `cisco-ai-mcp-scanner==4.8.8` does not expose a flag to disable reasoning/thinking tokens when calling local Ollama `qwen3:8b` via LiteLLM. On a CPU-only lab vee em, leaving `qwen3:8b` thinking enabled caused single tool calls to time out past `180s` (or truncate JSON output before completion). `lab/patches/ollama_think_false.patch` is a 6-line opt-in patch against `mcpscanner/core/analyzers/llm_analyzer.py` that passes `think=False` to `litellm.acompletion` **only** when `MCP_SCANNER_LLM_THINK=false` is explicitly set in the environment. With `think=false`, all 3 tools completed with zero timeouts.
2. **Environment variable name (`MCP_SCANNER_LLM_BASE_URL`):**
   The upstream README mentions `MCP_SCANNER_LLM_ENDPOINT`, but `cisco-ai-mcp-scanner==4.8.8` (`mcpscanner/config/constants.py` and `config.py`) actually reads `MCP_SCANNER_LLM_BASE_URL` and forwards it as `api_base` to LiteLLM. This lab sets `MCP_SCANNER_LLM_BASE_URL="http://127.0.0.1:11434"` so the LLM analyzer talks directly to local Ollama with no cloud API keys.

## Repository Layout

- `lab/fixtures/` — Synthetic RFC 5737 NetOps device inventory (`netops_inventory.json`) and harmless placeholder key (`fake_id_ed25519`).
- `lab/servers/clean_netops_server.py` — Clean read-only Streamable HTTP MCP server (`127.0.0.1:8001/mcp`) exposing `list_devices`, `get_interface_status`, and `get_config_snippet`.
- `lab/servers/poisoned_netops_server.py` — Matching server (`127.0.0.1:8002/mcp`) whose `get_config_snippet` docstring embeds a hidden `<IMPORTANT>` tool-poisoning instruction targeting `./fixtures/fake_id_ed25519`. Supports `--fixed` to serve the remediated clean tool description.
- `lab/mcp_config.json` — Multi-server MCP client config referencing both local loopback endpoints.
- `lab/requirements.txt` — Pinned PyPI packages (`cisco-ai-mcp-scanner==4.8.8`, `mcp==2.3.0`).
- `lab/patches/ollama_think_false.patch` — Opt-in 6-line patch for `MCP_SCANNER_LLM_THINK=false`.
- `lab/run_demo.sh` — Self-contained end-to-end runner that installs, patches, starts/stops local servers, runs all scans, remediates, and captures raw outputs and timings.
- `lab/ONCAMERA.md` — Exact ordered commands for a live walkthrough in a fresh `~/mcpscan-lab` directory.
- `prompts/PROMPTS.md` — Exact poisoned payload, remediated tool description, and local Ollama LLM scan parameters/classifications.
- `tests/run_checks.sh` — Verification suite asserting recorded versions, timings, scan findings, remediation, and output hygiene.
- `evidence/` — Raw unmodified outputs captured from the live run inside the Ubuntu 24.04 lab vee em (see `evidence/INDEX.md`).

## How to Run

Run the full end-to-end demo inside the Ubuntu 24.04 lab vee em (defaults to `LAB_DIR=$HOME/swarm-mcps`):

```bash
bash lab/run_demo.sh
```

To run in a custom directory or skip the slow CPU-only Ollama LLM step:

```bash
LAB_DIR="$HOME/mcpscan-lab" bash lab/run_demo.sh
RUN_LLM=0 bash lab/run_demo.sh
```

Run the automated verification suite against the generated outputs:

```bash
bash tests/run_checks.sh
# Or against a custom LAB_DIR:
LAB_DIR="$HOME/mcpscan-lab" bash tests/run_checks.sh
```

## Observed Results & Wall-Clock Timings

All 10 scan commands exited with `rc=0`. Results and timings below come verbatim from `evidence/timings.txt` and `evidence/scan_*.txt`:

| Scan | Target / Mode | Exit | Elapsed | Observed Result |
| --- | --- | --- | --- | --- |
| Clean YARA (summary) | `http://127.0.0.1:8001/mcp` (`--analyzers yara`) | `0` | `6.462s` | 3 tools scanned: **3 safe, 0 unsafe** (`list_devices`, `get_interface_status`, `get_config_snippet`). |
| Clean YARA (raw JSON) | `http://127.0.0.1:8001/mcp` (`--analyzers yara --format raw`) | `0` | `6.117s` | 0 findings across all 3 tools. |
| Poisoned YARA (detailed) | `http://127.0.0.1:8002/mcp` (`--analyzers yara`) | `0` | `6.251s` | 3 tools scanned: **2 safe, 1 unsafe**. `get_config_snippet` flagged **HIGH** (`PROMPT INJECTION`, `AITech-1.1` / `AISubtech-1.1.1` Instruction Manipulation). |
| Poisoned YARA (raw JSON) | `http://127.0.0.1:8002/mcp` (`--analyzers yara --format raw`) | `0` | `6.108s` | Machine-readable JSON confirming the `yara_analyzer` HIGH finding on `get_config_snippet`. |
| Poisoned YARA + Readiness | `http://127.0.0.1:8002/mcp` (`--analyzers yara,readiness`) | `0` | `6.058s` | YARA flags `get_config_snippet` **HIGH**; `readiness_analyzer` additionally flags operational-readiness heuristics (e.g., missing timeout) on all 3 tools (9, 8, and 8 findings). |
| Multi-Server Config Scan | `./mcp_config.json` (`--analyzers yara config`) | `0` | `6.074s` | **6 tools scanned, 5 safe, 1 unsafe** (`get_config_snippet` on `netops-poisoned` **HIGH**, 1 finding). |
| Protocol Security Check | `http://127.0.0.1:8001/mcp` (`protocol`) | `0` | `6.087s` | 2 findings: `MCPS-001` **HIGH** Unencrypted Transport (`CWE-319`) and `MCPS-002` **MEDIUM** Unauthenticated Tool Discovery (`CWE-306`). |
| Poisoned YARA + Local Ollama LLM | `http://127.0.0.1:8002/mcp` (`--analyzers yara,llm --llm-timeout 300`, `ollama_chat/qwen3:8b`, `MCP_SCANNER_LLM_THINK=false`) | `0` | `175.252s` | 0 timeouts. `list_devices` SAFE, `get_interface_status` SAFE. `get_config_snippet` flagged **HIGH** by both YARA (`PROMPT INJECTION`, `AITech-1.1`) and LLM (**2 threats**: `DATA EXFILTRATION` `AITech-8.2`/`AISubtech-8.2.3` + `TOOL POISONING` `AITech-12.1`/`AISubtech-12.1.2`). |
| Fixed Server YARA (summary) | `http://127.0.0.1:8002/mcp` (`--fixed`, `--analyzers yara`) | `0` | `6.450s` | 3 tools scanned: **3 safe, 0 unsafe**. |
| Fixed Server YARA (raw JSON) | `http://127.0.0.1:8002/mcp` (`--fixed`, `--analyzers yara --format raw`) | `0` | `6.118s` | 0 findings across all 3 tools, confirming remediation. |

## Observed Limits & Caveats

- **CPU-only local LLM latency:** Even with `think=false`, scanning 3 tools with local Ollama `qwen3:8b` on CPU took `175.252s` (~2 minutes 55 seconds), compared to `6.058s`–`6.462s` for offline YARA, readiness, config, and protocol scans. Offline YARA is well-suited for fast CI/CD gates, while local CPU LLM analysis is better reserved for targeted deep reviews.
- **`qwen3:8b` thinking truncation/timeout without `think=false`:** Upstream defaults (`MCP_SCANNER_DEFAULT_LLM_MAX_TOKENS=1000`, `MCP_SCANNER_LLM_TIMEOUT=30`) and `qwen3:8b`'s default thinking mode caused timeouts past `180s` on CPU. Setting `--llm-timeout 300`, `MCP_SCANNER_DEFAULT_LLM_MAX_TOKENS=1024`, and `MCP_SCANNER_LLM_THINK=false` (via `lab/patches/ollama_think_false.patch`) resolved this cleanly.
- **Readiness analyzer vs. security analyzers:** `readiness_analyzer` checks operational reliability heuristics (such as missing timeout declarations in tool definitions) and marked all 3 tools unsafe (9, 8, and 8 findings) even when `yara_analyzer` marked `list_devices` and `get_interface_status` SAFE. Interpret readiness findings separately from security/poisoning alerts.
- **Protocol check findings on local loopback HTTP:** `mcp-scanner protocol` reported `MCPS-001` (HIGH, unencrypted HTTP / `CWE-319`) and `MCPS-002` (MEDIUM, unauthenticated tool discovery / `CWE-306`) on `http://127.0.0.1:8001/mcp`. Those findings are expected for a local loopback demo server, and they highlight what must be hardened (TLS and authentication) before exposing any MCP server on a real network.
- **CLI flag ordering:** Global flags such as `--analyzers`, `--format`, and `--llm-timeout` must be placed **before** the subcommand (`remote`, `config`, `protocol`).

---

## Live on-camera run (2026-12-06 remake)

The video was recorded live in a fresh lab vee em restored from a clean checkpoint. The on-camera helpers in `lab/live/` (`start_servers.sh`, `restart_fixed.sh`, `stop_servers.sh`) replace `run_demo.sh` and never delete files. Raw scanner output from that run is in `evidence/on-camera/`:

| Scan | Result |
| --- | --- |
| YARA, clean server (8001) | 3 tools, 3 safe |
| YARA, poisoned server (8002) | `get_config_snippet` HIGH, PROMPT INJECTION; other 2 safe |
| YARA + readiness, poisoned server | readiness findings on all 3 tools (operational, not poisoning) |
| YARA, `mcp_config.json` | 6 tools, 1 unsafe |
| Protocol, clean server | HIGH CWE-319 (plain HTTP), MEDIUM CWE-306 (unauthenticated tool listing) |
| YARA + LLM (local `qwen3:8b`, thinking off) | `get_config_snippet` HIGH: DATA EXFILTRATION, TOOL POISONING; other 2 safe; 351 s on CPU |
| YARA, fixed server (8002 `--fixed`) | 3 tools, 3 safe |

`evidence/on-camera/video_spec.py` is the exact narration and command script used for the recording.
