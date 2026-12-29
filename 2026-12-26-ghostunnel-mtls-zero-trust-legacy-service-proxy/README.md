# Ghostunnel v1.12.0 Zero-Trust mTLS Proxy for Legacy Plaintext APIs

Watch the demo: https://www.youtube.com/watch?v=XTLkxZ7GxLc

## Overview

GNS3 Live Masterclass #146 — Ghostunnel v1.12.0 Zero-Trust mTLS Proxy

Hands-on GNS3 live lab walkthrough covering Network Security with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/ghostunnel/ghostunnel
Full Networking, Routing, Automation & Security Courses on Udemy: https://www.udemy.com/user/ccai/
Engineering Guides & Career Mentorship: https://www.techtohire.com/about

Chapters:
00:00 Intro: Wrapping Legacy Plaintext APIs in Zero-Trust mTLS 1.3 with Ghostunnel
02:30 5-Node Mandatory Hairpin mTLS Topology & Zone Architecture
03:54 Hop-by-Hop Walk #1: Authorized mTLS 1.3 Hairpin Request (CN=payments-svc.corp.lab → 200 OK)
05:52 Hop-by-Hop Walk #2: Direct Bypass, WAN Probes & Rogue X.509 Certificates Blocked!
07:43 Why Ghostunnel? Cryptographic Workload Identity Without Refactoring Legacy Apps
09:02 Deep Dive: Mandatory Hairpin Firewall Policy (configs/edge-frr-fw.sh)
10:06 Deep Dive: Ghostunnel v1.12.0 Launch Flags & Private PKI Certificates
11:15 Deep Dive: Legacy Treasury API & Automated PKI Provisioning
12:26 Automated GNS3 Build & Verification Pipeline
13:36 Live Verification Part 1: Firewall Lockdown, No-Cert Rejection & Rogue CN Block
14:44 Live Verification Part 2: Authorized 200 OK, /_status Health & Zero-Cleartext Wire PCAP
15:55 Knowledge Check: Test Your Understanding (3 Exam-Style Questions)
18:47 Production Blueprint, Replication Kit & Outro

Check out our full Udemy catalog at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about!

## Contents

- `README.md`
- `configs/edge-frr-fw.sh`
- `configs/legacy-plaintext-api.py`
- `demo-walkthrough.md`
- `ghostunnel-mtls-zero-trust-legacy-service-proxy-chapters.txt`
- `ghostunnel-mtls-zero-trust-legacy-service-proxy-youtube-description.txt`
- `gns3/ghostunnel-mtls-zero-trust-legacy-service-proxy.gns3`
- `gns3/ghostunnel-mtls-zero-trust-legacy-service-proxy.gns3project`
- `gns3/topology.json`
- `gns3/topology.png`
- `gns3/topology.svg`
- `scripts/build_gns3_lab.py`
- `scripts/setup_lab.py`
- `scripts/verify.py`

These files accompany the video on the Network Technician channel.
