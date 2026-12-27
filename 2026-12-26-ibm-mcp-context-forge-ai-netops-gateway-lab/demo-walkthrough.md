# Recording Walkthrough — IBM/mcp-context-forge v1.1.4 Enterprise AI NetOps MCP Gateway

## Intro CTA
Welcome to Network Technician! In this hands-on GNS3 AI Network Automation lab, we deploy **IBM/mcp-context-forge v1.1.4** (**5,078+ stars**), an enterprise Model Context Protocol gateway and virtual REST-to-MCP proxy, behind a mandatory hairpin firewall to govern AI agent access to core BGP router telemetry with fail-closed JWT auth and live tool kill-switching. Before we begin, check out our full networking, cloud, and cybersecurity courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Step-by-Step Demo Flow
1. **Architecture Walkthrough (`gns3/topology.png`):** Show how `Edge-Firewall-FRR` blocks direct AI-to-Core traffic, forcing every AI tool call through `IBM-MCP-Context-Forge` (`:4444`).
2. **Build & Provision:** Run `python3 scripts/build_gns3_lab.py` and `PORTABLE_PY_DIR=... MCPGW_SITE_PACKAGES=... python3 scripts/setup_lab.py`.
3. **Live Verification (`python3 scripts/verify.py`):**
   - **Check 1:** Prove `Edge-Firewall-FRR` DROPS direct `AI-NetOps-Client -> Core-BGP-REST-API (:8000)`.
   - **Check 2:** Verify fail-closed JWT auth (`401` on unauthenticated `/tools` & `/rpc` -> `200` with signed JWT).
   - **Check 3:** Register virtual REST-to-MCP tool `core-bgp-status` pointing to `Core-BGP-REST-API`.
   - **Check 4:** Invoke `core-bgp-status` over MCP JSON-RPC `/rpc` and receive live `Core-BGP-R1` Established peer telemetry.
   - **Check 5:** Disable `core-bgp-status` live via `/tools/{id}/state?activate=false` and verify via `Core-BGP-REST-API` ground-truth ledger (`executed_count == 1`, `src=10.185.20.10`).
   - **Check 6:** Audit `captures/ibm-mcpgw-dmz.pcap` proving routed MCP `:4444` and Core `:8000` traffic with zero WAN leakage.

## Outro CTA
Thanks for watching Network Technician! Download the portable GNS3 project, IBM MCP Context Forge config, and verification suite from the demo folder, and check out our Udemy courses at https://www.udemy.com/user/ccai/ and engineering resources at https://www.techtohire.com/about.
