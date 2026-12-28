# Paramiko SSHv2 Router Drift Audit, Auto-Remediation & SFTP Backup Lab

Watch the demo: https://www.youtube.com/watch?v=14zgcrwdcNc

## Overview

Paramiko SSHv2 Router Drift Auto-Remediation & SFTP Golden Backup + Live Prometheus/Grafana (Real-Screen GNS3 Lab #62!)

Build and verify a real 3-zone zero-trust SSH network automation lab in GNS3 featuring paramiko/paramiko (9,928★), Prometheus v3.2.1, and Grafana OSS v11.5.2! Watch real un-doctored GNS3 device consoles (one command per line with full flag explanations and pager-controlled output) and real Google Chrome Web GUIs as we:
- Install Paramiko, generate Ed25519 keys, pin Core-FRR-R1's host key, and deploy our custom Drift Exporter (:9162), Prometheus v3.2.1 (:9090), and Grafana OSS v11.5.2 (:3000) live over OOB-NAT
- Prove Paramiko RejectPolicy rejects unpinned hosts (zero AutoAddPolicy!) and catch an unauthorized 198.51.100.0/24 blackhole route drift live on Core-FRR-R1
- Auto-remediate Core-FRR-R1 back to zero-drift COMPLIANT state via encrypted SSHv2 vtysh
- Pull the golden FRR running configuration via Paramiko SFTPClient with verified SHA-256 match
- Tour real Google Chrome Prometheus Targets & Grafana OSS red-to-green remediation crossover graphs
- Test your mastery with a 3-question end-of-video Knowledge Check Quiz!

Enroll in Full Hands-On Networking & Security Courses:
- Udemy Courses: https://www.udemy.com/user/ccai/
- Engineering Guides & Resources: https://www.techtohire.com/about
• Consulting Services (Need help? Send a request and we'll get back to you ASAP): https://techtohire.com

Upstream Open-Source Projects:
- paramiko/paramiko: https://github.com/paramiko/paramiko
- Prometheus: https://github.com/prometheus/prometheus
- Grafana OSS: https://github.com/grafana/grafana

Chapters:
00:00 Intro: Paramiko SSHv2 Router Drift Auto-Remediation & SFTP Backup Masterclass
02:39 Core Concepts & Jargon Demystified: SSHv2, Ed25519, known_hosts, RejectPolicy, SFTP & FRR vtysh!
05:21 3-Zone Management Topology (NetAuto-Controller → Mgmt-FRR-FW → Core-FRR-R1 & Corp-User)
06:27 Hop-by-Hop Walk #1: Corp-User :22 Blocked, RejectPolicy Guard & Live Rogue Blackhole Drift
07:46 Hop-by-Hop Walk #2: Automated Drift Remediation & SFTPClient SHA-256 Golden Config Backup
09:05 Config Files Line-by-Line Walkthrough: sshd_config, mgmt-firewall.sh, paramiko_remediate.py & prometheus.yml!
12:15 Live GNS3 Screen: Upstream Paramiko Install & Ed25519 Key Provisioning on NetAuto-Controller
14:10 Live GNS3 Screen: Live Install of Paramiko Exporter (:9162), Prometheus v3.2.1 & Grafana OSS
16:00 Live GNS3 Screen: Phase-1 RejectPolicy Verification & Live Rogue Blackhole Drift Detection
17:26 Live GNS3 Screen: Phase-2 Automated Drift Remediation & SFTPClient SHA-256 Golden Backup
19:05 Live Google Chrome Web GUI: Prometheus Targets (:9090) & Grafana Drift Remediation Dashboard (:3000)
20:20 Knowledge Check Quiz: Test Your Paramiko SSHv2 Automation Mastery!
23:19 Outro: Zero-Trust SSH Network Automation Blueprint & Next Steps

## Contents

- `README.md`
- `configs/mgmt-firewall.sh`
- `configs/paramiko_remediate.py`
- `configs/sshd_config`
- `demo-walkthrough.md`
- `gns3/paramiko-ssh-router-drift-sftp-backup.gns3`
- `gns3/paramiko-ssh-router-drift-sftp-backup.gns3project`
- `gns3/topology.json`
- `gns3/topology.png`
- `paramiko-ssh-router-drift-sftp-backup-chapters.txt`
- `paramiko-ssh-router-drift-sftp-backup-youtube-description.txt`
- `scripts/build_gns3_lab.py`
- `scripts/setup_lab.py`
- `scripts/verify.py`

These files accompany the video on the Network Technician channel.
