# Zeek 8.0.12 + RITA v5.1.2 Statistical C2 Beaconing Detection & MikroTik CHR 7.25.1 Containment Lab

Watch the demo: https://www.youtube.com/watch?v=NMdTEpuIzI0

## Overview

Security Operations — Zeek 8.0.12 + RITA v5.1.2 Statistical Beaconing & MikroTik Containment

Hands-on GNS3 live lab walkthrough covering Security Operations (SOC) with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/activecm/rita
Full Networking, Routing, Automation & Security Courses on Udemy: https://www.udemy.com/user/ccai/
Consulting Services (Need help? Send a request and we'll get back to you ASAP): https://techtohire.com
Engineering Guides & About: https://www.techtohire.com/about

Chapters:
00:00 Introduction & No-LLM Statistical Methods Framing
02:39 Core Concepts & SOC Threat-Hunting Flowchart
06:36 9-Node GNS3 Topology & Passive SPAN Architecture
07:52 Packet Walk 1 — Passive SPAN & TLSv1.3 Capture
09:31 Packet Walk 2 — Poller Baselining & Surgical Containment
10:40 Config Files & Syntax Walkthrough
13:03 Live Lab Baseline — Tool Versions & Passive Zeek Capture
16:14 Live RITA v5.1.2 Scoring & Poller Baselining
19:41 Live MikroTik Containment, Troubleshooting & Rollback
22:17 Light-Theme Zeek + RITA Hunt Portal Verification
24:34 Knowledge Check Quiz (5 Questions)
27:54 Summary & Next Steps

Check out our Udemy classes at https://www.udemy.com/user/ccai/ — and at https://techtohire.com we offer consulting services; please send a request if you need help and we will get back to you as soon as possible!

## Contents

- configs/clickhouse-users.xml
- configs/docker-compose.rita.yml
- configs/http_extensions_list.csv
- configs/mikrotik-edge-gw.rsc
- configs/rita-config-baselined.hjson
- configs/rita-config.hjson
- configs/rita.env
- configs/tap-bridge-span.sh
- configs/tls_servers.py
- configs/traffic_sim.py
- demo-walkthrough.md
- gns3/topology.json
- gns3/topology.png
- gns3/zeek-rita-c2-beaconing-detection-egress-containment-lab.gns3project
- scripts/build_gns3_lab.py
- scripts/run_demo_steps.sh
- scripts/setup_lab.sh
- scripts/verify.py
- scripts/zeek_rita_portal.py
- zeek-rita-c2-beaconing-detection-egress-containment-lab-chapters.txt
- zeek-rita-c2-beaconing-detection-egress-containment-lab-youtube-description.txt

These files accompany the video on the Network Technician channel.
