# Prometheus Blackbox Exporter Multi-Protocol SecOps Synthetic Probing Lab

Watch the demo: https://www.youtube.com/watch?v=05vyUuYUs3M

## Overview

Build a complete multi-protocol synthetic monitoring & defacement-detection stack LIVE in GNS3! Watch the live internet installation of Prometheus Blackbox Exporter v0.30.0 PLUS supporting Prometheus v3.2.1 and Grafana OSS v11.5.2, explore all three real Web GUIs, inject a silent HTTP 200 web defacement and watch Grafana flip RED TAMPER/FAIL live before auto-recovering. Multi-layer probing correlates L7 HTTP integrity, L4 TCP banner and L3 ICMP to isolate faults.

## Contents

- `blackbox-exporter-secops-synthetic-probing-chapters.txt` — video chapters
- `blackbox-exporter-secops-synthetic-probing-youtube-description.txt` — video description source
- `demo-walkthrough.md` — demo walkthrough
- `configs/` — `blackbox.yml`, `dmz_service.py`
- `gns3/` — `blackbox-exporter-secops-synthetic-probing.gns3`, `blackbox-exporter-secops-synthetic-probing.gns3project`, `topology.json`, `topology.png`, `topology.svg`
- `scripts/` — `build_gns3_lab.py`, `setup_lab.py`, `verify.py`

These files accompany the video on the Network Technician channel.
