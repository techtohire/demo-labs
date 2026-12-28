# ProjectDiscovery naabu v2.8.0 Routed Perimeter Firewall & Shadow-Port Exposure Audit

Watch the demo: https://www.youtube.com/watch?v=f66LyPMSuco

## Overview

GNS3 Live Masterclass #31 — ProjectDiscovery naabu v2.8.0 Perimeter Audit

Hands-on GNS3 live lab walkthrough covering Open-Source Security Tools with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/projectdiscovery/naabu
Full Networking, Routing, Automation & Security Courses on Udemy: https://www.udemy.com/user/ccai/
Engineering Guides & Career Mentorship: https://www.techtohire.com/about

Chapters:
00:00 Intro: ProjectDiscovery naabu v2.8.0 Perimeter Port Exposure Audit & Grafana Masterclass
02:30 Core Concepts & Jargon Demystified: TCP SYN Scan, Half-Open Handshake, Open vs Filtered, Rate Limit & libpcap
04:45 3-Zone Live-NAT Perimeter Topology (Sec-Auditor → Edge-FRR-FW → DMZ-Web-App & Internal-DB)
06:05 Hop-by-Hop Walk #1: Phase 1 Permissive Firewall Exposes 6/6 Ports (Shadow DMZ & Internal-DB!)
07:26 Hop-by-Hop Walk #2: Phase 2 Hardened Default-DROP iptables-nft Cuts Exposure 6 → 2 Ports!
08:43 Config Files Line-by-Line Walkthrough: fw_policy.sh, service_sim.py, targets.txt & prometheus.yml!
13:14 Live GNS3 Device: Real Internet Install of ProjectDiscovery naabu v2.8.0 (musl) on Sec-Auditor
16:07 Live GNS3 Device: Real Internet Install of Supporting Prometheus v3.2.1 & Grafana OSS v11.5.2
19:40 Live GNS3 Audit: Phase 1 Permissive Sweep Exposes All 6 Open Ports Across DMZ & Internal-DB!
21:29 Live GNS3 Hardening: Phase 2 iptables-nft Cutover Eliminates All 4 Shadow/DB Violations (6 → 2)!
23:21 Real Chrome Web GUI: Prometheus Target Health & Grafana Live 4 → 0 Firewall Hardening Curve!
24:30 Knowledge Check Quiz: Test Your naabu, iptables-nft & Perimeter Hardening Mastery!
26:20 Enterprise Continuous Perimeter Audit Blueprint, Replication Kit & Udemy/TechToHire Resources

Check out our full Udemy catalog at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about!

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
