# Why Can't Branch2 Reach the DC? An LLM Troubleshoots Over Netmiko MCP (Read-Only Lab)

Video: https://youtu.be/NtfTEyinYUU

A self-contained, loopback-only (`127.0.0.1`) troubleshooting lab for **Kirk Byers' Netmiko MCP Server (`v0.3.0`)** connected to three isolated simulated Cisco IOS SSH routers (`dc-core-01`, `branch1-rtr`, `branch2-rtr`) and a local Ollama LLM (`qwen3:8b`). All addressing uses synthetic RFC 5737 ranges (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`).

## Upstream Repository

- **Upstream URL:** https://github.com/ktbyers/netmiko_mcp
- **Commit SHA copied:** `c046ff5a0b23ccff4029f569044a05934c341615` (v0.3.0)
- **Local copy:** `upstream/netmiko_mcp/` (0.81 MB; `.git` removed; no files skipped)

## What This Lab Demonstrates

- **7 Read-Only MCP Tools over Stateless Streamable HTTP (MCP 2.x `2026-07-28`):** `ping`, `list_groups`, `list_devices` (strips credentials), `send_show_command`, `send_show_command_to_group`, `list_device_outputs`, `read_device_output`.
- **Structured TextFSM JSON Parsing (`ntc-templates`):** Live comparison of raw Cisco IOS CLI vs `use_textfsm=True` JSON on `show ip interface brief`, `show ip ospf neighbor`, and `show logging`.
- **Autonomous Multi-Step Root-Cause Diagnosis:** Local Ollama `qwen3:8b` executes 6 read-only MCP tool calls across `branches`, catches `branch2-rtr` stuck in `EXSTART/DR`, rules out Layer 1/2, parses `%OSPF-4-ERRRCV: DBD MTU mismatch (received 1500, local 1400)` from syslog, and recommends `ip mtu 1500` on `GigabitEthernet0/0`.
- **5-Step Command Validation Pipeline:** Verified live rejection of `configure terminal`, `show running-config` (`show r*`), `show version; reload` (`UNSAFE_CHAR`), `show version | awk ...` (`UNSAFE_CHAR`), `show version | include IOS | count` (`MULTIPLE_PIPES`), and `show processes cpu` (`NO_ALLOW_MATCH`), plus HTTP `401 Unauthorized` without Bearer token.
- **Forensic Auditability:** 87 fail-closed JSON audit records (`evidence/netmiko_mcp_audit.log`) and 14 raw SSH channel read transcripts linked by UUID `correlation_id`.

## Installation (Step by Step)

### Prerequisites
- Python 3.11+ (tested with Python 3.12.10)
- Optional: Local Ollama (`qwen3:8b`) on `127.0.0.1:11434`

### 1. Install `netmiko-mcp` v0.3.0
```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows: .venv\Scripts\activate
pip install -e ./upstream/netmiko_mcp httpx
```

### 2. Review the Three Lab Configuration Files
- `lab/netmiko-mcp.yml`: Streamable HTTP on `127.0.0.1:18082/mcp`, `allow_pipe: true`, fail-closed JSON audit logging, and SSH read transcripts.
- `lab/inventory.yml`: 3 isolated loopback SSH routers (`127.0.0.1:22101-22103`) in groups `branches` and `all`.
- `lab/commands.yml`: Default-deny read-only allowlist with explicit `denied_commands` blocking `configure*`, `reload*`, `show r*`, `clear*`, and `debug*`.

## Running the Scenarios

```bash
export NETMIKO_MCP_HTTP_BEARER_TOKEN="<YOUR_RANDOM_BEARER_TOKEN>"
python lab/run_scenarios.py
```

The harness automatically launches the 3 isolated Cisco IOS SSH simulators on `127.0.0.1:22101-22103`, starts `netmiko-mcp` on `127.0.0.1:18082/mcp`, executes all scenarios and 6 security guardrail tests, writes full evidence to `evidence/02-netmiko-scenarios.json`, and shuts down cleanly.

## Safety Notes

- Start only with read-only `show` commands against isolated lab devices.
- Treat `commands.yml` as one layer of defense — pair with TACACS+ / RADIUS read-only AAA accounts in production.
- Never place `NETMIKO_MCP_HTTP_BEARER_TOKEN` in YAML files; keep it environment-only and terminate TLS at a reverse proxy before exposing HTTP off localhost.
