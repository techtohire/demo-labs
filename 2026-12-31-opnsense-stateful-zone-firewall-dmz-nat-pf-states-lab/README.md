# OPNsense 26.7 Three-Zone Stateful Firewall (WAN/DMZ/LAN), DNAT & Reverse-Shell Egress Containment Lab

Watch the demo: https://www.youtube.com/watch?v=M_elHI5Ozt4

## Overview

Network Security — OPNsense 26.7 3-Zone Stateful Firewall, DNAT & DMZ Egress Containment

Hands-on GNS3 live lab walkthrough covering Network Security with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/opnsense/core
Full Networking, Routing, Automation & Security Courses on Udemy: https://www.udemy.com/user/ccai/
Consulting Services (Need help? Send a request and we'll get back to you ASAP): https://techtohire.com
Engineering Guides & About: https://www.techtohire.com/about

Chapters:
00:00 Introduction & 5-Question Framing
02:23 Core Concepts & Jargon Demystified
05:11 Lab Architecture & Locked Single WAN Path
06:48 Packet Walk #1 — WAN DNAT & Stateful Return
08:45 Packet Walk #2 — DMZ Containment Blocked
10:19 Config Files & Syntax Walkthrough
12:39 Live Lab Step 1 — Identity & Unprotected Baseline
14:33 Live Lab Step 2 — Enforce Policy & Three-Way Proof
18:21 Live Lab Step 3 — pflog0 Troubleshooting & Rollback
21:04 Native Light-Theme OPNsense 26.7 Web UI
23:07 Knowledge Check Quiz (5 Questions)
26:50 Summary, Lab Files & Next Steps

## Contents

- configs/opnsense-3zone-policy.json
- configs/opnsense-interfaces-snippet.xml
- demo-walkthrough.md
- gns3/opnsense-stateful-zone-firewall-dmz-nat-pf-states-lab.gns3project
- gns3/topology.json
- gns3/topology.svg
- opnsense-stateful-zone-firewall-dmz-nat-pf-states-lab-chapters.txt
- opnsense-stateful-zone-firewall-dmz-nat-pf-states-lab-youtube-description.txt
- scripts/apply_opnsense_policy.py
- scripts/build_gns3_lab.py
- scripts/run_demo_steps.sh
- scripts/setup_lab.py
- scripts/verify.py

These files accompany the video on the Network Technician channel.
