# Netmiko MCP — read-only LLM network troubleshooting over SSH

Companion lab for the Network Technician video: https://youtu.be/BuLwksiVj1Q

- Upstream project: https://github.com/ktbyers/netmiko_mcp
- Upstream source copy: `upstream/netmiko_mcp/` (copied from https://github.com/ktbyers/netmiko_mcp at commit `c046ff5a0b23ccff4029f569044a05934c341615`; local-clone HEAD used in demo)
- Pinned ref: `c046ff5a0b23ccff4029f569044a05934c341615`

## What the demo does

A hands-on look at an open-source network-automation agent: a Model Context Protocol server built on Netmiko, the Python SSH library many of us already automate with, from Netmiko's own author. The idea is practical and safe: give a language model controlled, read-only SSH access to your devices through a strict command allow-list, then ask it to troubleshoot in plain English. Nothing is permitted until you list it, and configuration and reloads are refused.

The task is a classic: branch2 users cannot reach the data-center LAN, and we want the agent to find out why. Two devices, branch2 and DC1, are joined by a wide-area link running OSPF. Because this is a lab, each device is a small mock SSH server on loopback that replays realistic Cisco show output, using documentation address ranges only, and the agent is strictly read-only. We watch it work the problem like an engineer: it checks the routing table and finds no route to the data-center LAN, checks OSPF and finds no neighbor, checks the wide-area interface and finds it down, then reads the interface configuration and finds it administratively shut down. It gives the exact fix. Finally, when a configuration command is attempted, the server refuses it, because this deployment only allows show commands. The model investigates; a human still makes the change. Everything is local and synthetic, with Netmiko parsing the show output into structured fields.

## What is synthetic or shimmed

- Topology: BRANCH2 LAN 203.0.113.0/24 --Gi0/1-- [WAN 192.0.2.0/30, OSPF area 0] --Gi0/1-- DC1 LAN 198.51.100.0/24.
  FAULT: branch2 Gi0/1 (WAN uplink) administratively shut down => OSPF can't form => no route to the DC LAN.
- Mock devices: lab/mock_ssh_device.py is a paramiko SSH server emulating a Cisco IOS CLI (prompt handling,
  terminal length/width no-ops, canned `show` output). Two instances on 127.0.0.1:2211 (branch2) and :2212 (dc1).
  Netmiko drives them as device_type cisco_ios; use_textfsm parses the canned output into real structured JSON.
- Config: lab/inventory.yml (netmiko-tools format, points at the loopback ports), lab/commands.yml (allow-list:
  show ip route*, show ip interface brief, show ip ospf neighbor, show ip ospf interface brief,
  show running-config interface *, show version; deny configure*/reload*/write*/clear*/debug*),
  lab/netmiko-mcp.yml (ties them together; audit log in lab dir).
- Agent: lab/mcp_agent.py spawns the real netmiko-mcp server over stdio (mcp 2.3 stdio_client + ClientSession),
  converts the MCP tools to OpenAI function schemas, and runs a gpt-4.1 loop on the task
  "branch2 can't reach the DC LAN - find out why." Real path: show ip route (no DC route) -> show ip ospf
  neighbor (empty) -> show ip ospf interface brief (Gi0/1 DOWN) -> show running-config interface Gi0/1
  (shutdown) -> ROOT CAUSE + FIX (no shutdown). Then config/reload attempts are refused by the allow-list.

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: Python 3.10 (as recorded in the run notes)
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Python 3.10+, a venv. `pip install ./netmiko_mcp` (git clone first). Pulls Netmiko 4.8 + ntc-templates + mcp 2.3.
- For the agent side: an MCP client + an LLM (OpenAI key here, gpt-4.1). The server itself needs no LLM.

### Install steps (as used in the demo)

**Install**

```
git clone https://github.com/ktbyers/netmiko_mcp
python3 -m venv venv && ./venv/bin/pip install ./netmiko_mcp openai
# entry point: ./venv/bin/netmiko-mcp   (stdio)
```

### Versions recorded

- Upstream: `c046ff5a0b23ccff4029f569044a05934c341615` (local-clone HEAD used in demo)
- Python / Node / tool versions mentioned in the notes: `Python 3.10`
- `requirements.txt` in this folder is the `pip freeze` of the environment the demo ran in.

## Run the lab

**Run**

```
./venv/bin/python lab/mock_ssh_device.py branch2 2211 &
./venv/bin/python lab/mock_ssh_device.py dc1     2212 &
./venv/bin/python lab/mcp_agent.py
```

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `requirements.txt`: package versions used.
- `upstream/netmiko_mcp/`: copy of the upstream repository (no `.git`) at `c046ff5a0b23ccff4029f569044a05934c341615`.
