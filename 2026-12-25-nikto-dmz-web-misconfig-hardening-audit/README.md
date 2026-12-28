# Nikto DMZ Web Misconfiguration Audit & NGINX Hardening Lab

Watch the demo: https://www.youtube.com/watch?v=I0yWmYPrSCI

## Overview

Nikto DMZ Web Misconfiguration Audit & NGINX Hardening (8 -> 0 Findings) + Live Prometheus/Grafana (Real-Screen GNS3 Lab #63!)

Build and verify a real 3-zone scoped web-hardening lab in GNS3 featuring sullo/nikto (10,940★), Prometheus v3.2.1, and Grafana OSS v11.5.2! Watch real un-doctored GNS3 device consoles (one command per line with full flag explanations and pager-controlled output) and real Google Chrome Web GUIs as we:
- Install Nikto from GitHub, our custom Web-Hardening Exporter (:9163), Prometheus v3.2.1 (:9090), and Grafana OSS v11.5.2 (:3000) live over OOB-NAT
- Prove Edge-FRR-FW strictly scopes Sec-Scanner away from Internal-Vault (:8200)
- Run Phase 1 Nikto JSON audits catching 8 concrete NGINX misconfigurations + exposed /backup.sql (HTTP 200)
- Reload hardened NGINX (server_tokens off + 6 'always' security headers + 404 blocks) slashing findings 8 -> 0 while keeping / HTTP 200 OK
- Tour real Google Chrome Prometheus Targets & Grafana OSS live 8 -> 0 findings drop graphs
- Test your mastery with a 3-question end-of-video Knowledge Check Quiz!

Enroll in Full Hands-On Networking & Security Courses:
- Udemy Courses: https://www.udemy.com/user/ccai/
- Engineering Guides & Resources: https://www.techtohire.com/about
• Consulting Services (Need help? Send a request and we'll get back to you ASAP): https://techtohire.com

Upstream Open-Source Projects:
- sullo/nikto: https://github.com/sullo/nikto
- Prometheus: https://github.com/prometheus/prometheus
- Grafana OSS: https://github.com/grafana/grafana

Chapters:
00:00 Intro: Nikto DMZ Web Misconfiguration Audit & NGINX Hardening Masterclass
02:54 Core Concepts & Jargon Demystified: DAST, HTTP Security Headers, Server Banner, Backup Exposure & WAF/NGINX!
05:27 3-Zone Scoped Audit Topology (Sec-Scanner → Edge-FRR-FW → DMZ-Web-Target & Internal-Vault)
06:41 Hop-by-Hop Walk #1: Vault Scoping Enforced & Phase 1 Nikto Audit Catches 8 Findings
07:52 Hop-by-Hop Walk #2: Phase 2 NGINX Hardening Reload → Findings Drop 8 → 0 & /backup.sql 404
09:06 Config Files Line-by-Line Walkthrough: edge-firewall.sh, Vulnerable vs Hardened NGINX & prometheus.yml!
11:50 Live GNS3 Screen: Upstream Nikto Installation from GitHub sullo/nikto on Sec-Scanner
13:15 Live GNS3 Screen: Live Install of Nikto Exporter (:9163), Prometheus v3.2.1 & Grafana OSS
14:56 Live GNS3 Screen: Phase-1 Vault Isolation & Nikto JSON Audit Catching 8 Findings
16:31 Live GNS3 Screen: Phase-2 Hardened NGINX Reload — Findings Cut 8 → 0 & /backup.sql 404
18:00 Live Google Chrome Web GUI: Prometheus Targets (:9090) & Grafana 8 → 0 Hardening Dashboard (:3000)
19:13 Knowledge Check Quiz: Test Your Nikto & NGINX Hardening Mastery!
21:58 Outro: Continuous Web-Hardening CI/CD Blueprint & Next Steps

## Contents

- `README.md`
- `configs/edge-firewall.sh`
- `configs/nginx-hardened.conf`
- `configs/nginx-vulnerable.conf`
- `demo-walkthrough.md`
- `gns3/nikto-dmz-web-misconfig-hardening-audit.gns3`
- `gns3/nikto-dmz-web-misconfig-hardening-audit.gns3project`
- `gns3/topology.json`
- `gns3/topology.png`
- `nikto-dmz-web-misconfig-hardening-audit-chapters.txt`
- `nikto-dmz-web-misconfig-hardening-audit-youtube-description.txt`
- `scripts/build_gns3_lab.py`
- `scripts/setup_lab.py`
- `scripts/verify.py`

These files accompany the video on the Network Technician channel.
