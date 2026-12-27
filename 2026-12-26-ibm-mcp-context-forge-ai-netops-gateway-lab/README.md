# Enterprise AI NetOps MCP Gateway & Virtual REST-to-MCP Proxy with `IBM/mcp-context-forge`

- **Category:** AI Network Automation
- **Upstream Project:** [`IBM/mcp-context-forge`](https://github.com/IBM/mcp-context-forge) (`v1.1.4`, **5,078★**) — Open-source AI Gateway, registry, and proxy sitting in front of MCP, A2A, and REST/gRPC APIs
- **GNS3 Project Name:** `ag-demo-ibm-mcp-context-forge-ai-netops-gateway-lab`

## Overview & Learning Objectives

Exposing internal router and firewall REST APIs directly to autonomous AI agents creates credential sprawl and unmonitored tool execution. **`IBM/mcp-context-forge`** virtualizes internal REST endpoints into centrally governed **Model Context Protocol (MCP)** tools behind fail-closed JWT authentication and live administrative tool toggles.

In this 4-node mandatory hairpin GNS3 AI Network Automation lab, you will:
1. Enforce Layer-3 hairpin isolation on `Edge-Firewall-FRR` (`iptables-nft`) so `AI-NetOps-Client` cannot reach `Core-BGP-REST-API` (`:8000`) directly.
2. Deploy real **`IBM/mcp-context-forge v1.1.4`** (`:4444`) with fail-closed JWT Bearer auth (`AUTH_REQUIRED=true`, `MCP_REQUIRE_AUTH=true`), proving unauthenticated `/tools` and `/rpc` calls fail with `HTTP 401`.
3. Register a virtual REST-to-MCP tool (`core-bgp-status`) targeting `Core-BGP-REST-API` (`GET /bgp/summary`) and invoke it live over MCP JSON-RPC (`/rpc`).
4. Flip IBM MCP Context Forge's live tool-disable circuit breaker (`POST /tools/{id}/state?activate=false`) and prove via `Core-BGP-REST-API`'s ground-truth ledger (`executed_count == 1`, `src == 10.185.20.10`) that zero bypasses or post-disable calls ever touched the routing core.
5. Audit the live MCP DMZ PCAP showing routed MCP `:4444` and Core `:8000` traffic with zero WAN leakage.

---

## Topology & Addressing

![Topology](gns3/topology.png)

| Node | GNS3 Template | Role | Interface(s) |
| --- | --- | --- | --- |
| `AI-NetOps-Client` | `FRR - LabForge` | AI Agent calling MCP `/rpc` with JWT (blocked from Core `:8000`) | `eth0: 10.185.10.10/24` (gw `10.185.10.1`) |
| `Edge-Firewall-FRR` | `FRR - LabForge` | Mandatory Hairpin FW (`iptables-nft` DROP `.10.0/24 -> .30.0/24`) | `eth0: .10.1`, `eth1: .20.1`, `eth2: .30.1` |
| `IBM-MCP-Context-Forge` | `BIRD - LabForge` | `IBM/mcp-context-forge v1.1.4` MCP Gateway (`:4444`) | `eth0: 10.185.20.10/24` (gw `10.185.20.1`) |
| `Core-BGP-REST-API` | `FRR - LabForge` | Protected Core BGP REST API (`:8000`, `executed_count=1`) | `eth0: 10.185.30.10/24` (gw `10.185.30.1`) |

---

## Replication Paths

### Option A — Import Portable GNS3 Project
Import `gns3/ibm-mcp-context-forge-ai-netops-gateway-lab.gns3project`, start all 4 nodes, and run `setup_lab.py` + `verify.py`.

### Option B — Build Fresh via GNS3 REST API
```bash
export GNS3_SERVER=http://127.0.0.1:3080
export PORTABLE_PY_DIR=/path/to/py312
export MCPGW_SITE_PACKAGES=/path/to/ibm-mcpgw/site-packages

python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

---

## Key Files

- [`gns3/topology.json`](gns3/topology.json), [`gns3/topology.svg`](gns3/topology.svg), [`gns3/topology.png`](gns3/topology.png)
- [`gns3/ibm-mcp-context-forge-ai-netops-gateway-lab.gns3project`](gns3/ibm-mcp-context-forge-ai-netops-gateway-lab.gns3project) & [`gns3/ibm-mcp-context-forge-ai-netops-gateway-lab.gns3`](gns3/ibm-mcp-context-forge-ai-netops-gateway-lab.gns3)
- [`configs/mcpgateway.env`](configs/mcpgateway.env)
- [`scripts/build_gns3_lab.py`](scripts/build_gns3_lab.py), [`scripts/setup_lab.py`](scripts/setup_lab.py), [`scripts/verify.py`](scripts/verify.py)
- [`captures/verify-output.txt`](captures/verify-output.txt), [`captures/ibm-mcpgw-proof.json`](captures/ibm-mcpgw-proof.json), [`captures/ibm-mcpgw-dmz.pcap`](captures/ibm-mcpgw-dmz.pcap)

---

## Cleanup

Stop all nodes and close `ag-demo-ibm-mcp-context-forge-ai-netops-gateway-lab` in GNS3 when finished.
