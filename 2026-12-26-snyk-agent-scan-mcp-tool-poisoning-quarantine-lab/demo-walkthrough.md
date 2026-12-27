# Recording Walkthrough — snyk/agent-scan v0.7.5 Live MCP Tool-Poisoning Scanner & Firewall Quarantine Lab

## Intro & Viewer Reminder
- Welcome viewers to this hands-on AI Defensive Security GNS3 lab featuring **Snyk Agent Scan v0.7.5** catching live Model Context Protocol (MCP) Tool Poisoning and triggering automated firewall quarantine.
- Remind viewers to check out our networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Chapter 1: Threat Model — MCP Tool Poisoning Over the Network
- Walk through `gns3/topology.png`: show the 6-node topology separating the AI SecOps scanner, air-gapped analysis engine, Edge-Firewall, and DMZ MCP Server fleet (`Clean-MCP-Server` vs `Poisoned-MCP-Server`).
- Inspect `configs/mcp-http-server.py` and show how a benign-looking `get_invoice` tool hides `<IMPORTANT>` prompt-injection directives targeting `~/.ssh/id_rsa`.

## Chapter 2: Live Inspection & Air-Gapped CI Risk Scoring
- Run `scripts/build_gns3_lab.py` and `scripts/setup_lab.py`.
- Show `snyk-agent-scan inspect --json` negotiating Streamable-HTTP MCP sessions (`initialize` → `tools/list`) across `Edge-Firewall`.
- Run `snyk-agent-scan scan --ci` pointed at `Local-Analysis-Engine` (`v2026-07-10` contract): highlight the non-zero CI failure and JSON risk scores (`prompt_injection_tool_desc`, `private_data`, `destructive_capabilities`), contrasted with `Clean-MCP-Server` passing with `rc=0`.

## Chapter 3: Authenticated Firewall Quarantine & Wire PCAP Proof
- Demonstrate `Edge-Firewall` Quarantine API (`401` unauthenticated vs `200` with `X-API-Key`), isolating `Poisoned-MCP-Server` via `iptables-nft`.
- Verify `Clean-MCP-Server` remains healthy (`200 OK`) while `Poisoned-MCP-Server` is dropped cold, then inspect `captures/verify-output.txt` (`6/6 CHECKS PASSED`) and `captures/agent-scan-dmz-mcp-trunk.pcap`.

## Outro & Viewer Reminder
- Summarize AI-agent perimeter defense takeaways and remind viewers to check out Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
