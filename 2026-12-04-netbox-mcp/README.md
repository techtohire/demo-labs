# NetBox MCP Server (NetBox Labs) — read-only MCP for a NetBox source of truth

Companion lab for the Network Technician video: https://youtu.be/vTB8ZkmCQoQ

- Upstream project: https://github.com/netboxlabs/netbox-mcp-server
- Upstream source copy: `upstream/netbox-mcp-server/` (copied from https://github.com/netboxlabs/netbox-mcp-server at commit `4c6d9bca8a72a070eacfaccb596039d08d22613d`; local-clone HEAD used in demo)
- Pinned ref: `4c6d9bca8a72a070eacfaccb596039d08d22613d`

## What the demo does

The NetBox MCP server is an open-source, read-only Model Context Protocol server from NetBox Labs that lets a large language model query your NetBox source of truth. In this hands-on walkthrough we connect an MCP client plus an LLM to the real, unmodified server and let it answer everyday network-engineering questions entirely through read-only tool calls.

Honest disclosure: standing up a full NetBox from source needs PostgreSQL and Redis, which is heavy for a short demo, so on screen the data store behind the server is a faithful local mock of the NetBox REST API, the same approach used in our Wazuh MCP video. The MCP server itself is the real project and is completely unchanged; only its backend is a stand-in. All data is synthetic and uses documentation IP ranges (RFC 5737).

You will see the server expose its five tools over the Model Context Protocol (get objects, get object by ID, get change logs, search objects, and get available prefixes), then the LLM choose and call those tools to answer four questions: which devices have unused interfaces, what is in a given VLAN, which IP addresses are on a router's uplinks, and which prefixes have no VLAN assigned. The server is read-only by design, so every step is a safe lookup and nothing is ever written back to the source of truth.

## What is synthetic or shimmed

All targets, data and devices in this lab are synthetic or run only on your own machine (loopback, documentation IP ranges, `.test`/`.example` names). Anything that was patched, shimmed or mocked to make the demo run is described in the Installation and Run sections below and in the video.

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: Python 3.11 (as recorded in the run notes)
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Python 3.11–3.15, `uv` (0.13+) OR pip. `uv sync` from a clone, or `uvx netbox-mcp-server` / `pip install netbox-mcp-server`.
- A reachable NetBox (or a stand-in that serves the NetBox REST API — see lab) and a **read-only** API token.
- Env: `NETBOX_URL`, `NETBOX_TOKEN`, `TRANSPORT=stdio` (default) or `http`, `VERIFY_SSL`.
- An MCP client. Claude is the documented client; here we wrote a tiny MCP client (`mcp` Python SDK, stdio) that drives **gpt-4.1** via OpenAI function-calling, converting the MCP tool schemas to OpenAI tools.

### Install steps (as used in the demo)

**Install / run (what we used)**

```
git clone https://github.com/netboxlabs/netbox-mcp-server.git
cd netbox-mcp-server && uv sync
NETBOX_URL=http://127.0.0.1:8080/ NETBOX_TOKEN=<ro-token> TRANSPORT=stdio uv run netbox-mcp-server
```
Our client spawns the server over stdio, does the MCP handshake, lists tools, then runs a gpt-4.1 tool-calling loop. Client venv: `python -m venv … && pip install mcp openai`.

### Versions recorded

- Upstream: `4c6d9bca8a72a070eacfaccb596039d08d22613d` (local-clone HEAD used in demo)
- Python / Node / tool versions mentioned in the notes: `Python 3.11`
- `requirements.txt` in this folder is the `pip freeze` of the environment the demo ran in.

## Run the lab

**Lab — faithful LOCAL MOCK of the NetBox REST API (honest, stated on screen)**

- Full NetBox from source needs PostgreSQL + Redis + Django migrations — too heavy for a short demo, and neither DB server was installed on your machine (only the psql client). The user explicitly sanctioned a REST mock (same as the Wazuh MCP build), **disclosed on screen and in the description**.
- `lab/mock_netbox.py` (stdlib `http.server`, no deps): serves the NetBox REST shapes the server calls — paginated list `{count,next,previous,results}`, object-by-id, `q=` substring search, `/available-prefixes/`, `core/object-changes/`, `/api/status/`. Generic NetBox-ish filter semantics: FK `<x>`/`<x>_id` (slug/name vs id), `vid`, `enabled`, `cabled`, `vlan_id=null`, `<field>__empty=true`, plus ip-address→device via assigned interface. The MCP server is **real and unmodified**; only the backend is a stand-in.
- Seed (all synthetic, RFC5737 docs IPs only): site **LAB-DC1**; devices router1, router2, switch1, switch2; interfaces (mix of cabled-with-IP, disabled spares, and enabled-but-unused); VLANs 10 MGMT / 20 USERS / 30 VOICE / 99 NATIVE; prefixes 192.0.2.0/30, 192.0.2.4/30, 198.51.100.0/24, 203.0.113.0/24 (VLAN 20), 203.0.113.128/25 (no VLAN); circuit LAB-CKT-001. Everything on 127.0.0.1.

**Engineer questions asked (read-only, real answers)**

1. Devices at LAB-DC1 with **unused** interfaces (disabled, or enabled w/ no cable & 0 IPs) → router1 Gi0/2, router2 Gi0/1, switch1 Gi1/0/3 + Gi1/0/4, switch2 Gi1/0/2.
2. What's in **VLAN 20** → 20 (USERS) @ LAB-DC1; prefix 203.0.113.0/24; untagged ports switch1 Gi1/0/2 & Gi1/0/3.
3. IPs on **router1's uplinks** (desc starts with UPLINK) → Gi0/0 192.0.2.1/30, Gi0/1 192.0.2.5/30.
4. Prefixes with **no VLAN** → 192.0.2.0/30, 192.0.2.4/30, 198.51.100.0/24, 203.0.113.128/25.

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `requirements.txt`: package versions used.
- `upstream/netbox-mcp-server/`: copy of the upstream repository (no `.git`) at `4c6d9bca8a72a070eacfaccb596039d08d22613d`.
