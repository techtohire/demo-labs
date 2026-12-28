# Syslog-NG SecOps Structured JSON SIEM Router & Anti-Spoofing Collector Lab

Watch the demo: https://www.youtube.com/watch?v=G8HLUKYjbCI

## Overview

Watch a 100% REAL, un-doctored GNS3 SecOps lab installing Syslog-NG 3.36 + syslog-ng-json, Prometheus v3.2.1 & Grafana OSS v11.5.2 live over GNS3 NAT, transforming RFC 5424 security events (BGP_HIJACK, PRIV_ESC, SSH_FAIL) into typed SIEM JSONL via format-json while isolating critical & auth buckets, blocking forged WAN log spoofing cold at Edge-FRR-FW (0 leaks!), touring live Prometheus & Grafana Web GUIs in real Google Chrome, and testing your mastery with a 3-question Quiz!

## Contents

- `scripts/` — build_gns3_lab.py, setup_lab.py, verify.py
- `configs/` — edge-firewall.sh, syslog-ng.conf
- `gns3/` — syslog-ng-secops-json-siem-pipeline.gns3, syslog-ng-secops-json-siem-pipeline.gns3project, topology.json, topology.png
- `README.md` (this file)
- `demo-walkthrough.md`
- `syslog-ng-secops-json-siem-pipeline-chapters.txt`
- `syslog-ng-secops-json-siem-pipeline-youtube-description.txt`

These files accompany the video on the Network Technician channel.
