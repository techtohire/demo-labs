# Blocky v0.39.0 DNS Firewall & Per-Subnet Client-Group Policy in a 4-Zone Routed GNS3 Lab

Watch the demo: https://www.youtube.com/watch?v=xC2Q1q8PMB0

## Overview

Build and verify a live-internet 4-zone DNS Firewall lab in GNS3 featuring 0xERR0R/blocky v0.39.0 (7,358★), Prometheus v3.2.1, and Grafana OSS v11.5.2! Watch real un-doctored GNS3 consoles install all three tools live over GNS3 NAT, enforce per-subnet clientGroupsBlock separating Corp vs Guest shadow-AI access, sinkhole C2 malware domains to 0.0.0.0, block direct Upstream-DNS :53 bypasses on Edge-FRR-FW, inspect live Prometheus (:9090) & Grafana (:3000) Web GUIs in Google Chrome, and test your mastery with a 3-question Quiz!

## Contents

- `scripts/` — build_gns3_lab.py, setup_lab.py, verify.py
- `configs/` — blocky-config.yml, edge-firewall.sh, upstream-dnsmasq.conf
- `gns3/` — blocky-dns-firewall-client-groups.gns3, blocky-dns-firewall-client-groups.gns3project, topology.json, topology.png
- `README.md` (this file)
- `demo-walkthrough.md`
- `blocky-dns-firewall-client-groups-chapters.txt`
- `blocky-dns-firewall-client-groups-youtube-description.txt`

These files accompany the video on the Network Technician channel.
