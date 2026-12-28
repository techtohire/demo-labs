# Feroxbuster v2.14.0 Shadow API & Perimeter Lockout Audit Lab

Watch the demo: https://www.youtube.com/watch?v=nX2pZV6KPG0

## Overview

GNS3 Live Masterclass #67 — Feroxbuster Shadow API Perimeter Audit

Hands-on GNS3 live lab walkthrough covering Open-Source Security Tools with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/epi052/feroxbuster
Full Networking, Routing, Automation & Security Courses on Udemy: https://www.udemy.com/user/ccai/
Engineering Guides & Career Mentorship: https://www.techtohire.com/about

Chapters:
00:00 Intro: Feroxbuster v2.14.0 Shadow API & NGINX Perimeter Lockout Masterclass
02:21 Core Concepts & Jargon Demystified (Shadow API, HTTP 301 Recursion, Allowlist, NDJSON, Conntrack & PromQL)
06:00 3-Zone Perimeter Architecture (Sec-Scanner → Edge-FRR-FW → DMZ-API-Gateway & Isolated Internal-DB)
07:31 Hop-by-Hop Walk #1: Scope Containment & Phase 1 Recursive Shadow API Discovery (4/4 Found!)
09:10 Hop-by-Hop Walk #2: Phase 2 NGINX Allowlist Lockout & Zero-Shadow Re-Audit (4 → 0!)
10:36 Config Files Line-by-Line Walkthrough: edge-firewall.sh, NGINX Phase 1 vs Phase 2 & prometheus.yml!
14:18 Live GNS3 Terminal #1: Sec-Scanner Interfaces, Feroxbuster v2.14.0 & Monitoring Stack Verification
16:14 Live GNS3 Terminal #2: Edge-FRR-FW 3-Zone Scoped iptables-nft Firewall Walkthrough
17:51 Live GNS3 Terminal #3: Phase 1 Scope Check & Feroxbuster Recursive Shadow Discovery (4/4 Found!)
19:59 Live GNS3 Terminal #4: Phase 2 Hardened NGINX Allowlist & Zero-Shadow Re-Audit (4 → 0!)
21:51 Live Light-Theme Web GUI: Prometheus v3.2.1 Targets, PromQL & Grafana OSS v11.5.2 Crossover Dashboard
23:59 Knowledge Check Quiz: Test Your Shadow API, Recursion & Allowlist Mastery!
25:58 Enterprise Defense Blueprint, Full Lab Replication & Udemy Courses

Check out our full Udemy catalog at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about!

## Contents

- `README.md`
- `configs/edge-firewall.sh`
- `configs/nginx-phase1-exposed.conf`
- `configs/nginx-phase2-hardened.conf`
- `configs/wordlist.txt`
- `demo-walkthrough.md`
- `feroxbuster-shadow-api-perimeter-audit-chapters.txt`
- `feroxbuster-shadow-api-perimeter-audit-youtube-description.txt`
- `gns3/feroxbuster-shadow-api-perimeter-audit.gns3`
- `gns3/feroxbuster-shadow-api-perimeter-audit.gns3project`
- `gns3/topology.json`
- `gns3/topology.png`
- `scripts/build_gns3_lab.py`
- `scripts/setup_lab.py`
- `scripts/verify.py`

These files accompany the video on the Network Technician channel.
