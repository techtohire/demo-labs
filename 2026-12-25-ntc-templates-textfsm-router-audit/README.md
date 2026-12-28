# NTC-Templates v9.4.1 TextFSM Structured Multi-Vendor Router Audit Lab

Watch the demo: https://www.youtube.com/watch?v=YfJwupqxYLY

## Overview

GNS3 Live Masterclass #74 — NTC-Templates TextFSM Telemetry & Grafana

Hands-on GNS3 live lab walkthrough covering Network Automation with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/networktocode/ntc-templates
Full Networking, Routing, Automation & Security Courses on Udemy: https://www.udemy.com/user/ccai/
Consulting Services (Need help? Send a request and we'll get back to you ASAP): https://techtohire.com
Engineering Guides & About: https://www.techtohire.com/about

Chapters:
00:00 Intro: NTC-Templates TextFSM Multi-Vendor Router Audit & Live Grafana Masterclass
02:21 Core Concepts & Jargon Demystified: TextFSM, NTC-Templates, Structured JSON, BGP State, RejectPolicy & TSDB!
05:02 3-Zone Management Architecture (NetAuto-Parser → Mgmt-FRR-FW → Core-Router & Blocked Corp-User)
06:10 Hop-by-Hop Walk #1: SSH Lockdown, Pinned Ed25519 Collection & Multi-Fault TextFSM Drift Catch!
07:29 Hop-by-Hop Walk #2: Clean Router Recovery (0 Drift, 42 BGP Prefixes) & Live Grafana Crossover!
08:38 Config Files & Syntax Walkthrough: Mgmt-FRR-FW, parse_and_audit.py, TextFSM Exporter & Prometheus!
11:53 Live Terminal #1: Real Internet Install of NTC-Templates, Paramiko & Ed25519 Host-Key Pinning!
13:57 Live Terminal #2: Supporting Stack — TextFSM Exporter (:9174), Prometheus v3.2.1 & Grafana OSS!
16:39 Live Terminal #3: Phase 1 — TextFSM Catches Gi0/1 Admin Down & BGP Idle + RejectPolicy Proof!
18:14 Live Terminal #4: Phase 2 — Router Recovery Confirmed (0 Drift, 42 BGP Prefixes & Linux Routes)!
19:31 Live Light-Theme Google Chrome Web GUI Tour: Prometheus (:9090) & Grafana OSS (:3000)!
21:08 Knowledge Check Quiz: Test Your NTC-Templates, TextFSM & SSHv2 Pinning Mastery!
22:47 Enterprise Structured Telemetry Blueprint, Replication Kit & Udemy / TechToHire Resources

Check out our Udemy classes at https://www.udemy.com/user/ccai/ — and at https://techtohire.com we offer consulting services; please send a request if you need help and we will get back to you as soon as possible!

## Contents

- `README.md`
- `configs/mgmt-firewall.sh`
- `configs/parse_and_audit.py`
- `demo-walkthrough.md`
- `gns3/ntc-templates-textfsm-router-audit.gns3`
- `gns3/ntc-templates-textfsm-router-audit.gns3project`
- `gns3/topology.json`
- `gns3/topology.png`
- `ntc-templates-textfsm-router-audit-chapters.txt`
- `ntc-templates-textfsm-router-audit-youtube-description.txt`
- `scripts/build_gns3_lab.py`
- `scripts/setup_lab.py`
- `scripts/verify.py`

These files accompany the video on the Network Technician channel.
