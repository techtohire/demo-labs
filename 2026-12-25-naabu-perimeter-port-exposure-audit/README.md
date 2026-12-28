# ProjectDiscovery naabu v2.8.0 Routed Perimeter Firewall & Shadow-Port Exposure Audit

Watch the demo: https://www.youtube.com/watch?v=0xT9SHaNTew

## Overview

GNS3 Live Masterclass #31 — ProjectDiscovery naabu v2.8.0 Perimeter Audit

Hands-on GNS3 live lab walkthrough covering Open-Source Security Tools with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/projectdiscovery/naabu
Full Networking, Routing, Automation & Security Courses on Udemy: https://www.udemy.com/user/ccai/
Consulting Services (Need help? Send a request and we'll get back to you ASAP): https://techtohire.com
Engineering Guides & About: https://www.techtohire.com/about

Chapters:
00:00 Intro: ProjectDiscovery naabu v2.8.0 Perimeter Port Exposure Audit & Grafana Masterclass
02:41 Core Concepts & Jargon Demystified: TCP SYN Scan, Half-Open Handshake, Open vs Filtered, Rate Limit & libpcap
04:55 3-Zone Live-NAT Perimeter Topology (Sec-Auditor → Edge-FRR-FW → DMZ-Web-App & Internal-DB)
06:16 Hop-by-Hop Walk #1: Phase 1 Permissive Firewall Exposes 6/6 Ports (Shadow DMZ & Internal-DB!)
07:36 Hop-by-Hop Walk #2: Phase 2 Hardened Default-DROP iptables-nft Cuts Exposure 6 → 2 Ports!
08:53 Config Files Line-by-Line Walkthrough: fw_policy.sh, service_sim.py, targets.txt & prometheus.yml!
13:30 Live GNS3 Device: Real Internet Install of ProjectDiscovery naabu v2.8.0 (musl) on Sec-Auditor
16:24 Live GNS3 Device: Real Internet Install of Supporting Prometheus v3.2.1 & Grafana OSS v11.5.2
19:56 Live GNS3 Audit: Phase 1 Permissive Sweep Exposes All 6 Open Ports Across DMZ & Internal-DB!
21:45 Live GNS3 Hardening: Phase 2 iptables-nft Cutover Eliminates All 4 Shadow/DB Violations (6 → 2)!
23:37 Real Chrome Web GUI: Prometheus Target Health & Grafana Live 4 → 0 Firewall Hardening Curve!
24:47 Knowledge Check Quiz: Test Your naabu, iptables-nft & Perimeter Hardening Mastery!
26:36 Enterprise Continuous Perimeter Audit Blueprint, Replication Kit & Udemy/TechToHire Resources

Check out our Udemy classes at https://www.udemy.com/user/ccai/ — and at https://techtohire.com we offer consulting services; please send a request if you need help and we will get back to you as soon as possible!

## Contents

- `README.md`
- `configs/fw_policy.sh`
- `configs/service_sim.py`
- `demo-walkthrough.md`
- `gns3/naabu-perimeter-port-exposure-audit.gns3`
- `gns3/naabu-perimeter-port-exposure-audit.gns3project`
- `gns3/topology.json`
- `gns3/topology.png`
- `gns3/topology.svg`
- `naabu-perimeter-port-exposure-audit-chapters.txt`
- `naabu-perimeter-port-exposure-audit-youtube-description.txt`
- `scripts/build_gns3_lab.py`
- `scripts/setup_lab.py`
- `scripts/verify.py`

These files accompany the video on the Network Technician channel.
