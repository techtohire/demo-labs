# Grafana Loki v3.7.11 SecOps LogQL Ingestion & Automated Ruler Alerting Lab

Watch the demo: https://www.youtube.com/watch?v=bItnCpAOI1c

## Overview

Comprehensive hands-on Security Operations (SecOps) masterclass in GNS3 powered by Grafana Loki v3.7.11 (grafana/loki — 29,685+ stars) and Grafana OSS v11.5.2! Watch 100% real, un-doctored GNS3 device consoles and live Google Chrome browser sessions over a live GNS3 NAT internet uplink as we install both Loki and Grafana from scratch, connect Loki as a live Grafana data source, replay 25 credential-stuffing HTTP 401 failures + 10 SQL injection HTTP 403 probes across a 3-zone Core-FRR topology, explore parsed JSON logs in Grafana Explore, view live Threat Monitor dashboard panels, and watch BOTH MITRE-mapped alerts (AuthBruteForceSpike T1110 + SQLiProbeBurst T1190) fire live in RED inside Grafana Alerting!

What You Will Master & Replicate:
• 4-node 3-zone routed GNS3 SecOps lab with live OOB-NAT internet: SOC-Loki (Loki v3.7.11 + Grafana OSS v11.5.2) ↔ Core-FRR ↔ DMZ-App & WAN-Attacker
• Live internet installation of Grafana Loki v3.7.11 (with Alpine gcompat + WAL lab fix) AND Grafana OSS v11.5.2 (native Alpine musl)
• Real Grafana Web GUI walkthrough: Login, Add Loki Data Source (Save & Test), Grafana Explore (| json + LogQL metric graphs), Live SecOps Threat Dashboard & Firing Alert Rules UI
• Label-only low-cardinality indexing (job="dmz-api", env="prod", host="dmz-app") + query-time LogQL JSON parsing
• Declarative MITRE ATT&CK Ruler rules firing AuthBruteForceSpike (T1110) & SQLiProbeBurst (T1190) automatically
• Wire-level TCP/3100 PCAP forensics + 3-Question Knowledge Check Quiz!

Upstream Open-Source Project:
• Grafana Loki on GitHub: https://github.com/grafana/loki

Hands-On Courses & Resources:
• Udemy Classes: https://www.udemy.com/user/ccai/
• TechToHire Engineering Resources: https://www.techtohire.com/about
• Consulting Services (Need help? Send a request and we'll get back to you ASAP): https://techtohire.com

Chapters:
00:00 Intro: Grafana Loki v3.7.11 & Grafana OSS v11.5.2 Live SecOps Masterclass
02:45 Core Concepts & Jargon Demystified: Grafana Loki Label Indexing, Promtail / Log Shipping, LogQL Queries, Metric Queries (`rate()`), Storage Chunks & Metrics-to-Logs Correlation
05:04 4-Node 3-Zone Routed SecOps Topology & Live GNS3 NAT Internet Uplink
06:42 Hop-by-Hop Walk #1: Real-Time Routed Log Ingestion Across Core-FRR
08:23 Hop-by-Hop Walk #2: Dual Attack Burst → LogQL Metrics → Firing MITRE Alerts
10:48 Config Files & Syntax Walkthrough: Core-FRR, loki-config.yml, secops-alerts.yml & dmz_app_shipper.py!
14:00 Live Console: Installing & Configuring Grafana Loki v3.7.11 Over GNS3 NAT
16:48 Live Console: Installing Supporting Product — Light-Theme Grafana OSS v11.5.2 (Alpine Musl)
18:30 Live Console: Verifying Core-FRR Three-Zone Routing & End-to-End Reachability
19:21 Live Console: Inspecting & Launching DMZ-App Real-Time Loki Push Shipper
20:27 Live Light-Theme Web GUI: Grafana OSS v11.5.2 Login & Connecting the Loki Data Source
21:40 Live Console: Staggered Baseline, 25× Brute-Force & 10× SQLi Attack Replay from WAN
23:15 Live Light-Theme Web GUI: Explore Logs, Metric Graphs, In-Focus Dashboard Curves & Firing MITRE Alerts!
25:39 Live Console: Wire PCAP Forensics, Exact LogQL API & Firing Alert Verification
27:15 Knowledge Check Quiz: Test Your Loki, LogQL & SecOps Alerting Mastery
30:00 Enterprise HA SecOps Scale Blueprint, Lab Replication Kit & Outro

Lab Package Contents:
• gns3/loki-secops-logql-alerting.gns3project (portable GNS3 import with OOB-NAT)
• configs/ (loki-config.yml, secops-alerts.yml, core-frr.conf, dmz_app_shipper.py)
• scripts/ (build_gns3_lab.py, deploy_lab.py, verify.py)
• captures/ (verify-output.txt, loki-logql-results.json, loki-firing-alerts.json, loki-secops-logs.pcap)

## Contents

- `README.md`
- `configs/core-frr.conf`
- `configs/dmz_app_shipper.py`
- `configs/loki-config.yml`
- `configs/secops-alerts.yml`
- `demo-walkthrough.md`
- `gns3/loki-secops-logql-alerting.gns3`
- `gns3/loki-secops-logql-alerting.gns3project`
- `gns3/topology.json`
- `gns3/topology.png`
- `gns3/topology.svg`
- `loki-secops-logql-alerting-chapters.txt`
- `loki-secops-logql-alerting-youtube-description.txt`
- `scripts/build_gns3_lab.py`
- `scripts/deploy_lab.py`
- `scripts/verify.py`

These files accompany the video on the Network Technician channel.
