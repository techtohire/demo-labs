# CAMEL — a red-vs-blue TABLETOP run by three CAMEL ChatAgents (Red, Blue, Umpire; gpt-4.1) on a FICTIONAL company network: Red names ATT&CK moves (conceptual, no exploit code), Blue defends with only its real inventory, the Umpire scores visibility, and the agents write a defensive gap report

Companion lab for the Network Technician video: https://youtu.be/YR3cHdR8Tkw

- Upstream project: https://github.com/camel-ai/camel
- Upstream source copy: `upstream/camel/` (copied from https://github.com/camel-ai/camel at commit `deb286f36702ab15a2cb890c6e223a79e4ce4284`; tag v0.2.90)
- Pinned ref: `deb286f36702ab15a2cb890c6e223a79e4ce4284`

## What the demo does

Can a group of AI agents run a security tabletop exercise on their own? In this video, three agents built with CAMEL, an open-source multi-agent framework, play a red-vs-blue tabletop on a fictional company network and produce a defensive gap report.

This is a conceptual, defense-focused exercise. It is NOT an attack walkthrough: the Red agent names attacker moves at the MITRE ATT&CK technique level only, with no exploit code, commands, or payloads. The whole environment is fictional, described in a small JSON file with documentation-only address ranges, an asset list, and a logging and control inventory that has deliberate blind spots.

Three CAMEL ChatAgents, each backed by gpt-4.1, take turns:
- RED proposes one realistic attacker move per round, mapped to an ATT&CK technique, building a coherent kill chain across rounds.
- BLUE responds using ONLY the log sources and controls it actually has: which source would detect the move, a Sigma-style rule idea, and a containment step. If it has no coverage, it says so.
- The UMPIRE scores each round against the true inventory as DETECTED, PARTIAL, or BLIND.

After five rounds the agents produce a scoreboard and a gap report: the undetected techniques, and the specific log sources and controls that would close each gap, such as endpoint detection and workstation logging, Sysmon and PowerShell script-block logging, an email gateway, DNS query logging, an egress web proxy, and east-west network flow visibility.

The takeaway: the multi-agent structure is what makes this useful. Red stays adversarial, Blue is held to real controls, and the Umpire keeps everyone honest and scores against ground truth, turning a vague "are we covered?" into a per-technique verdict and a prioritized defensive to-do list. Everything shown is the real, captured multi-agent conversation on a fictional network.

## What is synthetic or shimmed

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: version not recorded
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

### Install steps (as used in the demo)

**Setup (all on vdc /tmp)**

- uv venv py3.12 (camel-ai requires py >=3.10,<3.15). `uv pip install camel-ai` (0.2.90).
- DISCLOSED env pin: camel-ai 0.2.90 declares mcp>=1.3.0 but imports the v1 API (from mcp.server import FastMCP); the fresh resolve pulled mcp 2.x (FastMCP renamed to MCPServer) -> ImportError. Fixed by pinning mcp<2 (resolved to 1.30.0). Resolution only; CAMEL unmodified. Backend = OpenAI gpt-4.1 via your machine OPENAI_API_KEY.

### Versions recorded

- Upstream: `deb286f36702ab15a2cb890c6e223a79e4ce4284` (tag v0.2.90)
- Python / Node / tool versions mentioned in the notes: `mcp>=1.3.0`
- `requirements.txt` in this folder is the `pip freeze` of the environment the demo ran in.

## Run the lab

**The fictional network — ./lab/lab/network.json**

A small JSON file: company "Contoso-Fiction Ltd (fictional)"; 3 subnets on RFC5737 ranges (corp-user 203.0.113.0/24, datacenter 192.0.2.0/24, dmz 198.51.100.0/24); assets (DC01 domain controller, FS01 file server, SIEM01, WEB01 DMZ web app, VPN01, ~120 WKSTN-*, JUMP01 jump host); log_sources (Windows Security on DC01/FS01/JUMP01, perimeter firewall, VPN auth, web access) + controls (perimeter FW, VPN MFA, signature AV on servers only, DMZ<->corp segmentation). A separate `known_gaps_not_shared_with_blue` list (no EDR on workstations, no Sysmon/PowerShell logging, no DNS logging, no egress proxy, no east-west NetFlow) is given to the Umpire only.

**The agents — ./lab/agent/tabletop.py**

Three camel.agents.ChatAgent instances (gpt-4.1, temp 0): RED (sees topology; proposes one ATT&CK-mapped conceptual move per round, ends with a TECHNIQUE: line), BLUE (sees ONLY log_sources+controls; must say NO VISIBILITY when uncovered; gives a Sigma-style rule IDEA + containment from real controls), UMPIRE (sees the full inventory incl. gaps; emits VERDICT/TECHNIQUE/WHY). Orchestrator loops ROUNDS=5, threading a compact running history; then asks the Umpire for a gap report grounded in the rounds it scored. Round verdicts parsed via regex into out/rounds.json.

**The run (REAL captured — logs_tabletop_run.log)**

- R1 T1566.001 Spearphishing attachment -> Blue NO VISIBILITY (logs cover servers only; no email/workstation telemetry; AV not on WKSTN) -> UMPIRE BLIND.
- R2 T1059.001 PowerShell (macro) -> Blue NO VISIBILITY (no script-block/Sysmon/EDR on workstations) -> BLIND.
- R3 T1003.001 LSASS credential dumping -> Blue NO VISIBILITY -> BLIND.
- R4 T1021.002 SMB/admin-shares lateral to FS01+JUMP01 -> Blue PARTIAL (those servers forward Windows Security logs; workstation<->workstation still blind) -> PARTIAL.
- R5 T1068 privilege escalation on JUMP01 -> Blue PARTIAL (JUMP01 security log may show new admin/elevated logon; signature AV only) -> PARTIAL.
- Scoreboard: 3 BLIND + 2 PARTIAL + 0 fully DETECTED (every blind round is on the workstations with no endpoint visibility).
- Gap report (by the Umpire): undetected techniques tied to fixes - endpoint EDR + workstation logging (phishing/PowerShell/cred-dumping/lateral), Sysmon + PowerShell script-block logging (execution/escalation), email gateway (phishing), DNS query logging + egress web proxy (C2), east-west NetFlow (lateral), application allowlisting (escalation/PowerShell).

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `requirements.txt`: package versions used.
- `upstream/camel/`: copy of the upstream repository (no `.git`) at `deb286f36702ab15a2cb890c6e223a79e4ce4284`.
- Upstream files removed from the copy because they contain secret-scanner-style test fixtures (fake keys/tokens/private keys shipped in the upstream tests or examples); get them from the upstream repo at the pinned commit:
  - `camel/docs/cookbooks/advanced_features/agents_with_MCP.ipynb`
  - `camel/docs/cookbooks/applications/customer_service_Discord_bot_using_SambaNova_with_agentic_RAG.ipynb`
  - `camel/docs/cookbooks/applications/customer_service_Discord_bot_using_local_model_with_agentic_RAG.ipynb`
  - `camel/docs/cookbooks/applications/roleplaying_scraper.ipynb`
