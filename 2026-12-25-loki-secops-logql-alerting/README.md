# Grafana Loki v3.7.11 SecOps LogQL Ingestion & Automated Ruler Alerting Lab

Watch the demo: https://www.youtube.com/watch?v=JOT9ncA92GY

## Overview

Comprehensive hands-on Security Operations (SecOps) masterclass in GNS3 powered by Grafana Loki v3.7.11 (grafana/loki — 29,685+ stars) and Grafana OSS v11.5.2! Watch 100% real, un-doctored GNS3 device consoles and live Google Chrome browser sessions over a live GNS3 NAT internet uplink as we install both Loki and Grafana from scratch, connect Loki as a live Grafana data source, replay 25 credential-stuffing HTTP 401 failures + 10 SQL injection HTTP 403 probes across a 3-zone Core-FRR topology, explore parsed JSON logs in Grafana Explore, view live Threat Monitor dashboard panels, and watch BOTH MITRE-mapped alerts (AuthBruteForceSpike T1110 + SQLiProbeBurst T1190) fire live in RED inside Grafana Alerting!

What You Will Master & Replicate:
- 4-node 3-zone routed GNS3 SecOps lab with live OOB-NAT internet: SOC-Loki (Loki v3.7.11 + Grafana OSS v11.5.2) ↔ Core-FRR ↔ DMZ-App & WAN-Attacker
- Live internet installation of Grafana Loki v3.7.11 (with Alpine gcompat + WAL lab fix) AND Grafana OSS v11.5.2 (native Alpine musl)
- Real Grafana Web GUI walkthrough: Login, Add Loki Data Source (Save & Test), Grafana Explore (| json + LogQL metric graphs), Live SecOps Threat Dashboard & Firing Alert Rules UI
- Label-only low-cardinality indexing (job="dmz-api", env="prod", host="dmz-app") + query-time LogQL JSON parsing
- Declarative MITRE ATT&CK Ruler rules firing AuthBruteForceSpike (T1110) & SQLiProbeBurst (T1190) automatically
- Wire-level TCP/3100 PCAP forensics + 3-Question Knowledge Check Quiz!

Upstream Open-Source Project:
- Grafana Loki on GitHub: https://github.com/grafana/loki

## Contents

- README.md — this file
- demo-walkthrough.md
- loki-secops-logql-alerting-chapters.txt
- loki-secops-logql-alerting-youtube-description.txt
- scripts/ — build_gns3_lab.py, deploy_lab.py, verify.py
- configs/ — core-frr.conf, dmz_app_shipper.py, loki-config.yml, secops-alerts.yml
- gns3/ — loki-secops-logql-alerting.gns3, loki-secops-logql-alerting.gns3project, topology.json, topology.png, topology.svg

These files accompany the video on the Network Technician channel.
