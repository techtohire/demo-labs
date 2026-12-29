# mitmproxy/mitmproxy v12.3.2 Enterprise TLS Inspection, Secret-Exfiltration DLP & Egress Enforcement

Watch the demo: https://www.youtube.com/watch?v=FvGIhDWxFJI

## Overview

GNS3 Live Masterclass #160 — mitmproxy v12.3.2 Enterprise TLS Inspection & DLP

Hands-on GNS3 live lab walkthrough covering Network Security with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/mitmproxy/mitmproxy
Full Networking, Routing, Automation & Security Courses on Udemy: https://www.udemy.com/user/ccai/
Engineering Guides & Career Mentorship: https://www.techtohire.com/about

Chapters:
00:00 Intro: Enterprise TLS Inspection & Secret DLP with mitmproxy v12.3.2
02:14 4-Node Mandatory Hairpin TLS Architecture & Dual-Leg PKI
03:52 Hop-by-Hop Walk #1: Clean HTTPS Upload Across Dual-Leg Verified TLS
05:41 Hop-by-Hop Walk #2: Direct Bypass Drop & Encrypted Secret Blocking (HTTP 403)
07:31 Dual-Leg TLS Trust Architecture: Why Upstream CA Verification Matters
08:50 Deep Dive: Programmable Python DLP Addon & Embedded Policy API (configs/dlp_guard.py)
10:18 Deep Dive: Mandatory Hairpin Firewall & Dual-Leg PKI Setup (scripts/setup_lab.py)
11:26 Deep Dive: External TLS 1.3 SaaS Receiver (configs/external-saas-https.py)
12:26 Automated GNS3 Topology Deployment & Portable Replication
13:30 Live Verification (Checks 1–3): Hairpin Drop, Clean Tag & Secret 403 Blocks
14:44 Live Verification (Checks 4–6): Hot Policy Reload, Zero Leakage & 31.6 KB Wire PCAP
16:11 Knowledge Check Quiz: Test Your TLS Inspection & DLP Mastery (3 Questions)
19:21 Production Enterprise Blueprint, Replication & Outro

Check out our full Udemy catalog at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about!

## Contents

- `README.md`
- `configs/dlp_guard.py`
- `configs/external-saas-https.py`
- `demo-walkthrough.md`
- `gns3/mitmproxy-tls-inspection-secret-dlp-egress-lab.gns3`
- `gns3/mitmproxy-tls-inspection-secret-dlp-egress-lab.gns3project`
- `gns3/topology.json`
- `gns3/topology.png`
- `gns3/topology.svg`
- `mitmproxy-tls-inspection-secret-dlp-egress-lab-chapters.txt`
- `mitmproxy-tls-inspection-secret-dlp-egress-lab-youtube-description.txt`
- `scripts/build_gns3_lab.py`
- `scripts/setup_lab.py`
- `scripts/verify.py`

These files accompany the video on the Network Technician channel.
