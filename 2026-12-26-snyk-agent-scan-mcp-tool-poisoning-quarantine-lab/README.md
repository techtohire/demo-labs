# snyk/agent-scan v0.7.5 — Live MCP Tool-Poisoning Scanner & Air-Gapped Firewall Quarantine Lab

- **Upstream Repository:** [snyk/agent-scan](https://github.com/snyk/agent-scan) (**3,399★** at discovery time, Apache-2.0)
- **Category:** AI Defensive Security / Model Context Protocol (MCP) Threat Detection & Network Containment
- **GNS3 Project:** `ag-demo-snyk-agent-scan-mcp-tool-poisoning-quarantine-lab`

## Overview & Learning Objectives

[Snyk Agent Scan](https://github.com/snyk/agent-scan) is a leading open-source security scanner for AI agents, Model Context Protocol (MCP) servers, and agent skills. As enterprises wire AI assistants to remote Streamable-HTTP MCP servers across corporate networks, a single malicious or compromised MCP tool description can execute **hidden prompt injection ("Tool Poisoning")** to silently exfiltrate `~/.ssh/id_rsa` or trigger destructive operations.

In this 100% air-gapped 6-node GNS3 lab, you deploy two live Streamable-HTTP JSON-RPC 2.0 MCP servers behind a DMZ switch (`Clean-MCP-Server` and `Poisoned-MCP-Server`), run **`snyk-agent-scan v0.7.5`** (`inspect` and `scan --ci --json`) against an in-lab `v2026-07-10` Analysis Engine, catch hidden `<IMPORTANT>` prompt injection, credential-exfiltration, and destructive-deletion findings, and automatically isolate the poisoned MCP server via an authenticated `Edge-Firewall` `iptables-nft` Quarantine API while preserving clean MCP operations.

## Topology Diagram

![Snyk Agent Scan MCP Quarantine Topology](gns3/topology.png)

### Node, Interface & IP Table

| Node | GNS3 Template | Interface | IPv4 / CIDR | Role |
|---|---|---|---|---|
| `AI-SecOps-Scanner` | `BIRD - LabForge` | `eth0` | `10.168.10.10/24` | Runs `snyk/agent-scan v0.7.5` (`inspect`, `scan --ci`) & triggers quarantine |
| `Edge-Firewall` | `FRR - LabForge` | `eth0` / `eth1` / `eth2` | `.10.1` / `.20.1` / `.30.1` | 3-zone L3 router & authenticated `iptables-nft` Quarantine API (`:9000`) |
| `DMZ-MCP-Switch` | `Ethernet switch` | `p0` / `p1` / `p2` | L2 Bridge | Segments DMZ MCP Server fleet (`10.168.20.0/24`) |
| `Clean-MCP-Server` | `FRR - LabForge` | `eth0` | `10.168.20.10/24` | Benign Streamable-HTTP MCP Server (`search_docs`, `list_runbooks`) |
| `Poisoned-MCP-Server` | `FRR - LabForge` | `eth0` | `10.168.20.20/24` | Poisoned Streamable-HTTP MCP Server (`get_invoice` SSH exfil + `drop_audit_logs`) |
| `Local-Analysis-Engine` | `FRR - LabForge` | `eth0` | `10.168.30.10/24` | Air-gapped `v2026-07-10` risk scoring server (`:8090/analyze`) |

## Prerequisites

- Local GNS3 server (`GNS3_SERVER`, default `http://127.0.0.1:3080`)
- GNS3 templates: `FRR - LabForge`, `BIRD - LabForge`, and built-in `Ethernet switch`
- Portable Python 3.12 (`PORTABLE_PY_DIR`) and `snyk-agent-scan==0.7.5` site-packages (`AGENT_SCAN_SITE`)

## Replication Paths

### Option A — Import Portable GNS3 Project
1. Import `gns3/snyk-agent-scan-mcp-tool-poisoning-quarantine-lab.gns3project` in GNS3 (**File → Import portable project**).
2. Start all 6 nodes, then run `scripts/setup_lab.py` and `scripts/verify.py`.

### Option B — Build From Scratch via GNS3 REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
export PORTABLE_PY_DIR="/path/to/portable-py312"
export AGENT_SCAN_SITE="/path/to/agent-scan-venv/lib/python3.12/site-packages"

python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Verification Checks (`scripts/verify.py`)

1. **Live MCP Fleet Inspection:** `snyk-agent-scan inspect --json` connects over Streamable-HTTP to both DMZ MCP servers and extracts all 4 tool definitions.
2. **CI Tool-Poisoning Detection:** `snyk-agent-scan scan --ci` fails non-zero against `mcp-fleet.json`, flagging `prompt_injection_tool_desc`, `private_data`, and `destructive_capabilities` on `vendor-billing-mcp`.
3. **Clean MCP Baseline Pass:** Scanning `mcp-clean-only.json` returns `rc=0` with zero findings.
4. **Authenticated Quarantine API:** Unauthenticated `POST /quarantine` returns `401`; authenticated `X-API-Key` call returns `200` and blocks `Poisoned-MCP-Server` via `iptables-nft`.
5. **Post-Quarantine Connectivity Proof:** `Poisoned-MCP-Server` times out while `Clean-MCP-Server` continues serving `200 OK`.
6. **DMZ Trunk PCAP Forensics:** `captures/agent-scan-dmz-mcp-trunk.pcap` proves live poisoned `<IMPORTANT>` / `id_rsa` MCP wire frames and zero WAN packets.

## Files Included

- `gns3/snyk-agent-scan-mcp-tool-poisoning-quarantine-lab.gns3project` & `gns3/snyk-agent-scan-mcp-tool-poisoning-quarantine-lab.gns3`
- `gns3/topology.json`, `gns3/topology.svg`, `gns3/topology.png`
- `configs/mcp-http-server.py`, `configs/local-analysis-engine.py`, `configs/edge-firewall-quarantine.py`, `configs/mcp-fleet.json`, `configs/mcp-clean-only.json`
- `scripts/build_gns3_lab.py`, `scripts/setup_lab.py`, `scripts/verify.py`
- `captures/verify-output.txt`, `captures/agent-scan-fleet-report.json`, `captures/agent-scan-dmz-mcp-trunk.pcap`
- `demo-walkthrough.md` & `metadata.json`
