# Grafana Alloy SecOps Log Ingestion, PII Redaction & MITRE ATT&CK Enrichment Pipeline Lab

Watch the demo: https://www.youtube.com/watch?v=4CEb1dpyocs

## Overview

Build and verify a live-internet 3-zone SecOps telemetry lab in GNS3 featuring Grafana Alloy. Watch real GNS3 consoles install Alloy live, tour the Grafana Alloy Component Health and interactive Pipeline Graph Web GUI, block direct DMZ to Core-SIEM bypasses on Edge-FRR-FW, scrub API keys and SSNs in-flight via loki.process stage.replace, and auto-enrich MITRE ATT&CK T1190.

## Contents

- `alloy-secops-syslog-redaction-pipeline-chapters.txt` — video chapters
- `alloy-secops-syslog-redaction-pipeline-youtube-description.txt` — video description source
- `demo-walkthrough.md` — demo walkthrough
- `configs/` — `config.alloy`, `siem_receiver.py`
- `gns3/` — `alloy-secops-syslog-redaction-pipeline.gns3`, `alloy-secops-syslog-redaction-pipeline.gns3project`, `topology.json`, `topology.png`, `topology.svg`
- `scripts/` — `build_gns3_lab.py`, `setup_lab.py`, `verify.py`

These files accompany the video on the Network Technician channel.
