# Rsyslog 8.2204.1 SecOps Multi-Severity Log Router & Anti-Spoof Shield Lab

Watch the demo: https://www.youtube.com/watch?v=7_9Y8K98dCk

## Overview

Watch a 100% REAL, un-doctored GNS3 SecOps lab installing Rsyslog, Prometheus v3.2.1 & Grafana OSS v11.5.2 live over GNS3 NAT, routing multi-severity RFC 5424 syslog bursts into isolated critical.log, audit.log & all.log buckets with RainerScript, blocking forged WAN syslog injections cold at Edge-FRR-FW (0 leaks!), touring live Prometheus & Grafana Web GUIs in real Google Chrome, and testing your mastery with a 3-question Quiz!

## Contents

- `scripts/` — build_gns3_lab.py, setup_lab.py, verify.py
- `configs/` — edge-firewall.sh, rsyslog-secops.conf
- `gns3/` — rsyslog-secops-segmented-severity-router.gns3, rsyslog-secops-segmented-severity-router.gns3project, topology.json, topology.png
- `README.md` (this file)
- `demo-walkthrough.md`
- `rsyslog-secops-segmented-severity-router-chapters.txt`
- `rsyslog-secops-segmented-severity-router-youtube-description.txt`

These files accompany the video on the Network Technician channel.
