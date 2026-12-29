# VictoriaMetrics v1.159.0 + vmalert Real-Time Network SecOps & MetricsQL Alerting

Watch the demo: https://www.youtube.com/watch?v=xd3zgWktSyM

## Overview

Comprehensive hands-on Security Operations & Network Monitoring masterclass in GNS3 powered by VictoriaMetrics v1.159.0 (VictoriaMetrics/VictoriaMetrics — 16,700+ stars), vmalert, and Grafana OSS v11.5.2! Watch 100% real, un-doctored GNS3 device consoles AND THREE real live Google Chrome Web GUIs (VictoriaMetrics vmui, vmalert Alerts UI, and Grafana OSS v11.5.2) over a live GNS3 NAT internet uplink as we install the entire stack from scratch, launch a 3-vector attack (30x HTTP 401 brute force, 20x HTTP 403 SQLi, 60x parallel flood), and watch all 3 MITRE ATT&CK alerts (T1110, T1190, T1498) fire live!

## Contents

- `victoriametrics-secops-metricsql-alerting-chapters.txt` — video chapters
- `victoriametrics-secops-metricsql-alerting-youtube-description.txt` — original YouTube description text
- `demo-walkthrough.md` — demo walkthrough
- `configs/` — alert_webhook.py, dmz_web_app.py, edge-frr-firewall.sh, edge_exporter.py, scrape.yml, secops-alerts.yml
- `gns3/` — victoriametrics-secops-metricsql-alerting.gns3, victoriametrics-secops-metricsql-alerting.gns3project, topology.json, topology.png, topology.svg
- `scripts/` — attack_replay.sh, build_gns3_lab.py, setup_lab.py, verify.py

These files accompany the video on the Network Technician channel.
