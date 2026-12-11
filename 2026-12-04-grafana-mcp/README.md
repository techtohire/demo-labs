# Grafana MCP — an AI agent drives Grafana's OFFICIAL MCP server to find a congested uplink, correlate discards with utilization, annotate the onset, and build an "Uplink health" dashboard (shown rendered)

Companion lab for the Network Technician video: https://youtu.be/6L-oGo4BRGA

- Upstream project: https://github.com/grafana/mcp-grafana
- Upstream source copy: `upstream/mcp-grafana/` (copied from https://github.com/grafana/mcp-grafana at commit `04b5e302e57a5b3ced66cebabf86b022b9429d71`; tag v1.6.3)
- Pinned ref: `04b5e302e57a5b3ced66cebabf86b022b9429d71`

## What the demo does

What you'll see:
- grafana/mcp-grafana exposing Grafana actions as agent tools (list datasources, query Prometheus, create annotation, update dashboard)
- The agent finding the noisy uplink at ~97% utilization in a single query
- Correlating output discards with utilization over the last hour to confirm congestion and find the onset
- Creating a tagged annotation at the onset
- Building a two-panel "Uplink health" dashboard via a full dashboard JSON model
- The finished dashboard rendered by Grafana's own image renderer

## What is synthetic or shimmed

All targets, data and devices in this lab are synthetic or run only on your own machine (loopback, documentation IP ranges, `.test`/`.example` names). Anything that was patched, shimmed or mocked to make the demo run is described in the Installation and Run sections below and in the video.

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: version not recorded
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Grafana OSS 11.3 + Prometheus 3.1 from TARBALLS. mcp-grafana v1.6.3 via `go install github.com/grafana/mcp-grafana/cmd/mcp-grafana@latest` (GOBIN on /home). Agent venv: `mcp` + `openai`. OPENAI_API_KEY from box.

### Install steps (as used in the demo)

Install the upstream project following its README: https://github.com/grafana/mcp-grafana

### Versions recorded

- Upstream: `04b5e302e57a5b3ced66cebabf86b022b9429d71` (tag v1.6.3)
- Python / Node / tool versions mentioned in the notes: version not recorded
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run (lab + agent)**

1. Synthetic metrics (lab/gen_metrics.py -> OpenMetrics; backfill with `promtool tsdb create-blocks-from openmetrics`):
   interface_utilization_ratio + interface_output_discards_total for two fictional edge routers (RFC5737 doc addressing);
   edge-rtr1 Gi0/1 (uplink) saturates over the last hour (util 0.41->0.97, discards 0->~5.4/s); healthy controls
   (edge-rtr1 Gi0/0 ~0.20, edge-rtr2 Gi0/1 ~0.39); stable bgp_peer_up / bgp_peer_prefixes_received.
2. Start Prometheus (127.0.0.1:9090) and Grafana OSS (127.0.0.1:3000, GF_PATHS_* on /home) from tarballs; provision the
   Prometheus datasource (uid prom-lab, isDefault). Create a service account (Admin) + token.
3. agent.py: MCP stdio client; converts each selected mcp-grafana tool's input_schema -> an OpenAI function tool; loops
   gpt-4.1 with the curated toolset (list_datasources, query_prometheus, create_annotation, get_annotations,
   search_dashboards, get_dashboard_by_uid, update_dashboard). Capture the full session to out/agent_run.log.

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `upstream/mcp-grafana/`: copy of the upstream repository (no `.git`) at `04b5e302e57a5b3ced66cebabf86b022b9429d71`.
