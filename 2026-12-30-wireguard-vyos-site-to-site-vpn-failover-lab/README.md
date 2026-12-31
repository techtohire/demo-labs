# WireGuard Dual-WAN Site-to-Site VPN Failover on VyOS 1.5 with OSPF & BFD

Watch the demo: https://www.youtube.com/watch?v=bb18JEaPdtA

## Overview

Core Networking — WireGuard Dual-WAN Site-to-Site VPN Failover (VyOS 1.5 + OSPF + BFD)

Hands-on GNS3 live lab walkthrough covering Core Networking with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/vyos/vyos-1x
Full Networking, Routing, Automation & Security Courses on Udemy: https://www.udemy.com/user/ccai/
Consulting Services (Need help? Send a request and we'll get back to you ASAP): https://techtohire.com
Engineering Guides & About: https://www.techtohire.com/about

Chapters:
00:00 Intro & Why WireGuard Alone Cannot Fail Over
02:16 Core Concepts & Jargon Flowchart
04:48 Lab Architecture & Multi-Vendor Topology
06:04 Config Files & Syntax Walkthrough
08:43 Packet Walk 1: Normal Primary Encrypted Flow
10:19 Packet Walk 2: Silent ISP Cut & BFD Failover
11:59 Live Lab: Identity, Underlay & Dual-Tunnel Build
13:59 Live Proof: Encrypted Wire Capture & Silent Failover
16:12 Live Troubleshooting & Hitless Automatic Failback
18:23 Live Audit Portal: Failover Metrics & Wire Proof
19:58 Knowledge Check: Five Questions
22:57 Summary & Next Steps

Check out our Udemy classes at https://www.udemy.com/user/ccai/ — and at https://techtohire.com we offer consulting services; please send a request if you need help and we will get back to you as soon as possible!

## Contents

- configs/isp-routers.txt
- configs/vyos-branch-wireguard.txt
- configs/vyos-hq-wireguard.txt
- demo-walkthrough.md
- gns3/topology.json
- gns3/topology.svg
- gns3/wireguard-vyos-site-to-site-vpn-failover-lab.gns3project
- scripts/audit_portal.py
- scripts/build_gns3_lab.py
- scripts/measure_vpn_failover.py
- scripts/run_demo_steps.sh
- scripts/setup_lab.py
- scripts/verify.py
- wireguard-vyos-site-to-site-vpn-failover-lab-chapters.txt
- wireguard-vyos-site-to-site-vpn-failover-lab-youtube-description.txt

These files accompany the video on the Network Technician channel.
