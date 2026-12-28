# Masscan High-Speed Stateless SYN Perimeter Audit & Firewall Hardening Lab

Watch the demo: https://www.youtube.com/watch?v=FijCT2Xsq90

## Overview

GNS3 Live Masterclass #52 — Masscan Stateless SYN Perimeter Audit & Hardening

Hands-on GNS3 live lab walkthrough covering Open-Source Security Tools with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/robertdavidgraham/masscan
Full Networking, Routing, Automation & Security Courses on Udemy: https://www.udemy.com/user/ccai/
Engineering Guides & Career Mentorship: https://www.techtohire.com/about

Chapters:
00:00 Intro: Masscan High-Speed Stateless SYN Perimeter Audit & Grafana Masterclass
02:31 Core Concepts & Jargon Demystified: Stateless SYN, Raw Sockets, Router MAC, Rate Limiting, DMZ & TSDB!
05:34 3-Zone Live-NAT Topology (Recon-Masscan → Edge-FRR-FW → DMZ-Fleet & Internal-Vault)
06:53 Hop-by-Hop Walk #1: Vault :8200 Blocked & Phase-1 Masscan Drift Audit (5 Exposed DMZ Ports!)
08:23 Hop-by-Hop Walk #2: Phase-2 Hardening (:80 & :443 Only) & Continuity Verification
09:41 Config Files Line-by-Line Walkthrough: DMZ Listeners, Edge Firewall Phase 1→2, Masscan Flags & prometheus.yml!
13:01 Live GNS3 Device: Real Internet Install of Masscan & libpcap on Recon-Masscan
14:49 Live GNS3 Device: Real Internet Install of Supporting Prometheus v3.2.1 & Grafana OSS v11.5.2
17:42 Live GNS3 Sweep: Phase 1 Vault :8200 Dropped & Masscan Exposes 5 DMZ Ports in JSON!
19:20 Live GNS3 Hardening: Phase 2 Edge-FRR-FW Cutover Reduces Exposure 5 → 2 (:80 & :443 Only!)
20:38 Real Chrome Web GUI: Prometheus Target Health & Grafana Live 5 → 2 Exposure Cut Chart!
21:47 Knowledge Check Quiz: Test Your Masscan, Container libpcap & Perimeter Audit Mastery!
23:24 Enterprise EASM Blueprint, Replication Kit & Udemy/TechToHire Resources

Check out our full Udemy catalog at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about!

## Contents

- `README.md`
- `configs/dmz_multiport.py`
- `demo-walkthrough.md`
- `gns3/masscan-highspeed-syn-perimeter-audit.gns3`
- `gns3/masscan-highspeed-syn-perimeter-audit.gns3project`
- `gns3/project_state.json`
- `gns3/topology.json`
- `gns3/topology.png`
- `gns3/topology.svg`
- `masscan-highspeed-syn-perimeter-audit-chapters.txt`
- `masscan-highspeed-syn-perimeter-audit-youtube-description.txt`
- `scripts/build_gns3_lab.py`
- `scripts/setup_lab.py`
- `scripts/verify.py`

These files accompany the video on the Network Technician channel.
