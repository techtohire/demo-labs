# Splunk MCP Server — a gpt-4o SOC analyst agent triages a Splunk alert end-to-end (alert -> investigation -> MITRE ATT&CK -> containment -> report) on synthetic logs

Companion lab for the Network Technician video: https://youtu.be/c_1dQTApv_U

- Upstream project: https://github.com/splunk/splunk-mcp-server2
- Upstream source copy: `upstream/splunk-mcp-server2/` (copied from https://github.com/splunk/splunk-mcp-server2 at commit `fac6cbb37be057a68607642d8d60d9c19ba5a060`; default-branch HEAD at time of staging (no release tags; exact commit unknown))
- Pinned ref: `fac6cbb37be057a68607642d8d60d9c19ba5a060`

## What the demo does

A SOC analyst agent built on Splunk's own open-source Model Context Protocol (MCP) server works a security incident the way a Tier-2 analyst would: a scheduled detection fires, the agent triages the alert, pivots across data sources to reconstruct the full attack chain, maps every behavior to MITRE ATT&CK, recommends containment, and writes the incident report. On screen throughout: this is a synthetic lab. There is no real Splunk and no real data - only a disclosed mock of Splunk's management REST API running on the loopback interface, seeded with synthetic Windows event logs, so the whole thing stays offline and safe.

The tool is splunk/splunk-mcp-server2, a small Python/FastMCP server that talks to Splunk's REST API and exposes search and knowledge objects as MCP tools: validate_spl (a built-in query risk guardrail), search_oneshot and search_export, get_indexes, get_saved_searches, and run_saved_search. The analyst is GPT-4o connected to that server as a standard MCP client - it sees the tools, decides which to call, reads the results, and decides what to do next. The server is unmodified; the only stand-in is Splunk itself, which points at a mock REST backend on loopback instead of a real cluster.

The investigation starts from a single fired alert, a brute-force detection on a workstation. The agent re-runs that saved search, sees a burst of failed logons followed by a success for a service account, pulls the raw Windows Security events to confirm the brute force and the compromised valid account, and then - crucially, on its own initiative - pivots into Sysmon endpoint telemetry to see what happened after the logon. There it reconstructs the rest of the intrusion: an encoded PowerShell process, a DLL dropped in a temp folder, account discovery, a scheduled task for persistence, and a command-and-control beacon to an external host. It maps each step to MITRE ATT&CK by technique ID (T1110 Brute Force, T1059.001 PowerShell, T1055 process injection, T1053.005 Scheduled Task, T1071.001 command-and-control over web protocols), recommends layered containment and remediation, and writes a severity-rated incident report with a real timeline.

Disclosures shown on screen: this is a synthetic lab on loopback with no real data; the Splunk MCP server is unmodified and points at a disclosed mock of Splunk's management REST API seeded with synthetic Windows event logs; all addressing uses the reserved documentation ranges. The MCP tool calls and the model's reasoning are entirely real and captured from a live run.

## What is synthetic or shimmed

All targets, data and devices in this lab are synthetic or run only on your own machine (loopback, documentation IP ranges, `.test`/`.example` names). Anything that was patched, shimmed or mocked to make the demo run is described in the Installation and Run sections below and in the video.

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: Python 3.12 (as recorded in the run notes)
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Python 3.12-3.13 venv (uv). Deps: mcp[cli], httpx, python-dotenv, openai.
- OPENAI_API_KEY (box injects it). Model gpt-4o.
- NO Docker. NO real Splunk. openssl for a loopback self-signed cert.
- VERSION PINS (important): the repo imports `from mcp.server.fastmcp import FastMCP` with a `description=` kwarg.
  mcp 2.x renamed FastMCP->MCPServer (import fails); mcp 1.30 dropped the `description` ctor kwarg (TypeError).
  Pin `mcp[cli]==1.12.0` AND `pydantic==2.10.6` (newer pydantic triggers `cannot import eval_type_backport`).

### Install steps (as used in the demo)

**Install**

`git clone --depth 1 https://github.com/splunk/splunk-mcp-server2 repo`
`uv venv svenv --python 3.13 && uv pip install "mcp[cli]==1.12.0" "httpx>=0.25" python-dotenv openai "pydantic==2.10.6"`
(The server is run UNMODIFIED from repo/python with server.py.)

### Versions recorded

- Upstream: `fac6cbb37be057a68607642d8d60d9c19ba5a060` (default-branch HEAD at time of staging (no release tags; exact commit unknown))
- Python / Node / tool versions mentioned in the notes: `Python 3.12`, `pydantic==2.10.6`, `python 3.13`, `httpx>=0.25`
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run (lab + tool)**

1. DISCLOSED mock Splunk REST backend (all loopback, synthetic, built by me): `mock_splunk.py` — a ThreadingHTTPServer
   on https://127.0.0.1:8089 (self-signed cert; the server connects with VERIFY_SSL=false). It implements the exact
   endpoints splunk_client.py calls: POST /services/search/jobs/oneshot and /export (form `search`=SPL -> JSON
   {"results":[...]}); POST /services/saved/searches/<name>/dispatch -> {"sid"} then GET /services/search/jobs/<sid>
   (dispatchState=DONE) and /services/search/jobs/<sid>/results; GET /services/data/indexes and /services/saved/searches
   (entry[].content). A tiny keyword SPL responder filters the seeded event store (index=, EventCode, user, OR of
   EventCodes, `| stats count by ...`). Seeded with a SYNTHETIC intrusion on host FIN-WS-07 (RFC5737 addressing):
   wineventlog = Windows Security (18x 4625 failed logon for svc_backup from 198.51.100.74, then a 4624 success, plus a
   4698 scheduled-task-created); sysmon = EventCode 1 (encoded powershell, rundll32 of a Temp DLL, net user, schtasks
   OneDriveSync) + EventCode 3 (powershell -> C2 203.0.113.55:443).
2. Launch the UNMODIFIED server over stdio with env: TRANSPORT=stdio SPLUNK_HOST=127.0.0.1 SPLUNK_PORT=8089
   SPLUNK_TOKEN=lab VERIFY_SSL=false SPL_RISK_TOLERANCE=100 (100 avoids validate_spl guardrail false-rejects on lab
   queries — disclose as a config choice).
3. Drive it with the SOC analyst agent (lab/agent.py): gpt-4o as MCP client; converts MCP tool schemas -> OpenAI
   function-calling tools; system prompt = Tier-2 SOC analyst with staged workflow (triage/investigate/ATT&CK/
   containment/report); opening user message = the fired-alert text. Loop tool calls until "INVESTIGATION COMPLETE".
   Full transcript -> out/soc_run.log.

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `upstream/splunk-mcp-server2/`: copy of the upstream repository (no `.git`) at `fac6cbb37be057a68607642d8d60d9c19ba5a060`.
