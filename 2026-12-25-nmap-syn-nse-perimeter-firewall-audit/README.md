# Nmap SYN, Service-Version (-sV) & NSE Perimeter Firewall Audit Lab

Watch the demo: https://www.youtube.com/watch?v=wATwzfKloV0

## Overview

GNS3 Live Masterclass #47 — Nmap SYN, Service-Version & NSE Perimeter Audit

Hands-on GNS3 live lab walkthrough covering Open-Source Security Tools with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/nmap/nmap
Full Networking, Routing, Automation & Security Courses on Udemy: https://www.udemy.com/user/ccai/
Engineering Guides & Career Mentorship: https://www.techtohire.com/about

Chapters:
00:00 Intro: Nmap SYN, Service-Version (-sV) & NSE Perimeter Firewall Audit + Grafana Masterclass
02:24 Core Concepts & Jargon Demystified: TCP SYN, Filtered vs Closed, -sV, NSE, RFC 1918 & Conntrack!
05:36 3-Zone Live-NAT Audit Topology (Recon-Nmap → Edge-FRR-FW → DMZ-Services & Internal-Core)
07:00 Hop-by-Hop Walk #1: Internal-Core Filtered & Phase 1 Over-Permissive DMZ Discovery (4/4 Open!)
08:26 Hop-by-Hop Walk #2: Phase 2 Hardened Firewall — Attack Surface Cut 4 → 1 ([8080] Open Only!)
09:41 Config Files Line-by-Line Walkthrough: DMZ Services, Edge-FRR-FW Phase 1→2, Nmap Flags & prometheus.yml!
13:19 Live GNS3 Device: Real Internet Install of Nmap & NSE Scripts on Recon-Nmap
15:10 Live GNS3 Device: Real Internet Install of Supporting Prometheus v3.2.1 & Grafana OSS v11.5.2
18:05 Live GNS3 Audit: Phase 1 Core :5432 Filtered & Nmap -sS -sV NSE Catches All 4 DMZ Services!
20:09 Live GNS3 Hardening: Phase 2 Edge-FRR-FW Cutover Reduces Exposure 4 → 1 (:8080 Only!)
21:49 Real Chrome Web GUI: Prometheus Target Health & Grafana Live 4 → 1 Firewall Hardening Curve!
22:56 Knowledge Check Quiz: Test Your Nmap Flags, Open vs Filtered & Firewall Audit Mastery!
24:43 Enterprise Attack-Surface Blueprint, Replication Kit & Udemy/TechToHire Resources

Check out our full Udemy catalog at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about!

## Contents

- `README.md`
- `configs/dmz_services.py`
- `demo-walkthrough.md`
- `gns3/nmap-syn-nse-perimeter-firewall-audit.gns3`
- `gns3/nmap-syn-nse-perimeter-firewall-audit.gns3project`
- `gns3/topology.json`
- `gns3/topology.png`
- `gns3/topology.svg`
- `nmap-syn-nse-perimeter-firewall-audit-chapters.txt`
- `nmap-syn-nse-perimeter-firewall-audit-youtube-description.txt`
- `scripts/build_gns3_lab.py`
- `scripts/setup_lab.py`
- `scripts/verify.py`

These files accompany the video on the Network Technician channel.
