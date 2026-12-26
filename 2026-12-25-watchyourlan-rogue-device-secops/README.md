# WatchYourLAN SecOps Continuous Asset Discovery & Automated Rogue-Host Quarantine Lab

Watch the demo: https://www.youtube.com/watch?v=c-ClrXEi8Y0

## Overview

Comprehensive hands-on live Security Operations (SecOps) & SOAR containment masterclass in GNS3 powered by WatchYourLAN (aceberg/WatchYourLAN — 7,684+ stars on GitHub)! Deploy a dual-homed ARP asset discovery sensor spanning both User-LAN and Server-LAN, catch an unauthorized rogue laptop plugging into the switch in real time, fire Shoutrrr SOC webhooks + Prometheus metrics, and automatically quarantine the rogue host via Linux Policy-Based Routing (PBR) blackhole on Core-Router — without disrupting authorized workstations!

What You Will Master & Replicate:
• 8-node segmented GNS3 campus topology explaining why ARP sensors must be dual-homed across L2 broadcast domains
• Baseline asset discovery across `eth0` (10.40.10.0/24) and `eth1` (10.40.20.0/24) + REST API `Known=1` inventory management
• Live rogue laptop plug-in (`10.40.10.99`, MAC `02:42:f8:53:88:00`) detection (`Known=0`, `Now=1`), Shoutrrr SOC webhook delivery & Prometheus `/metrics`
• Surgical zero-collateral Layer 3 containment via `ip rule add from 10.40.10.99/32 priority 100 blackhole` on Core-Router
• Wire-level `tshark` ARP forensics (`arp-rogue-discovery.pcap`), troubleshooting playbook & enterprise NAC/SOAR scaling!

Upstream Open-Source Project:
• WatchYourLAN on GitHub: https://github.com/aceberg/WatchYourLAN

## Contents

- README.md — this file
- demo-walkthrough.md
- scripts/ — build_gns3_lab.py, deploy_lab.py, soc_quarantine_rogue.py, soc_webhook_receiver.py, verify.py
- configs/ — Core-Router-frr.conf, app-server.py, wyl-config.yaml
- gns3/ — startup-configs/Core-Router.cfg, topology.json, topology.png, topology.svg, watchyourlan-rogue-device-secops.gns3, watchyourlan-rogue-device-secops.gns3project

These files accompany the video on the Network Technician channel.
