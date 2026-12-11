# HolmesGPT — AI SRE / incident root-cause agent (WAN-link alert RCA) (2026-12-04)

Companion lab for the Network Technician video: https://youtu.be/JWppLbRXPp4

- Upstream project: https://github.com/HolmesGPT/holmesgpt
- Upstream source copy: `upstream/holmesgpt/` (copied from https://github.com/HolmesGPT/holmesgpt at commit `9b3654e2c05f10637bf9bb7cee6883762ed59b8d`; tag 0.49.0)
- Pinned ref: `9b3654e2c05f10637bf9bb7cee6883762ed59b8d`

## What the demo does

A hands-on walkthrough of HolmesGPT, an open-source CNCF AI agent for investigating incidents and finding root causes. We give it a classic network problem with no real gear involved: an alert fires for high latency and packet loss on a WAN link, and we let the agent investigate the metrics and logs itself, in a read-only agentic loop, down to the root cause and a proposed fix.

The lab is a local, self-contained mock. We run a Prometheus binary on the loopback interface and backfill it with synthetic time series for a single WAN uplink, and we give HolmesGPT a small custom toolset that reads the router's device logs and its config-change archive. From one alert, the agent runs six read-only tool calls - four PromQL range queries plus two log reads - finds latency jumping to 240 ms with packet loss and climbing interface CRC errors, correlates that to a config change that forced a duplex mismatch against the peer, and proposes reverting to auto-negotiation on both ends.

Everything shown is a synthetic lab, disclosed on screen: the Prometheus data and the router logs are mocks, everything runs on the loopback interface only, and every address is from the documentation ranges reserved for examples.

## What is synthetic or shimmed

1. Generate synthetic metrics as an OpenMetrics file with explicit past timestamps (a WAN uplink: wan_link_rtt_milliseconds, wan_link_packet_loss_ratio, interface_input_errors_total [counter], interface_crc_errors_total [counter]) for device=edge-rtr1, interface=GigabitEthernet0/1, peer=203.0.113.2. Make the values flat before a "config change" time, then degrade sharply after. End the file with `# EOF`.
2. Backfill it straight into a TSDB (no need to scrape live, no waiting):
   `promtool tsdb create-blocks-from openmetrics wan_metrics.om tsdb`
3. Start Prometheus on loopback pointed at that TSDB:
   `prometheus --storage.tsdb.path=tsdb --storage.tsdb.retention.time=1y --web.listen-address=127.0.0.1:9090`
4. Write synthetic router logs: edge-rtr1-syslog.log (CONFIG_I by netadmin, %CDP-4-DUPLEX_MISMATCH, %HW-2-INTF_ERR) and edge-rtr1-config-archive.txt (a running-config diff: speed auto/duplex auto -> speed 100/duplex half; peer stays auto).

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: Python 3.10 (as recorded in the run notes)
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Python 3.10+ venv. `pip install holmesgpt` (CLI is `holmes`; we used 0.49.0).
- An LLM key; OPENAI_API_KEY in the env works. Run with `--model gpt-4.1`.
- For this lab: a Prometheus binary (download the official release tarball; no Docker) and promtool (ships with it).

### Install steps (as used in the demo)

**Install**

```
python3 -m venv holmes-venv && ./holmes-venv/bin/pip install holmesgpt
# Prometheus (no Docker):
curl -sL -o prom.tar.gz https://github.com/prometheus/prometheus/releases/download/v3.1.0/prometheus-3.1.0.linux-amd64.tar.gz
tar xzf prom.tar.gz
```

**HolmesGPT config**

- Enable the built-in Prometheus toolset via a config file:
  ```yaml
  toolsets:
    prometheus/metrics:
      enabled: true
      config:
        prometheus_url: http://127.0.0.1:9090
  ```
- Give it the logs via a custom command toolset (separate YAML passed with `-t`):
  ```yaml
  toolsets:
    wan_router_observability:
      description: "Read-only router logs + config archive (LAB MOCK)"
      tags: [cli]
      tools:
        - name: fetch_router_syslog
          description: "recent syslog from edge-rtr1"
          command: "cat /path/edge-rtr1-syslog.log"
        - name: fetch_config_change_archive
          description: "running-config diff for edge-rtr1"
          command: "cat /path/edge-rtr1-config-archive.txt"
  ```

### Versions recorded

- Upstream: `9b3654e2c05f10637bf9bb7cee6883762ed59b8d` (tag 0.49.0)
- Python / Node / tool versions mentioned in the notes: `Python 3.10`
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run (headless)**

```
holmes ask "<WANLinkDegraded alert text + which metrics/logs to use>" \
  --model gpt-4.1 --config holmes-config.yaml -t wan-toolset.yaml --no-interactive
```

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `upstream/holmesgpt/`: copy of the upstream repository (no `.git`) at `9b3654e2c05f10637bf9bb7cee6883762ed59b8d`.
- Upstream files left out of the copy (too large or dropped):
  - `bin/go-cve-rebuild/arm64/argocd.gz (69 MB)`
  - `bin/go-cve-rebuild/amd64/argocd.gz (74 MB)`
- Upstream files removed from the copy because they contain secret-scanner-style test fixtures (fake keys/tokens/private keys shipped in the upstream tests or examples); get them from the upstream repo at the pinned commit:
  - `holmesgpt/docs/operator/destinations.md`
  - `holmesgpt/tests/test_mcp_oauth.py`
