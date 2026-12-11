# An AI Agent Drives Grafana's Official MCP Server to Dashboard a Congested Uplink

Video: https://youtu.be/6-OK1WTRJH0

A self-contained, loopback-only (`127.0.0.1`) observability lab for **Grafana's official MCP server (`grafana/mcp-grafana`)** driving an isolated **Grafana OSS `13.0.2`** and **Prometheus `3.16.0`** stack with a synthetic congested WAN uplink metrics exporter and a local Ollama LLM (`qwen3:8b`).

## Upstream Repository

- **Upstream URL:** https://github.com/grafana/mcp-grafana
- **Commit SHA copied:** `3e2ba2f9f02be38fc22dea5eb478e4723b5b2245`
- **Local copy:** `upstream/mcp-grafana/` (`.git` removed; no files skipped)

## What This Lab Demonstrates

- **Live PromQL Congestion Triage:** Discovers `Prometheus-NetOps` (`uid: prom-netops`), enumerates `netops_uplink.*` metrics, and proves `WAN-PRIMARY` (`et-0/0/0`) is congested at **96.44% utilization**, **90.66 ms latency**, and **14.5 egress tail drops/sec** vs `WAN-BACKUP` (`et-0/0/1`) at **19.62%**, **11.96 ms**, and **0 drops/sec**.
- **Programmatic Dashboard Creation:** Calls `update_dashboard` to build a live 3-panel Grafana dashboard (`uid: wan-uplink-triage`) with timeseries graphs for utilization, latency, and egress drop rate.
- **Context-Window-Friendly Verification:** Verifies the dashboard via `get_dashboard_summary` and `get_dashboard_property` (`$.panels[*].title`) instead of fetching full dashboard JSON.
- **Incident Annotations & Search:** Calls `create_annotation` to mark the congestion event on the live dashboard timeline and verifies discoverability via `search_dashboards`.
- **Read-Only Governance (`--disable-write`):** Proves live that `--disable-write` removes all 13 mutating tools (**65 tools -> 52 read-only tools**, `update_dashboard` absent), plus clean Prometheus error handling on invalid PromQL.

## Installation (Step by Step)

### Prerequisites
- Docker & Docker Compose
- Python 3.11+ with `mcp` and `httpx` (and optional `playwright` for UI screenshots)
- Optional: Local Ollama (`qwen3:8b`) on `127.0.0.1:11434`

### 1. Start the Isolated Grafana + Prometheus + Exporter Stack
```bash
cd lab
docker compose up -d
```
Grafana 13.0.2 is served in light theme at `http://127.0.0.1:13000`, Prometheus 3.16.0 at `http://127.0.0.1:19090`, and the synthetic WAN exporter at `http://127.0.0.1:19105/metrics`.

### 2. Pull the Official `mcp/grafana` Image
```bash
docker pull mcp/grafana:latest
```

### 3. Run the Automated Scenarios
```bash
python lab/run_scenarios.py
python lab/capture_ui.py
```
The harness creates a Grafana Service Account token, launches both full (`127.0.0.1:18085`) and `--disable-write` (`127.0.0.1:18086`) `mcp/grafana` containers, executes all scenarios, captures evidence to `evidence/02-grafana-scenarios.json`, and captures light-theme Grafana screenshots (`evidence/ui-01-dashboard.png`, `evidence/ui-02-datasources.png`).

## Safety Notes

- Pair `--disable-write` with a Grafana `Viewer` Service Account for read-only triage agents.
- Scope `Editor` Service Accounts to a dedicated Grafana folder so AI agents cannot overwrite production executive dashboards.
- Stop the stack cleanly without deleting volumes: `docker compose stop`.
