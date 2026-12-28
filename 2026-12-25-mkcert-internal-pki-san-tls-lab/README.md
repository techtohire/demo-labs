# mkcert Zero-Config Internal PKI & Multi-SAN TLS Validation Lab

Watch the demo: https://www.youtube.com/watch?v=yesL1YrFZPI

## Overview

mkcert Internal PKI & 3-SAN Strict TLS 1.3 Masterclass + Live Prometheus/Grafana (Real-Screen GNS3 Lab #59!)

Build and verify a real 3-zone internal PKI & strict TLS 1.3 lab in GNS3 featuring FiloSottile/mkcert v1.4.4 (60,079★), Prometheus v3.2.1, and Grafana OSS v11.5.2! Watch real un-doctored GNS3 device consoles (one command per line with full flag explanations and pager-controlled output) and real Google Chrome Web GUIs as we:
- Install mkcert v1.4.4 live on isolated PKI-Admin and mint an isolated Enterprise Root CA + 3-SAN TLS 1.3 leaf cert (api.corp.lab, portal.corp.lab, 172.16.60.10)
- Install our custom PKI Compliance Exporter (:9159), Prometheus v3.2.1 (:9090), and Grafana OSS v11.5.2 (:3000) live over OOB-NAT
- Prove Edge-FRR-FW blocks Corp-Client -> PKI-Admin with zero rootCA-key.pem leakage and untrusted strict curl fails closed (exit code 60)
- Roll out ONLY public rootCA.pem passing all 3 SANs over TLS 1.3 (HTTP 200 OK) while still rejecting rogue.evil.lab (exit code 60)
- Tour real Google Chrome Prometheus Targets & Grafana OSS 0 -> 3 SAN rollout crossover graphs
- Test your mastery with a 3-question end-of-video Knowledge Check Quiz!

Enroll in Full Hands-On Networking & Security Courses:
- Udemy Courses: https://www.udemy.com/user/ccai/
- Engineering Guides & Resources: https://www.techtohire.com/about
• Consulting Services (Need help? Send a request and we'll get back to you ASAP): https://techtohire.com

Upstream Open-Source Projects:
- FiloSottile/mkcert: https://github.com/FiloSottile/mkcert
- Prometheus: https://github.com/prometheus/prometheus
- Grafana OSS: https://github.com/grafana/grafana

Chapters:
00:00 Intro: mkcert Internal PKI & 3-SAN Strict TLS 1.3 Masterclass with Prometheus & Grafana
02:43 Core Concepts & Jargon Demystified: PKI, Root CA, X.509 SAN, TLS Handshake, Chain of Trust & OCSP!
05:31 3-Zone PKI Topology (PKI-Admin → Edge-FRR-FW → DMZ-TLS-Server & Corp-Client)
06:40 Hop-by-Hop Walk #1: PKI Isolation Enforced & Untrusted Client Fails Closed (curl Exit 60)
08:01 Hop-by-Hop Walk #2: Public rootCA.pem Passes All 3 SANs (200 OK) & Blocks rogue.evil.lab!
09:15 Config Files Line-by-Line Walkthrough: mkcert CAROOT, nginx-tls.conf, Edge Firewall & prometheus.yml!
12:12 Live GNS3 Screen: Upstream mkcert v1.4.4 Install & 3-SAN Leaf Minting on PKI-Admin
14:20 Live GNS3 Screen: Live Install of PKI Exporter (:9159), Prometheus v3.2.1 & Grafana OSS on Corp-Client
16:15 Live GNS3 Screen: Phase-1 PKI Isolation, Zero CA Key Leak & Untrusted Strict TLS Exit 60
17:35 Live GNS3 Screen: Phase-2 Public rootCA.pem Rollout — All 3 SANs Pass & rogue.evil.lab Blocked!
19:16 Live Google Chrome Web GUI: Prometheus Targets (:9090) & Grafana 3-SAN Compliance Dashboard (:3000)
20:34 Knowledge Check Quiz: Test Your mkcert & Internal PKI Mastery!
23:13 Outro: Production Internal PKI Blueprint & Next Steps

## Contents

- `README.md`
- `configs/nginx-tls.conf`
- `demo-walkthrough.md`
- `gns3/mkcert-internal-pki-san-tls-lab.gns3`
- `gns3/mkcert-internal-pki-san-tls-lab.gns3project`
- `gns3/topology.json`
- `gns3/topology.png`
- `gns3/topology.svg`
- `mkcert-internal-pki-san-tls-lab-chapters.txt`
- `mkcert-internal-pki-san-tls-lab-youtube-description.txt`
- `scripts/build_gns3_lab.py`
- `scripts/setup_lab.py`
- `scripts/verify.py`

These files accompany the video on the Network Technician channel.
