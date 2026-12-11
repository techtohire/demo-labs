# An AI Agent Audits Juniper Junos Routers over MCP (Simulated Devices)

Video: https://youtu.be/0jdO4lZ39Ps

A self-contained, loopback-only (`127.0.0.1`) compliance and routing audit lab for **Juniper's official `junos-mcp-server` (`v1.1.0`)** built on **PyEZ (`junos-eznc`)** and pooled NETCONF-over-SSH, connected to two isolated simulated Junos NETCONF routers (`mx-edge-01`, `srx-branch-01`) and a local Ollama LLM (`qwen3:8b`). All addressing uses synthetic RFC 5737 ranges (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`).

## Upstream Repository

- **Upstream URL:** https://github.com/Juniper/junos-mcp-server
- **Commit SHA copied:** `2fb721a3eef98d3ad79b3038319de8e6abb53648` (v1.1.0)
- **Local copy:** `upstream/junos-mcp-server/` (0.51 MB; `.git` removed; no files skipped)

## What This Lab Demonstrates

- **10 Official Junos MCP Tools over Bearer-Authenticated Streamable HTTP:** Including `get_router_list`, `gather_device_facts`, `execute_junos_command`, `execute_junos_command_batch`, `get_junos_config`, `junos_config_diff`, and guarded `load_and_commit_config`.
- **Concurrent Batch BGP Monitoring:** Runs `show bgp summary` across both routers in **0.076s** over pooled NETCONF-over-SSH (`mx-edge-01` Established 4/4/4/0 vs `srx-branch-01` peer `203.0.113.2` AS 65003 stuck `Active`).
- **Set-Format Config Compliance Audit & Rollback 1 Diff:** Side-by-side `get_junos_config(format="set")` plus `junos_config_diff(version=1)` catches `set system services telnet` and `set system services ssh root-login allow` on `srx-branch-01`, alongside the active Minor alarm (`Rescue configuration is not set`).
- **Evidence-Backed Ollama Audit Report:** Local `qwen3:8b` produces a structured compliance report with exact Junos `delete` and `rollback 1` remediation commands.
- **Guardrails & Windows Gotcha:** Verified HTTP `401 Unauthorized` without Bearer token, `block.cmd` blocking `request system reboot`, `block.cfg` blocking `set system root-authentication`, and documented the Windows `os.fchmod` workaround for `jmcp_token_manager.py`.

## Installation (Step by Step)

### Prerequisites
- Python 3.10+ (tested with Python 3.12.10)
- Optional: Local Ollama (`qwen3:8b`) on `127.0.0.1:11434`

### 1. Install `junos-mcp-server` Dependencies
```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows: .venv\Scripts\activate
pip install -r upstream/junos-mcp-server/requirements.txt httpx paramiko
```

### 2. Run the Automated Audit Lab
```bash
python lab/run_scenarios.py
```
The script generates a temporary local Bearer token, starts both isolated NETCONF-over-SSH simulators (`127.0.0.1:22830-22831`), launches `jmcp.py` on `127.0.0.1:18084/mcp`, runs all 3 scenarios and guardrail tests, writes full evidence to `evidence/02-junos-scenarios.json`, and shuts down cleanly.

## Safety Notes

- Never use password authentication in production — configure SSH key authentication (`auth.type = "ssh_key"`) and a read-only Junos login class (`permissions [ view view-configuration ]`).
- Always review LLM-generated configs and use confirmed commits if writes are ever authorized.
