# SuzieQ — an AI agent runs a READ-ONLY network audit: it drives SuzieQ's REST API over a synthetic leaf-spine fabric, finds a down BGP session + an address-family mismatch, isolates the root cause with interface/LLDP evidence, proves reachability still holds with a path trace, and recommends a fix — without changing anything

Companion lab for the Network Technician video: https://youtu.be/Cd3FSR5WFV4

- Upstream project: https://github.com/netenglabs/suzieq
- Upstream source copy: `upstream/suzieq/` (copied from https://github.com/netenglabs/suzieq at commit `75198b5585ebef91f0659b6b1ec3c964cc2cd1ad`; commit 75198b5 (HEAD of the sparse clone used for the sample data))
- Pinned ref: `75198b5585ebef91f0659b6b1ec3c964cc2cd1ad`

## What the demo does

What if you could hand an AI agent a real network and let it audit routing health on its own, without ever letting it log into a router or change a single line of config? In this video we do exactly that with SuzieQ, an open-source network observability platform.

SuzieQ collects the state of a network - interfaces, routes, BGP and OSPF sessions, LLDP neighbors and more - into a queryable database, and it ships a REST API. Because SuzieQ is read-only, it is a safe tool to put in an autonomous agent's hands: the agent can investigate deeply but can never break anything.

The lab is SuzieQ's own synthetic sample dataset - a leaf-spine fabric with OSPF in the underlay and iBGP on top - loaded into SuzieQ and served read-only on loopback. We only analyze systems we own; nothing here is a live network. We give an AI agent a single tool (query SuzieQ) and one instruction: audit the fabric and isolate any routing fault, without changing anything.

Watch the agent work:
- It summarizes the device inventory and runs SuzieQ's health assertions.
- OSPF asserts clean, but the BGP assertion fails: one session is down and several are up but flagged with an address-family mismatch.
- It drills in - checking interface and LLDP state to rule out a cable or down port - and isolates the root cause with evidence.
- It traces the end-to-end path between two hosts to measure the blast radius, and shows reachability is still intact thanks to OSPF and redundant paths.
- It writes a findings report: root cause, evidence, blast radius, and a recommended fix - and takes no action, leaving the change to a human.

Everything shown is real captured output. This is a demonstration of a safe, read-only, agent-driven network audit pattern on a synthetic lab you own.

## What is synthetic or shimmed

We only analyze a system we OWN: SuzieQ's own SYNTHETIC sample dataset served read-only on loopback. Nothing here is a live network. Stated on a card and in the description. SuzieQ is read-only by design, so the agent observes but never configures a device.

- Namespace used: `ospf-ibgp` — a 14-node Cumulus leaf-spine fabric (spine01/02, leaf01-04, exit01/02, edge01, internet, server101-104), OSPF underlay + iBGP overlay.
- SuzieQ REST served on loopback 127.0.0.1 (a free high port; API key). Port 8000 was already held by ANOTHER agent's uvicorn on the shared box — I did NOT touch it and picked a free port instead.

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: Python 3.11 (as recorded in the run notes)
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Standalone CPython 3.11 via uv (suzieq requires python <3.12,>=3.10; your machine has 3.13). venv at ./venv.
- `uv pip install suzieq` (v0.25.0) + `openai` SDK (OPENAI_API_KEY from box env, model gpt-4.1).
- Sample data: sparse shallow clone of netenglabs/suzieq tests/data/parquet (46M) — SuzieQ's own synthetic multi-vendor fabric store.

### Install steps (as used in the demo)

**Prereqs / install (all on vdc /tmp)**

- Standalone CPython 3.11 via uv (suzieq requires python <3.12,>=3.10; your machine has 3.13). venv at ./venv.
- `uv pip install suzieq` (v0.25.0) + `openai` SDK (OPENAI_API_KEY from box env, model gpt-4.1).
- Sample data: sparse shallow clone of netenglabs/suzieq tests/data/parquet (46M) — SuzieQ's own synthetic multi-vendor fabric store.

### Versions recorded

- Upstream: `75198b5585ebef91f0659b6b1ec3c964cc2cd1ad` (commit 75198b5 (HEAD of the sparse clone used for the sample data))
- Python / Node / tool versions mentioned in the notes: `CPython 3.11`
- `requirements.txt` in this folder is the `pip freeze` of the environment the demo ran in.

## Run the lab

**The agent (OUR harness) — ./lab/agent/suzieq_agent.py**

A gpt-4.1 agent with a SINGLE tool: `suzieq(table, verb, filters)` wrapping the read-only SuzieQ REST API (tables device/bgp/ospf/interface/lldp/route/address/path; verbs show/summarize/assert). System prompt: read-only investigator; never applies fixes (SuzieQ can't); work methodically inventory -> assertions -> drill into failures for root cause -> blast radius -> findings report with a RECOMMENDED fix; "a synthetic lab you own; only analyze systems you own." Given one task: audit routing health in ospf-ibgp, isolate any fault, read-only.

**The run (REAL captured — logs/agent_run.log)**

The agent autonomously made 5 tool calls then wrote a report. REAL results over the synthetic store:
- device summarize -> 14 devices, all status=alive.
- ospf assert -> 32/32 pass (underlay healthy).
- bgp assert -> 39 checks: exit02 swp2 is NotEstd ("Waiting for Peer IPv6 LLA"); several spine<->leaf sessions Established but FAIL "Not all Afi/Safis enabled". (1 of 45 sessions down; AFI/SAFI gap on the fabric.)
- interface show exit02 swp2 -> adminState up, operState up, mtu 9216 -> port is up.
- lldp show exit02 -> swp2 -> spine02 swp5 -> neighbor seen, so L1/L2 are fine; root cause isolated to the BGP layer / peer side (unnumbered peering waiting on the peer's IPv6 link-local).
- path show 198.51.100.10 -> 198.51.100.10 -> multiple ECMP paths via both spines, every hop clean (hopError="", mtuMatch=true) -> reachability INTACT, blast radius contained.
- Findings report: ROOT CAUSE (AFI/SAFI mismatch on spine-leaf + one down session) / EVIDENCE (the assert output; interface up + LLDP neighbor) / BLAST RADIUS (no outage today via OSPF+ECMP, route exchange at risk) / RECOMMENDED FIX (sync address families both ends; bring up the stuck peer; re-run asserts) / "No action taken" — human applies the change.

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `requirements.txt`: package versions used.
- `upstream/suzieq/`: copy of the upstream repository (no `.git`) at `75198b5585ebef91f0659b6b1ec3c964cc2cd1ad`.
- Upstream files removed from the copy because they contain secret-scanner-style test fixtures (fake keys/tokens/private keys shipped in the upstream tests or examples); get them from the upstream repo at the pinned commit:
  - `suzieq/suzieq/config/etc/key.pem`
  - `suzieq/suzieq/config/etc/ssh_insecure_key`
  - `suzieq/tests/test_cert_CA/server-key.pem`
  - `suzieq/tests/unit/poller/controller/sources/netbox/data/rest_server/self-signed.key`
  - `suzieq/tests/unit/poller/controller/sources/netbox/data/rest_server/valid.key`
  - `suzieq/tests/unit/poller/shared/sample_key`
