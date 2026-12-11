# Junos MCP Server — AI agent audits two Juniper routers against a hardening baseline and fixes the drift with a commit-confirmed change (simulated devices)

Companion lab for the Network Technician video: https://youtu.be/JOC3k831Wmk

- Upstream project: https://github.com/Juniper/junos-mcp-server
- Upstream source copy: `upstream/junos-mcp-server/` (copied from https://github.com/Juniper/junos-mcp-server at commit `0fe6354dfc209a11e491f23e5cc1ecfa050ed069`; tag v1.1.1 (latest release; exact version unknown))
- Pinned ref: `0fe6354dfc209a11e491f23e5cc1ecfa050ed069`

## What the demo does

An AI agent uses Juniper's own open-source Junos MCP server to audit the configuration of two Juniper routers against a company hardening standard, find where one of them has drifted, and fix it with a safe, reviewed, commit-confirmed change. The Junos MCP server lets a language model operate Junos devices through the Model Context Protocol, using Juniper's PyEZ library to speak NETCONF over SSH. There is no real hardware anywhere here: the two routers are simulated on the loopback interface, and a small disclosed lab shim stands in for the device connection so the MCP server itself runs completely unmodified.

The agent (GPT-4.1) connects to the server as a real MCP client and audits both routers against four rules: every external BGP group must set an authentication key, every external BGP group must enable BFD for fast failure detection, the loopback protection filter must allow SSH only from the approved management network (never from the entire internet), and that filter must end with an explicit discard term that counts and logs. One router passes all four cleanly. The other fails all four, including SSH to its control plane left open to the entire internet. The agent builds a Junos set/delete fix, dry-runs it (a commit check plus a diff that changes nothing), applies it as a commit-confirmed with a five-minute automatic-rollback safety net, reviews the committed difference, then confirms it to make it permanent, and finally re-audits to prove the router is now compliant: exactly the review discipline a careful engineer uses on production gear.

Disclosures shown on screen: no real hardware is used; both routers are simulated on loopback with synthetic, documentation-only addressing. Only PyEZ's device/config transport is mocked by a disclosed shim; Juniper's MCP server runs unmodified, and every MCP tool call plus all of the agent's reasoning are real captured output. The Junos configuration shown is realistic lab config, not pulled from a live device.

## What is synthetic or shimmed

All targets, data and devices in this lab are synthetic or run only on your own machine (loopback, documentation IP ranges, `.test`/`.example` names). Anything that was patched, shimmed or mocked to make the demo run is described in the Installation and Run sections below and in the video.

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: Python 3.13 (as recorded in the run notes)
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Python 3.13 venv (uv).
- An OpenAI API key (box injects OPENAI_API_KEY; the agent uses `from openai import OpenAI`, model gpt-4.1).
- NO real Junos hardware. Two devices are simulated on loopback via a disclosed shim (see below). The MCP server
  itself is run UNMODIFIED straight from the repo.

### Install steps (as used in the demo)

**Install**

`git clone --depth 1 https://github.com/Juniper/junos-mcp-server repo`
`uv venv jvenv --python 3.13 && uv pip install --python jvenv/bin/python -r repo/requirements.txt openai`
(Pulls junos-eznc/PyEZ, ncclient, mcp[cli] 1.x, lxml, etc. mcp must stay <2.0 — repo pins it.)

### Versions recorded

- Upstream: `0fe6354dfc209a11e491f23e5cc1ecfa050ed069` (tag v1.1.1 (latest release; exact version unknown))
- Python / Node / tool versions mentioned in the notes: `Python 3.13`
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run**

1. devices.json: two routers (edge1=198.51.100.11, edge2=198.51.100.12), port 830, user netops, password auth
   (lab-only). Validation only needs ip/port/username (+auth type).
2. Disclosed lab shim (lab/shim/sitecustomize.py) — put its dir on PYTHONPATH so Python auto-imports it BEFORE jmcp
   binds `from jnpr.junos import Device` / `from jnpr.junos.utils.config import Config`. It installs a FakeDevice +
   FakeConfig into PyEZ:
   - FakeDevice: open/close/connected, `.cli(command)` returns realistic set-format config per host
     ("show configuration | display set", "| compare rollback N", "show bgp summary", "show system commit"),
     `.facts`, and `.rpc.get_commit_information()` returning an lxml <commit-information> whose
     <commit-confirmed> is "rollback pending" iff a commit-confirmed is pending.
   - FakeConfig: lock/unlock/rollback/commit_check(True), `.load(set_text)` applies set/delete to an in-memory
     candidate (copy of running), `.diff()` renders a set-style `[edit]` compare, `.commit(confirm=N)` moves
     candidate->running and sets the pending-confirm flag; a plain `.commit()` clears it (that's confirm_commit).
   - labconfigs.py holds the two baseline set-format configs keyed by host IP (edge1 compliant, edge2 drifts).
3. Agent (lab/agent.py): an mcp stdio client launches the UNMODIFIED server
   `python repo/jmcp.py -f lab/devices.json -t stdio` with env PYTHONPATH=lab/shim; gpt-4.1 is given the baseline
   and told to audit both routers and remediate failures with a reviewed commit-confirmed change. Transcript ->
   lab/out/agent_run.log.

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `upstream/junos-mcp-server/`: copy of the upstream repository (no `.git`) at `0fe6354dfc209a11e491f23e5cc1ecfa050ed069`.
