# Grafana Loki v3.7.11 SecOps LogQL Threat-Hunting & Anti-Spoof Shield Lab

Watch the demo: https://www.youtube.com/watch?v=VlLbejgdA48

## Overview

Grafana Loki v3.7.11 SecOps LogQL Threat-Hunting & Anti-Spoof Shield + Live Grafana OSS (Real-Screen GNS3 Lab #68!)

Build and verify a real 3-zone SecOps log-aggregation & threat-hunting lab in GNS3 featuring grafana/loki v3.7.11 (25,000★), Prometheus v3.2.1, and Grafana OSS v11.5.2! Watch real un-doctored GNS3 device consoles (one command per line with full flag explanations and pager-controlled output) and real Google Chrome Web GUIs as we:
- Install Grafana Loki v3.7.11, Prometheus v3.2.1 (scraping Loki /metrics), and Grafana OSS v11.5.2 (native Loki datasource) live over OOB-NAT
- Prove Edge-FRR-FW blocks external WAN-Spoofer log-poisoning POSTs to TCP/3100 cold (curl exit 28; 0 wan-forged streams!)
- Push 6 structured SecOps events from Prod-App (HTTP 204) and execute surgical LogQL threat hunts isolating 2 exact critical PRIV_ESC alerts with 0 noise
- Tour real Google Chrome Prometheus Targets & Grafana OSS native LogQL Threat-Hunting dashboard
- Test your mastery with a 3-question end-of-video Knowledge Check Quiz!

Enroll in Full Hands-On Networking & Security Courses:
- Udemy Courses: https://www.udemy.com/user/ccai/
- Engineering Guides & Resources: https://www.techtohire.com/about

Upstream Open-Source Projects:
- grafana/loki: https://github.com/grafana/loki
- Prometheus: https://github.com/prometheus/prometheus
- Grafana OSS: https://github.com/grafana/grafana

Chapters:
00:00 Intro: Grafana Loki v3.7.11 SecOps LogQL Threat-Hunting & Anti-Spoof Shield Masterclass
02:19 Core Concepts & Jargon Demystified: Loki Indexing, Labels vs Content, LogQL, MITRE T1110 & Grafana!
04:52 3-Zone Anti-Spoof Topology (Prod-App → Edge-FRR-FW → Loki-SecOps-Hub & WAN-Spoofer)
06:03 Hop-by-Hop Walk #1: WAN-Spoofer Forged Log Poisoning Dropped Cold at Edge-FRR-FW
07:06 Hop-by-Hop Walk #2: Authorized SecOps Push (HTTP 204) & Surgical LogQL PRIV_ESC Threat Hunt
08:13 Config Files Line-by-Line Walkthrough: loki-config.yaml, edge-firewall.sh, push_and_hunt.py & prometheus.yml!
11:52 Live GNS3 Screen: Upstream Grafana Loki v3.7.11 Installation & TSDB Startup on Loki-SecOps-Hub
14:45 Live GNS3 Screen: Live Install of Prometheus v3.2.1 & Grafana OSS v11.5.2 on Loki-SecOps-Hub
17:08 Live GNS3 Screen: Phase-1 Anti-Spoof Proof — WAN-Spoofer Log Injection Dropped by Edge-FRR-FW
18:29 Live GNS3 Screen: Phase-2 Authorized SecOps Push (HTTP 204) & Surgical LogQL PRIV_ESC Hunt
20:07 Live Google Chrome Web GUI: Prometheus Targets (:9090) & Grafana Native Loki Dashboard (:3000)
21:31 Knowledge Check Quiz: Test Your Grafana Loki & LogQL SecOps Mastery!
23:57 Outro: Production SecOps Log Pipeline Blueprint & Next Steps

## Contents

- `README.md`
- `configs/edge-firewall.sh`
- `configs/loki-config.yaml`
- `configs/push_and_hunt.py`
- `demo-walkthrough.md`
- `gns3/loki-secops-logql-threat-hunting-shield.gns3`
- `gns3/loki-secops-logql-threat-hunting-shield.gns3project`
- `gns3/topology.json`
- `gns3/topology.png`
- `loki-secops-logql-threat-hunting-shield-chapters.txt`
- `loki-secops-logql-threat-hunting-shield-youtube-description.txt`
- `scripts/build_gns3_lab.py`
- `scripts/setup_lab.py`
- `scripts/verify.py`

These files accompany the video on the Network Technician channel.
