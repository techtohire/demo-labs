# Fabric Parallel Multi-Router FRR Fleet Orchestration & Golden Archive Lab

Watch the demo: https://www.youtube.com/watch?v=cPnFqNp0dcs

## Overview

Fabric ThreadingGroup Parallel Multi-Router FRR Fleet Orchestration & SFTP Archive + Live Prometheus/Grafana (Real-Screen GNS3 Lab #66!)

Build and verify a real 5-node, 3-zone multi-router SSH orchestration lab in GNS3 featuring fabric/fabric (15,000★), Prometheus v3.2.1, and Grafana OSS v11.5.2! Watch real un-doctored GNS3 device consoles (one command per line with full flag explanations and pager-controlled output) and real Google Chrome Web GUIs as we:
- Install Fabric live from PyPI, generate Ed25519 keys, pin BOTH Core-FRR-R1 & Core-FRR-R2 host keys, and install our Fleet Exporter (:9166), Prometheus v3.2.1 (:9090), and Grafana OSS v11.5.2 (:3000) over OOB-NAT
- Run Fabric ThreadingGroup parallel audits catching simultaneous 203.0.113.0/24 blackhole drift on 2/2 routers
- Auto-remediate BOTH Core-FRR-R1 and Core-FRR-R2 concurrently back to 2/2 COMPLIANT state
- Pull golden FRR configs for both routers via Fabric conn.get() with verified SHA-256 integrity matches
- Tour real Google Chrome Prometheus Targets & Grafana OSS live 2 -> 0 drift crossover graphs
- Test your mastery with a 3-question end-of-video Knowledge Check Quiz!

Enroll in Full Hands-On Networking & Security Courses:
- Udemy Courses: https://www.udemy.com/user/ccai/
- Engineering Guides & Resources: https://www.techtohire.com/about
• Consulting Services (Need help? Send a request and we'll get back to you ASAP): https://techtohire.com

Upstream Open-Source Projects:
- fabric/fabric: https://github.com/fabric/fabric
- Prometheus: https://github.com/prometheus/prometheus
- Grafana OSS: https://github.com/grafana/grafana

Chapters:
00:00 Intro: Fabric Parallel Multi-Router FRR Fleet Orchestration & SFTP Archive Masterclass
02:40 Core Concepts & Jargon Demystified: Python Fabric, SSH Multiplexing, Idempotency, SHA-256, FRR & TSDB!
05:05 5-Node Multi-Router Fleet Topology (NetAuto-Fabric → Mgmt-FRR-FW → Core-FRR-R1, R2 & Corp-User)
06:14 Hop-by-Hop Walk #1: Corp-User :22 Blocked & ThreadingGroup Catches Simultaneous 2/2 Fleet Drift
07:27 Hop-by-Hop Walk #2: Parallel Fleet Auto-Remediation (2 → 0 Drift) & 2/2 SFTP SHA-256 Archive
08:40 Config Files Line-by-Line Walkthrough: fabric_fleet.py, mgmt-firewall.sh, sshd_config & prometheus.yml!
11:38 Live GNS3 Screen: Upstream Fabric Installation & Multi-Router Ed25519 Setup on NetAuto-Fabric
13:03 Live GNS3 Screen: Live Install of Fabric Exporter (:9166), Prometheus v3.2.1 & Grafana OSS
14:42 Live GNS3 Screen: Phase-1 Parallel ThreadingGroup Audit Catching 2/2 Drifted FRR Routers
15:39 Live GNS3 Screen: Phase-2 Parallel Remediation (2 → 0 Drift) & 2/2 SFTP SHA-256 Archive
17:02 Live Google Chrome Web GUI: Prometheus Targets (:9090) & Grafana Fleet Remediation Dashboard (:3000)
18:17 Knowledge Check Quiz: Test Your Fabric Parallel Orchestration Mastery!
20:48 Outro: Parallel Zero-Trust Fleet Automation Blueprint & Next Steps

## Contents

- `README.md`
- `configs/fabric_fleet.py`
- `configs/mgmt-firewall.sh`
- `configs/sshd_config`
- `demo-walkthrough.md`
- `fabric-parallel-frr-fleet-orchestration-chapters.txt`
- `fabric-parallel-frr-fleet-orchestration-youtube-description.txt`
- `gns3/fabric-parallel-frr-fleet-orchestration.gns3`
- `gns3/fabric-parallel-frr-fleet-orchestration.gns3project`
- `gns3/topology.json`
- `gns3/topology.png`
- `scripts/build_gns3_lab.py`
- `scripts/setup_lab.py`
- `scripts/verify.py`

These files accompany the video on the Network Technician channel.
