# Cloudprober v0.14.7 Multi-Zone Active Synthetic Network Monitoring in GNS3

Watch the demo: https://www.youtube.com/watch?v=P9T5HB511dw

## Overview

GNS3 Live Masterclass #87 — Cloudprober Active Monitoring

Hands-on GNS3 live lab walkthrough covering Network Monitoring with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/cloudprober/cloudprober
Full Networking, Routing, Automation & Security Courses on Udemy: https://www.udemy.com/user/ccai/
Engineering Guides & Career Mentorship: https://www.techtohire.com/about

Chapters:
00:00 Intro: Cloudprober v0.14.7 Multi-Zone Active Network Monitoring Masterclass
02:37 3-Zone Active Monitoring Architecture (Cloudprober → Edge-FRR-FW → App-Switch → App-A & App-B)
04:22 Hop-by-Hop Walk #1: WAN-Scanner Blocked Cold & Healthy Multi-Probe Baseline Across Both Backends!
06:13 Hop-by-Hop Walk #2: Live App-Service-B Outage Detection, Zero Collateral Impact & Automated Recovery!
07:52 SRE Active Monitoring Principles: Blackbox vs. Whitebox Telemetry, Export Intervals & Probe Isolation
09:43 Config Deep Dive #1: Multi-Zone Firewall Segmentation (configs/edge-firewall.sh)
11:08 Config Deep Dive #2: Cloudprober Protobuf Configuration (configs/cloudprober.cfg)
12:28 Automated GNS3 Provisioning: 5-Node + App-Switch Build, Binary Install & Air-Gap Lockdown
13:47 Live Verification (Checks 1–3): WAN Blocked, 100% Healthy Baseline & Instant Live Outage Isolation!
15:04 Live Verification (Checks 4–5): Automated Service Recovery Tracking & Live /status Dashboard Proof!
16:19 Live Wire PCAP Proof (Check 6): 344 Routed Synthetic Probe Packets & Zero WAN Wire Leakage!
17:29 Production SRE Active Monitoring Blueprint, Replication Steps & Outro

Check out our full Udemy catalog at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about!

## Contents

- `README.md` — this file
- `demo-walkthrough.md` — step-by-step lab walkthrough
- `cloudprober-multi-zone-active-netmon-chapters.txt` — video chapter timestamps
- `cloudprober-multi-zone-active-netmon-youtube-description.txt` — the video's YouTube description text
- `scripts/` — `build_gns3_lab.py`, `setup_lab.py`, `verify.py`
- `configs/` — `app_health_server.py`, `cloudprober.cfg`, `edge-firewall.sh`
- `gns3/` — `cloudprober-multi-zone-active-netmon.gns3`, `cloudprober-multi-zone-active-netmon.gns3project`, `topology.json`, `topology.png`

These files accompany the video on the Network Technician channel.
