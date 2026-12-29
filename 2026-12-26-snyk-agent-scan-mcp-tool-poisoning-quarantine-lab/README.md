# snyk/agent-scan v0.7.5 Live MCP Tool-Poisoning Scanner & Air-Gapped Firewall Quarantine Lab

Watch the demo: https://www.youtube.com/watch?v=OSwrhGJOf94

## Overview

GNS3 Live Masterclass #161 — snyk/agent-scan v0.7.5 MCP Tool-Poisoning Defense

Hands-on GNS3 live lab walkthrough covering AI Defensive Security with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/snyk/agent-scan
Full Networking, Routing, Automation & Security Courses on Udemy: https://www.udemy.com/user/ccai/
Engineering Guides & Career Mentorship: https://www.techtohire.com/about

Chapters:
00:00 Intro: Catching Live MCP Tool Poisoning with snyk/agent-scan v0.7.5
02:27 6-Node Air-Gapped AI SecOps & DMZ MCP Fleet Topology
04:06 Hop-by-Hop Walk #1: Live MCP Tool Discovery & Air-Gapped Risk Scoring
05:37 Hop-by-Hop Walk #2: Authenticated Firewall Quarantine & Selective Isolation
07:08 Anatomy of MCP Tool Poisoning & Why Perimeter Scanning Matters
08:12 Deep Dive: Clean vs Poisoned Streamable-HTTP MCP Servers (configs/mcp-http-server.py)
09:23 Deep Dive: Air-Gapped v2026-07-10 Analysis Engine (configs/local-analysis-engine.py)
10:31 Deep Dive: Authenticated Edge-Firewall Quarantine API (configs/edge-firewall-quarantine.py)
11:28 Automated 6-Node GNS3 Deployment & Portable Replication
12:28 Live Verification (Checks 1–3): Live MCP Discovery, Poisoned CI Fail & Clean Pass
13:35 Live Verification (Checks 4–6): Quarantine API, Isolation & 64.3 KB Wire PCAP
14:45 Knowledge Check Quiz: Test Your MCP Security & Containment Mastery (3 Questions)
17:38 Enterprise AI Perimeter Blueprint, Replication & Outro

Check out our full Udemy catalog at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about!

## Contents

- `README.md`
- `configs/edge-firewall-quarantine.py`
- `configs/local-analysis-engine.py`
- `configs/mcp-clean-only.json`
- `configs/mcp-fleet.json`
- `configs/mcp-http-server.py`
- `demo-walkthrough.md`
- `gns3/snyk-agent-scan-mcp-tool-poisoning-quarantine-lab.gns3`
- `gns3/snyk-agent-scan-mcp-tool-poisoning-quarantine-lab.gns3project`
- `gns3/topology.json`
- `gns3/topology.png`
- `gns3/topology.svg`
- `scripts/build_gns3_lab.py`
- `scripts/setup_lab.py`
- `scripts/verify.py`
- `snyk-agent-scan-mcp-tool-poisoning-quarantine-lab-chapters.txt`
- `snyk-agent-scan-mcp-tool-poisoning-quarantine-lab-youtube-description.txt`

These files accompany the video on the Network Technician channel.
