# pyATS + Genie MCP — read-only pre/post-change BGP validation with a Genie diff

Companion lab for the Network Technician video: https://youtu.be/XhfUomhw-Hk

- Upstream project: https://github.com/automateyournetwork/pyATS_MCP
- Upstream source copy: `upstream/pyATS_MCP/` (copied from https://github.com/automateyournetwork/pyATS_MCP at commit `3750e8c6f72395e3a2fe7db5ad3e85d9bfea829a`; local-clone HEAD used in demo)
- Pinned ref: `3750e8c6f72395e3a2fe7db5ad3e85d9bfea829a`

## What the demo does

Can you prove a maintenance-window change didn't break anything? In this hands-on, read-only lab we use an open-source pyATS + Genie MCP server to do real pre/post-change validation on BGP. A language model takes a "before" snapshot of the BGP feature, the approved change is applied, it takes an "after" snapshot, and then a genuine Genie diff compares the two. The diff catches the one thing that mattered - an external BGP neighbor silently falling from Established to Idle - and the model explains the impact and recommends holding the change.

Everything is synthetic and local. The router is a simulated IOS-XE device running on loopback (Cisco's own Unicon mock device), replaying real captured show output, using documentation address space only. The whole flow is strictly read-only: the MCP server has no configuration tool at all, so the model can learn and diff state but can never change the device.

What you'll see:
- pyATS/Genie "learn" gathering a whole feature into one structured object across several show commands
- Saving named before/after snapshots over a streamable-HTTP MCP interface
- A real Genie diff isolating exactly what changed between the two snapshots
- An LLM reading the diff and giving a plain-English verdict, impact, and recommendation
- A read-only-by-design workflow: investigate freely, but every write path is simply absent

This is part of an ongoing series demoing open-source AI agents and MCP servers for network and security engineers, each run end-to-end on a local lab with synthetic data.

## What is synthetic or shimmed

- Device: edge-rtr1, a simulated Cisco IOS-XE router served by Cisco's own Unicon `mock_device_cli`:
  `mock_device_cli --os iosxe --mock_data_dir lab/active --state general_login --hostname edge-rtr1`.
  The mock replays REAL captured, Genie-parseable show output (we verified each command parses).
- Mock data format (lab/mock_pre/edge-rtr1.yaml, lab/mock_post/edge-rtr1.yaml): states general_login (Username:)
  -> general_password (Password:) -> general_enable (%N#). The enable state must answer the iosxe connect
  sequence: `term length 0`, `term width 0`, `show version`, and crucially `show version | include operating mode`
  (empty), or connect raises SubCommandFailure.
- learn('bgp') on iosxe issues: show bgp all summary, show bgp all neighbors, show bgp all, show bgp all detail,
  show ip bgp all dampening parameters, show ip bgp template peer-policy/peer-session, show vrf detail | inc (VRF.
  Only `show bgp all summary` (neighbor + state_pfxrcd) and `show bgp all neighbors` (session_state,
  connection.state) need real content; the rest can be empty (Genie skips what fails to parse).
- Scenario = pre/post-change validation. PRE: eBGP neighbor 203.0.113.2 (AS65002) Established, 6 prefixes, plus a
  second neighbor 198.51.100.2 (AS65003). The "approved change" is applied by a LOCAL harness tool
  (lab_apply_maintenance_change) that swaps lab/active/edge-rtr1.yaml from the pre state to the post state, so the
  next connect sees the post device. POST: 203.0.113.2 is Idle. Addresses are RFC5737 documentation space only.
- Testbed connection `arguments:` must set `mit: True`, `init_exec_commands: []`, `init_config_commands: []`
  (and learn_hostname True, connection_timeout 60). Without mit, the server's default connect sequence hangs on
  the mock. These args are read by the server (_get_testbed_connection_args) and take precedence over its defaults.

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: Python 3.10 (as recorded in the run notes)
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Python 3.10+ venv. `pip install pyats[full]==25.2.0 mcp>=2.3 pydantic python-dotenv requests` (that's the
  repo's requirements.txt). pyats[full] is a large install (genie, unicon, genieparser) — a few minutes; no Docker.
- Agent side: an MCP streamable-HTTP client + an LLM. Used OpenAI gpt-4.1 (OPENAI_API_KEY in env). Server needs no LLM.
- mcp SDK note: the client entrypoint is `mcp.client.streamable_http.streamable_http_client(url)` and it yields a
  2-tuple (read_stream, write_stream). Tool schema attr is `input_schema` in this mcp version (fall back to
  `inputSchema`). Server import uses `httpx2` (not httpx).

### Install steps (as used in the demo)

**Install / run the server**

```
git clone https://github.com/automateyournetwork/pyATS_MCP
python3 -m venv venv && ./venv/bin/pip install -r pyATS_MCP/requirements.txt openai
PYATS_TESTBED_PATH=lab/active_tb.yaml PYATS_MCP_HTTP_HOST=127.0.0.1 PYATS_MCP_HTTP_PORT=8080 \
  ./venv/bin/python pyATS_MCP/pyats_mcp_server.py          # streamable-HTTP at http://127.0.0.1:8080/mcp
```
Gotcha: the server holds a flock on a task-store lock file (~/.pyats-mcp). Kill the old process (and any
mock_device_cli children) before restarting or startup fails with BlockingIOError (Errno 11).

### Versions recorded

- Upstream: `3750e8c6f72395e3a2fe7db5ad3e85d9bfea829a` (local-clone HEAD used in demo)
- Python / Node / tool versions mentioned in the notes: `Python 3.10`, `mcp>=2.3`
- `requirements.txt` in this folder is the `pip freeze` of the environment the demo ran in.

## Run the lab

**Driver (what runs the agent)**

driver.py connects the MCP streamable-HTTP client, exposes pyats_list_devices / pyats_learn_feature /
pyats_diff_learned_snapshots to gpt-4.1 as tools plus one local tool lab_apply_maintenance_change, and runs a
tool-calling loop: list -> learn before -> apply change (local swap) -> learn after -> diff -> stop & write a
plain-English verdict. The LLM only ever sees/uses structured tool output; the swap is an explicit, labeled lab
action (not pretending the model changed the device).

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `requirements.txt`: package versions used.
- `upstream/pyATS_MCP/`: copy of the upstream repository (no `.git`) at `3750e8c6f72395e3a2fe7db5ad3e85d9bfea829a`.
