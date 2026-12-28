# Nornir 3.7.0 Inventory-Driven Spine/Leaf BGP Intent Audit & Remediation Lab

Watch the demo: https://www.youtube.com/watch?v=oQt0lQ1tK7o

## Overview

Nornir Inventory-Driven Spine/Leaf BGP Intent Audit & Reconciliation + Live Prometheus/Grafana (Real-Screen GNS3 Lab #70!)

Build and verify a real 5-node Spine-and-Leaf intent-based networking lab in GNS3 featuring nornir-automation/nornir, Prometheus v3.2.1, and Grafana OSS v11.5.2! Watch real un-doctored GNS3 device consoles (one command per line with full flag explanations and pager-controlled output) and real Google Chrome Web GUIs as we:
- Install Nornir live from PyPI, inspect YAML inventory (hosts.yaml, groups.yaml), and install our Intent Exporter (:9170), Prometheus v3.2.1 (:9090), and Grafana OSS v11.5.2 (:3000) over OOB-NAT
- Use Nornir F-filters to audit Spine-FRR-1 (AS 65101) cleanly without touching Leaf-FRR-1 (AS 65201)
- Catch simultaneous multi-role drift (forbidden blackhole route on Spine + missing golden loopback on Leaf)
- Reconcile BOTH roles concurrently back to 2/2 COMPLIANT and verify SHA-256 golden backups
- Tour real Google Chrome Prometheus Targets & Grafana OSS live 2 -> 0 drift reconciliation graphs
- Test your mastery with a 3-question end-of-video Knowledge Check Quiz!

Enroll in Full Hands-On Networking & Security Courses:
- Udemy Courses: https://www.udemy.com/user/ccai/
- Engineering Guides & Resources: https://www.techtohire.com/about
• Consulting Services (Need help? Send a request and we'll get back to you ASAP): https://techtohire.com

Upstream Open-Source Projects:
- nornir-automation/nornir: https://github.com/nornir-automation/nornir
- Prometheus: https://github.com/prometheus/prometheus
- Grafana OSS: https://github.com/grafana/grafana

Chapters:
00:00 Intro: Nornir Inventory-Driven Spine/Leaf BGP Intent Audit & Reconciliation Masterclass
02:30 Core Concepts & Jargon Demystified: Nornir, YAML Inventory, F-Filters, Spine/Leaf, Blackhole Route & SHA-256!
05:06 5-Node Spine/Leaf Intent Topology (Nornir-Controller → Mgmt-FRR-FW → Spine-FRR-1, Leaf-FRR-1 & User)
06:14 Hop-by-Hop Walk #1: Role F-Filter Targeting & Multi-Role Drift Caught on Spine & Leaf
07:26 Hop-by-Hop Walk #2: Concurrent Threaded Reconciliation (2/2 COMPLIANT) & SHA-256 Archive
08:32 Config Files Line-by-Line Walkthrough: Nornir YAML Inventory, mgmt-firewall.sh, nornir_intent.py & prometheus.yml!
11:31 Live GNS3 Screen: Upstream Nornir Installation & YAML Intent Inventory on Nornir-Controller
12:40 Live GNS3 Screen: Live Install of Nornir Exporter (:9170), Prometheus v3.2.1 & Grafana OSS
14:11 Live GNS3 Screen: Phase-1 Nornir F-Filter Targeting & Multi-Role Intent Drift Caught!
15:10 Live GNS3 Screen: Phase-2 Threaded Intent Reconciliation (2/2 COMPLIANT) & SHA-256 Archive
16:14 Live Google Chrome Web GUI: Prometheus Targets (:9090) & Grafana Intent Dashboard (:3000)
17:28 Knowledge Check Quiz: Test Your Nornir Intent-Based Automation Mastery!
20:06 Outro: Production Intent-Based Networking Blueprint & Next Steps

## Contents

- `README.md`
- `configs/config.yaml`
- `configs/defaults.yaml`
- `configs/groups.yaml`
- `configs/hosts.yaml`
- `configs/mgmt-firewall.sh`
- `configs/nornir_intent.py`
- `demo-walkthrough.md`
- `gns3/nornir-inventory-bgp-intent-audit.gns3`
- `gns3/nornir-inventory-bgp-intent-audit.gns3project`
- `gns3/topology.json`
- `gns3/topology.png`
- `nornir-inventory-bgp-intent-audit-chapters.txt`
- `nornir-inventory-bgp-intent-audit-youtube-description.txt`
- `scripts/build_gns3_lab.py`
- `scripts/setup_lab.py`
- `scripts/verify.py`

These files accompany the video on the Network Technician channel.
