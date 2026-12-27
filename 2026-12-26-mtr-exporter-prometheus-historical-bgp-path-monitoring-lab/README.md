# Historical Hop-by-Hop Latency & eBGP Path-Change Monitoring with mgumz/mtr-exporter + Prometheus

Watch the demo: https://www.youtube.com/watch?v=fiKerXvYtS4

## Overview

Hands-on GNS3 live lab walkthrough covering Network Monitoring with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/mgumz/mtr-exporter

This lab uses mgumz/mtr-exporter with Prometheus to record historical hop-by-hop latency and eBGP path changes in a 6-node dual-path 4-AS FRR topology, including a mid-path tc netem fault, live eBGP failover detection, Grafana historical dashboards, and PromQL route-change alerts. Verification passed 6/6 checks.

## Contents

- `scripts/` — GNS3 lab build, setup, and verification scripts
  - `scripts/build_gns3_lab.py`
  - `scripts/setup_lab.py`
  - `scripts/verify.py`
- `configs/` — FRR eBGP configs, Prometheus config, and Grafana dashboard
  - `configs/app-target-bgp.conf`
  - `configs/grafana-hop-dashboard.json`
  - `configs/prometheus.yml`
  - `configs/r1-edge-bgp.conf`
  - `configs/r2-primary-bgp.conf`
  - `configs/r3-backup-bgp.conf`
- `gns3/` — GNS3 project and topology files
  - `gns3/mtr-exporter-prometheus-historical-bgp-path-monitoring-lab.gns3`
  - `gns3/mtr-exporter-prometheus-historical-bgp-path-monitoring-lab.gns3project`
  - `gns3/topology.json`
  - `gns3/topology.png`
  - `gns3/topology.svg`
- `demo-walkthrough.md` — step-by-step lab walkthrough
- `mtr-exporter-prometheus-historical-bgp-path-monitoring-lab-chapters.txt` — video chapters
- `mtr-exporter-prometheus-historical-bgp-path-monitoring-lab-youtube-description.txt` — video description text

These files accompany the video on the Network Technician channel.
