# Zero-Trust OAuth 2.1 M2M Network API Gateway & Admin-Plane Isolation with ory/hydra

Watch the demo: https://www.youtube.com/watch?v=RI2l6zWobbE

## Overview

GNS3 Live Masterclass #177 — ory/hydra v26.2.0 OAuth 2.1 Zero-Trust M2M Gateway

Hands-on GNS3 live lab walkthrough covering Network Security with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/ory/hydra
Full Networking, Routing, Automation & Security Courses on Udemy: https://www.udemy.com/user/ccai/
Engineering Guides & Career Mentorship: https://www.techtohire.com/about

Chapters:
00:00 Intro: Zero-Trust OAuth 2.1 M2M API Gateway with ory/hydra
02:05 4-Node Segmented GNS3 Architecture: Split Public vs Admin Identity Planes
03:53 Hop-by-Hop Walk #1: Admin-Plane Drop, Token Minting & Scoped API Enforcement
05:46 Hop-by-Hop Walk #2: Instant RFC 7009 Token Revocation & Real-Time Cut-Off
07:19 Why Split-Plane OAuth 2.1 + Opaque Introspection Beats Static Keys & Long-Lived JWTs
09:03 Inside configs/hydra.yml & Edge-Firewall Admin-Plane Isolation Policy
10:29 Inside Core-API-Resource-Server: Live RFC 7662 Introspection & Scope Gate
11:54 Automated Provisioning: Registering Scoped OAuth 2.1 Clients on Admin :4445
13:03 Zero-Touch GNS3 Deployment: build_gns3_lab.py, setup_lab.py & Portable Export
14:20 Live Verification Checks 1–3: Admin Drop, Token Mint & Live RFC 7662 Auth
15:27 Live Verification Checks 4–6: 403 Scope Gate, Instant Revoke & 74-Pkt PCAP Proof
16:46 Knowledge Check: Test Your Understanding (3 Exam-Style OAuth 2.1 Security Questions)
20:21 Enterprise Production Blueprint, Replication Kit & Outro

Check out our full Udemy catalog at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about!

## Contents

- `README.md`
- `configs/hydra.yml`
- `demo-walkthrough.md`
- `gns3/ory-hydra-oauth21-zero-trust-m2m-api-gateway-lab.gns3`
- `gns3/ory-hydra-oauth21-zero-trust-m2m-api-gateway-lab.gns3project`
- `gns3/topology.json`
- `gns3/topology.png`
- `gns3/topology.svg`
- `ory-hydra-oauth21-zero-trust-m2m-api-gateway-lab-chapters.txt`
- `ory-hydra-oauth21-zero-trust-m2m-api-gateway-lab-youtube-description.txt`
- `scripts/build_gns3_lab.py`
- `scripts/setup_lab.py`
- `scripts/verify.py`

These files accompany the video on the Network Technician channel.
