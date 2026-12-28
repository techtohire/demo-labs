# Nmap SYN, Service-Version (-sV) & NSE Perimeter Firewall Audit Lab

Watch the demo: https://www.youtube.com/watch?v=zpA5ttb-Obw

## Overview

GNS3 Live Masterclass #47 — Nmap SYN, Service-Version & NSE Perimeter Audit

Hands-on GNS3 live lab walkthrough covering Open-Source Security Tools with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/nmap/nmap
Full Networking, Routing, Automation & Security Courses on Udemy: https://www.udemy.com/user/ccai/
Consulting Services (Need help? Send a request and we'll get back to you ASAP): https://techtohire.com
Engineering Guides & About: https://www.techtohire.com/about

Chapters:
00:00 Intro: Nmap SYN, Service-Version (-sV) & NSE Perimeter Firewall Audit + Grafana Masterclass
02:34 Core Concepts & Jargon Demystified: TCP SYN, Filtered vs Closed, -sV, NSE, RFC 1918 & Conntrack!
05:46 3-Zone Live-NAT Audit Topology (Recon-Nmap → Edge-FRR-FW → DMZ-Services & Internal-Core)
07:10 Hop-by-Hop Walk #1: Internal-Core Filtered & Phase 1 Over-Permissive DMZ Discovery (4/4 Open!)
08:36 Hop-by-Hop Walk #2: Phase 2 Hardened Firewall — Attack Surface Cut 4 → 1 ([8080] Open Only!)
09:52 Config Files Line-by-Line Walkthrough: DMZ Services, Edge-FRR-FW Phase 1→2, Nmap Flags & prometheus.yml!
13:28 Live GNS3 Device: Real Internet Install of Nmap & NSE Scripts on Recon-Nmap
15:19 Live GNS3 Device: Real Internet Install of Supporting Prometheus v3.2.1 & Grafana OSS v11.5.2
18:15 Live GNS3 Audit: Phase 1 Core :5432 Filtered & Nmap -sS -sV NSE Catches All 4 DMZ Services!
20:18 Live GNS3 Hardening: Phase 2 Edge-FRR-FW Cutover Reduces Exposure 4 → 1 (:8080 Only!)
21:59 Real Chrome Web GUI: Prometheus Target Health & Grafana Live 4 → 1 Firewall Hardening Curve!
23:06 Knowledge Check Quiz: Test Your Nmap Flags, Open vs Filtered & Firewall Audit Mastery!
24:52 Enterprise Attack-Surface Blueprint, Replication Kit & Udemy/TechToHire Resources

Check out our Udemy classes at https://www.udemy.com/user/ccai/ — and at https://techtohire.com we offer consulting services; please send a request if you need help and we will get back to you as soon as possible!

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
