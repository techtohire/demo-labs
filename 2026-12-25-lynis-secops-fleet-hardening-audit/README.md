# Lynis SecOps Fleet Hardening Audit & Score-Delta Telemetry Lab

Watch the demo: https://www.youtube.com/watch?v=JvtluVP3d2o

## Overview

Lynis SecOps Fleet Hardening Audit & Live CIS Score-Delta Telemetry + Prometheus/Grafana (Real-Screen GNS3 Lab #64!)

Build and verify a real 3-zone SecOps host-hardening lab in GNS3 featuring CISOfy/lynis v3.1.7, Prometheus v3.2.1, and Grafana OSS v11.5.2! Watch real un-doctored GNS3 device consoles (one command per line with full flag explanations and pager-controlled output) and real Google Chrome Web GUIs as we:
- Install Lynis v3.1.7 live on DMZ-App-Host and our SOC Compliance Exporter (:9164), Prometheus v3.2.1 (:9090), and Grafana OSS v11.5.2 (:3000) live on SOC-Compliance-Hub over OOB-NAT
- Run Phase 1 baseline Lynis audits (--quick --no-colors --tests-from-group 'banners authentication ssh') and upload telemetry across Edge-FRR-FW to SOC-Compliance-Hub (:8080)
- Apply Phase 2 CIS hardening (sshd-hardened.conf, chmod 600, /etc/issue + /etc/issue.net banners, umask 027) and watch Lynis hardening_index climb while suggestions drop
- Tour real Google Chrome Prometheus Targets & Grafana OSS live CIS score-delta dashboards
- Test your mastery with a 3-question end-of-video Knowledge Check Quiz!

Enroll in Full Hands-On Networking & Security Courses:
- Udemy Courses: https://www.udemy.com/user/ccai/
- Engineering Guides & Resources: https://www.techtohire.com/about
• Consulting Services (Need help? Send a request and we'll get back to you ASAP): https://techtohire.com

Upstream Open-Source Projects:
- CISOfy/lynis: https://github.com/CISOfy/lynis
- Prometheus: https://github.com/prometheus/prometheus
- Grafana OSS: https://github.com/grafana/grafana

Chapters:
00:00 Intro: Lynis SecOps Fleet Hardening Audit & Live CIS Score-Delta Telemetry Masterclass
02:34 Core Concepts & Jargon Demystified: CIS Benchmarks, Hardening Index, sysctl, sshd_config, Umask & TSDB!
04:58 3-Zone SOC Compliance Topology (SOC-Compliance-Hub → Edge-FRR-FW → DMZ-App-Host & WAN-Attacker)
06:10 Hop-by-Hop Walk #1: WAN Forgery Dropped & Phase-1 Lynis Baseline Audit Uploaded to SOC Hub
07:31 Hop-by-Hop Walk #2: Phase-2 CIS Hardening Applied → Lynis Score Jumps & Suggestions Drop!
08:40 Config Files Line-by-Line Walkthrough: sshd Baseline vs CIS Hardened, Edge Firewall & prometheus.yml!
11:27 Live GNS3 Screen: Upstream CISOfy Lynis v3.1.7 Installation on DMZ-App-Host
12:39 Live GNS3 Screen: Live Install of Lynis Exporter (:9164), Prometheus v3.2.1 & Grafana OSS on SOC Hub
14:14 Live GNS3 Screen: Phase-1 Lynis CIS Baseline Audit & Telemetry Upload to SOC-Compliance-Hub
15:32 Live GNS3 Screen: Phase-2 CIS Hardening (SSH, Banners & umask 027) & Re-Audit Score Jump!
17:02 Live Google Chrome Web GUI: Prometheus Targets (:9090) & Grafana CIS Score-Delta Dashboard (:3000)
18:15 Knowledge Check Quiz: Test Your Lynis & CIS Hardening Mastery!
20:41 Outro: Continuous Fleet Hardening Telemetry Blueprint & Next Steps

## Contents

- `README.md`
- `configs/compliance_hub.py`
- `configs/edge-firewall.sh`
- `configs/sshd-baseline.conf`
- `configs/sshd-hardened.conf`
- `demo-walkthrough.md`
- `gns3/lynis-secops-fleet-hardening-audit.gns3`
- `gns3/lynis-secops-fleet-hardening-audit.gns3project`
- `gns3/topology.json`
- `gns3/topology.png`
- `lynis-secops-fleet-hardening-audit-chapters.txt`
- `lynis-secops-fleet-hardening-audit-youtube-description.txt`
- `scripts/build_gns3_lab.py`
- `scripts/setup_lab.py`
- `scripts/verify.py`

These files accompany the video on the Network Technician channel.
