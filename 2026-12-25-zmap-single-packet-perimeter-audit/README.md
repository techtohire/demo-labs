# ZMap Single-Packet Subnet Perimeter Audit & Firewall Hardening Lab

Watch the demo: https://www.youtube.com/watch?v=5VJa0OyIWao

## Overview

ZMap Single-Packet Subnet Perimeter Audit & Live Prometheus/Grafana Masterclass (Real-Screen GNS3 Lab #55!)

Build and verify a real 3-zone multi-IP DMZ perimeter audit lab in GNS3 featuring zmap/zmap (6,551★), Prometheus v3.2.1, and Grafana OSS v11.5.2! Watch live un-doctored GNS3 device consoles (one command per line with full flag explanations and pager-controlled output) and real Google Chrome Web GUIs as we:
- Install ZMap, our custom Prometheus exporter (:9155), Prometheus v3.2.1 (:9090), and Grafana OSS v11.5.2 (:3000) live from the internet over OOB-NAT
- Prove Edge-FRR-FW drops ZMap sweeps toward segmented Internal-Core (:6379)
- Catch 3 shadow Redis DMZ endpoints (.10, .11, .12) in a single Phase 1 ZMap sweep
- Deploy Phase 2 firewall hardening cutting Redis exposure 3 → 0 while keeping all 3 public :8080 web servers HTTP 200 OK
- Visualize the live 3 → 0 remediation step-drop in real Google Chrome Prometheus & Grafana Web GUIs
- Test your mastery with a 3-question end-of-video Knowledge Check Quiz!

Enroll in Full Hands-On Networking & Security Courses:
- Udemy Courses: https://www.udemy.com/user/ccai/
- Engineering Guides & Resources: https://www.techtohire.com/about
• Consulting Services (Need help? Send a request and we'll get back to you ASAP): https://techtohire.com

Upstream Open-Source Projects:
- zmap/zmap: https://github.com/zmap/zmap
- Prometheus: https://github.com/prometheus/prometheus
- Grafana OSS: https://github.com/grafana/grafana

Chapters:
00:00 Intro: ZMap Single-Packet Subnet Perimeter Audit & Live Prometheus/Grafana Masterclass
02:48 Core Concepts & Jargon Demystified: Cyclic Group Probing, SYN Cookie, CIDR, Zero-State & Prometheus TSDB!
05:26 3-Zone Multi-IP DMZ Topology (Recon-ZMap → Edge-FRR-FW → DMZ-Subnet-Fleet & Internal-Core)
06:59 Hop-by-Hop Walk #1: Internal-Core Dropped & Phase-1 ZMap Catches All 3 Shadow Redis DMZ Hosts
08:35 Hop-by-Hop Walk #2: Phase-2 Hardening (Redis 3 → 0) & Public Web :8080 Continuity (3/3 Online)
09:54 Config Files Line-by-Line Walkthrough: Multi-IP DMZ Fleet, Edge Firewall Cutover, ZMap Flags & prometheus.yml!
13:06 Live GNS3 Screen: Internet Uplink Verification & Upstream ZMap Installation on Recon-ZMap
15:06 Live GNS3 Screen: Live Install of ZMap Exporter (:9155), Prometheus v3.2.1 & Grafana OSS v11.5.2
17:56 Live GNS3 Screen: Phase-1 ZMap Audit — Core :6379 Dropped & 3 Shadow Redis DMZ Hosts Caught!
20:18 Live GNS3 Screen: Phase-2 Firewall Hardening — Shadow Redis Cut 3 → 0 & Web :8080 Continuity
22:12 Live Google Chrome Web GUI: Prometheus Targets (:9090) & Grafana Remediation Dashboard (:3000)
23:36 Knowledge Check Quiz: Test Your ZMap & Perimeter Hardening Mastery!
26:52 Outro: Enterprise Continuous Audit Pipeline & Next Steps

## Contents

- `README.md`
- `configs/dmz_subnet_fleet.py`
- `demo-walkthrough.md`
- `gns3/topology.json`
- `gns3/topology.png`
- `gns3/topology.svg`
- `gns3/zmap-single-packet-perimeter-audit.gns3`
- `gns3/zmap-single-packet-perimeter-audit.gns3project`
- `scripts/build_gns3_lab.py`
- `scripts/setup_lab.py`
- `scripts/verify.py`
- `zmap-single-packet-perimeter-audit-chapters.txt`
- `zmap-single-packet-perimeter-audit-youtube-description.txt`

These files accompany the video on the Network Technician channel.
