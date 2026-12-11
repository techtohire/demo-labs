# Wazuh MCP Server (MCP for a Wazuh SIEM; AI alert triage & threat hunting)

Companion lab for the Network Technician video: https://youtu.be/rPt-9qEIUJU

- Upstream project: https://github.com/gensecaihq/Wazuh-MCP-Server
- Upstream source copy: `upstream/Wazuh-MCP-Server/` (copied from https://github.com/gensecaihq/Wazuh-MCP-Server at commit `ec390ec3518ef866fc2fcd382cb9c97bec450e9d`; tag v5.1.1)
- Pinned ref: `ec390ec3518ef866fc2fcd382cb9c97bec450e9d`

## What the demo does

Hands-on lab with the Wazuh MCP Server, an open-source Model Context Protocol server that puts a Wazuh SIEM behind MCP tools so an AI client can do real alert triage and threat hunting. We stand up a loopback-only Wazuh stand-in with synthetic alerts, connect the unmodified server, and drive it with an MCP client plus a language model acting as a SOC analyst. The model reconstructs an intrusion kill chain, maps it to MITRE ATT&CK, and hunts a command-and-control beacon correlated with critical CVEs, all read-only by default. Everything runs locally against lab data; no production SIEM or outside systems are contacted.

## What is synthetic or shimmed

- No Docker and no real Wazuh on your machine, so we ran a small local **mock** of the Wazuh Manager API (HTTPS self-signed, 127.0.0.1:55000) and a minimal Indexer `_search`/aggregation emulator (HTTP, 127.0.0.1:9200). The Wazuh MCP Server itself is the real, unmodified project.
- Seeded synthetic alerts only, documentation/RFC1918 addresses: SSH brute force then a success, sudo-to-root, a "possible web shell" FIM add, a 60s command-and-control beacon on TCP/4444, a Windows LSASS credential-dump alert, plus benign noise; and staged critical CVEs (Log4Shell CVE-2021-44228, OpenSSH CVE-2024-6387, etc.) in the vulnerabilities index.
- An MCP client + an LLM acting as a SOC analyst: (1) triage "last 24h on the DMZ web host — active intrusion?" and (2) threat hunt for C2 beaconing + chainable critical CVEs. Read-only token throughout.

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: Python 3.11 (as recorded in the run notes)
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Linux, Python 3.11–3.13, `git`, `openssl`.
- For the real product: Docker + Compose v2, a Wazuh 4.8.0–4.14.11 Manager API user, and the Wazuh Indexer (alerts/vulns/compliance need the Indexer).
- An MCP client + an LLM (OpenAI/Anthropic/local vLLM/Ollama/LM Studio). The server needs no model itself.

### Install steps (as used in the demo)

**Install (from source, no Docker — what we used)**

```
git clone https://github.com/gensecaihq/Wazuh-MCP-Server.git
cd Wazuh-MCP-Server
python -m venv venv && . venv/bin/activate
pip install -e .            # extras: ".[redis,gcf]" optional
cp .env.example .env        # then edit .env (see below)
```
Docker path (where Docker exists): `docker compose up -d`, or pull `ghcr.io/gensecaihq/wazuh-mcp-server:latest`.

### Versions recorded

- Upstream: `ec390ec3518ef866fc2fcd382cb9c97bec450e9d` (tag v5.1.1)
- Python / Node / tool versions mentioned in the notes: `Python 3.11`
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run (lab, loopback)**

Minimal `.env` for a dev/lab run (ENVIRONMENT=development avoids the production AUTH_SECRET_KEY gate):
```
WAZUH_HOST=<manager-host>            WAZUH_PORT=55000
WAZUH_USER=<api-user>               WAZUH_PASS=<api-pass>
WAZUH_ALLOW_SELF_SIGNED=true         # lab only; verify certs in prod
WAZUH_INDEXER_HOST=http://<indexer>  WAZUH_INDEXER_PORT=9200
WAZUH_INDEXER_USER=<user>           WAZUH_INDEXER_PASS=<pass>
ENVIRONMENT=development  AUTH_MODE=bearer  MCP_HOST=127.0.0.1  MCP_PORT=3000
MCP_API_KEY=$(python -c "import secrets;print('wazuh_'+secrets.token_urlsafe(32))")
MCP_API_KEY_SCOPES="wazuh:read"      # add "wazuh:write" only for active-response
AUTH_SECRET_KEY=$(openssl rand -hex 32)
```
```
set -a; . ./.env; set +a
python -m wazuh_mcp_server
curl -s http://127.0.0.1:3000/health      # liveness
curl -s http://127.0.0.1:3000/ready       # Manager + Indexer reachability
# mint a bearer token from the API key, then speak MCP:
curl -s -X POST http://127.0.0.1:3000/auth/token -H 'Content-Type: application/json' -d '{"api_key":"<MCP_API_KEY>"}'
# POST /mcp with Authorization: Bearer <token>, Accept: application/json, text/event-stream
#   initialize -> tools/list -> tools/call
```
Drive it with an MCP client + LLM: list tools, convert them to the model's function schema, let the model call tools in a loop, feed results back. Use a local vLLM/Open WebUI or Ollama endpoint to keep SIEM data on-prem (`compose.local-llm.yml`).

## Files

- No lab sources survived this demo's cleanup, so this folder holds only this README and the upstream source copy. The Installation and Run sections above are reconstructed from the run notes.
- `upstream/Wazuh-MCP-Server/`: copy of the upstream repository (no `.git`) at `ec390ec3518ef866fc2fcd382cb9c97bec450e9d`.
