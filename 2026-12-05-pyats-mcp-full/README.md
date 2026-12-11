# Did My Change Break BGP? pyATS + Genie MCP Pre/Post Snapshot Diff (Read-Only Lab)

Video: https://youtu.be/PAXO0wQgLGs

A self-contained, loopback-only (`127.0.0.1`) BGP change-validation lab for **automateyournetwork/pyATS_MCP** wrapping **Cisco pyATS `25.2.0`**, **Genie**, and **Unicon** (34 MCP tools over Streamable HTTP) connected to two isolated simulated Cisco IOS-XE BGP routers (`edge-bgp-01`, `edge-bgp-02`) and a local Ollama LLM (`qwen3:8b`). All addressing uses synthetic RFC 5737 ranges (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`).

## Upstream Repository

- **Upstream URL:** https://github.com/automateyournetwork/pyATS_MCP
- **Commit SHA copied:** `3750e8c6f72395e3a2fe7db5ad3e85d9bfea829a`
- **Local copy:** `upstream/pyATS_MCP/` (0.37 MB; `.git` removed; no files skipped)

## What This Lab Demonstrates

- **34 Guarded MCP Tools over Streamable HTTP (MCP 2.x):** Discovery, Genie-parsed show commands, multi-device fan-out (`pyats_run_show_command_multi`), Genie Learn & Diff, dynamic in-memory testbeds, and an in-memory operation audit log.
- **Genie Pre/Post Snapshot Diff:** Captures a `routing` snapshot before (`pre_bgp_change`) and after (`post_bgp_change`) a simulated maintenance change that shuts down peer `203.0.113.2` (AS 65003). `pyats_diff_learned_snapshots` isolates the exact 3 missing BGP prefixes (`203.0.113.64/26`, `203.0.113.128/26`, `203.0.113.192/26`) with zero uptime noise.
- **Evidence-Backed LLM Verdict:** Local Ollama `qwen3:8b` correlates the Genie diff, post-change `show ip bgp summary` (`Idle (Admin)`), and `pyats_show_logging` (`%BGP-5-ADJCHANGE: neighbor 203.0.113.2 Down Admin. shutdown`).
- **Dynamic In-Memory Testbeds:** Builds and validates a 2-device `iosxe` testbed from inline CSV via `pyats_testbed_build` and `pyats_testbed_validate` with `%ENV{}` credential enforcement.
- **Security Guardrails:** Verified live HTTP `401 Unauthorized` without Bearer token, blocked pipe/redirect (`show version | redirect flash:out.txt`), blocked `reload` config command, and `pyats_clean_device` defaulting to `dry_run=True`.

## Installation (Step by Step)

### Prerequisites
- Linux or macOS (on Windows, use WSL2 Ubuntu — Cisco pyATS is Linux/macOS only)
- Python 3.10–3.12 (tested on WSL Ubuntu Python 3.12.3)
- Optional: Local Ollama (`qwen3:8b`) on `127.0.0.1:11434`

### 1. Create Linux Virtual Environment & Install pyATS 25.2.0
```bash
bash lab/setup_wsl_venv.sh
```
> **Important:** `setup_wsl_venv.sh` force-pins `setuptools<81` last because `setuptools>=81` removed `pkg_resources`, which Genie and Unicon still import at runtime.

### 2. Review `lab/testbed.yaml`
Credentials are referenced via `%ENV{LAB_USER}` and `%ENV{LAB_PASS}` — never hardcoded in YAML.

## Running the Scenarios

```bash
export PYATS_MCP_HTTP_TOKEN="<YOUR_RANDOM_BEARER_TOKEN>"
~/remake-pyats-venv/bin/python lab/run_scenarios.py
```

The script launches the two isolated Cisco IOS-XE BGP simulators on `127.0.0.1:22111-22112`, starts `pyats_mcp_server.py` on `127.0.0.1:18083/mcp`, runs all 3 scenarios and guardrail tests, writes full evidence to `evidence/02-pyats-scenarios.json`, and shuts down cleanly.

## Safety Notes

- All services bind strictly to `127.0.0.1` in this lab.
- Because `pyATS_MCP` exposes configuration tools alongside read-only tools, always set a strong `PYATS_MCP_HTTP_TOKEN`, front HTTP with TLS outside localhost, and use a read-only TACACS+/AAA account for validation-only agents.
