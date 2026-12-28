# Telegraf SecOps Syslog, Webhook & In-Flight Secret Redaction Pipeline

Watch the demo: https://www.youtube.com/watch?v=bO8IgZZ_POI

## Overview

Celebrate our 60th GNS3 masterclass with a complete real-screen SecOps telemetry pipeline featuring InfluxData Telegraf (17,970★), Prometheus v3.2.1, and Grafana OSS v11.5.2! Watch real un-doctored GNS3 consoles install all three products live over GNS3 NAT, block WAN log-poisoning on Edge-FRR-FW, ingest JSON security webhooks (:8080) & RFC 5424 TCP syslog (:6514), scrub sk-live-* API keys in-flight via processors.regex with 0 raw leaks, inspect live Prometheus (:9090) & Grafana (:3000) Web GUIs in Google Chrome, and test your knowledge with a 3-question Quiz!

## Contents

- `scripts/` — build_gns3_lab.py, setup_lab.py, verify.py
- `configs/` — edge-firewall.sh, telegraf.conf
- `gns3/` — telegraf-secops-syslog-telemetry-pipeline.gns3, telegraf-secops-syslog-telemetry-pipeline.gns3project, topology.json, topology.png
- `README.md` (this file)
- `demo-walkthrough.md`
- `telegraf-secops-syslog-telemetry-pipeline-chapters.txt`
- `telegraf-secops-syslog-telemetry-pipeline-youtube-description.txt`

These files accompany the video on the Network Technician channel.
