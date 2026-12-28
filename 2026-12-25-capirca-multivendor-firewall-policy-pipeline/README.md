# Google Capirca Multi-Vendor Declarative Firewall Policy-as-Code Pipeline Lab

Watch the demo: https://www.youtube.com/watch?v=8l6w8wsvpKE

## Overview

GNS3 Live Masterclass #78 — Google Capirca Firewall Policy-as-Code & Grafana

Hands-on GNS3 live lab walkthrough covering Network Automation with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/google/capirca
Full Networking, Routing, Automation & Security Courses on Udemy: https://www.udemy.com/user/ccai/
Consulting Services (Need help? Send a request and we'll get back to you ASAP): https://techtohire.com
Engineering Guides & About: https://www.techtohire.com/about

Chapters:
00:00 Intro: Google Capirca Multi-Vendor Firewall Policy-as-Code & Live Grafana Masterclass
02:26 Core Concepts & Jargon Demystified: Policy-as-Code, Capirca .pol/.net/.svc, Multi-Vendor ACLs & Default-Deny!
05:01 3-Zone Policy-as-Code Architecture (Policy-Compiler → Edge-FRR-FW → DMZ-Services & WAN)
06:06 Hop-by-Hop Walk #1: Phase 1 Multi-Vendor Compile, Pinned SSHv2 Push & Selective Enforcement!
07:14 Hop-by-Hop Walk #2: Phase 2 Declarative Diff Opens :8443 While DB :5432 Stays Blocked!
08:24 Config Files Line-by-Line Walkthrough: NETWORK.net, SERVICES.svc, edge_dmz_phase1.pol, compile_and_deploy.py & prometheus.yml!
11:13 Live Terminal #1: Real Internet Install of Google Capirca & Declarative Policy Inspection!
12:21 Live Terminal #2: Supporting Stack — Capirca Exporter (:9178), Prometheus v3.2.1 & Grafana OSS!
13:48 Live Terminal #3: Phase 1 — Multi-Vendor Compile (IOS + iptables), SSHv2 Deploy & Live Probes!
15:00 Live Terminal #4: Phase 2 — Declarative Diff Opens :8443 Live While Postgres :5432 Stays Blocked!
16:06 Live Light-Theme Google Chrome Web GUI Tour: Prometheus (:9090) & Grafana OSS (:3000)!
17:57 Knowledge Check Quiz: Test Your Google Capirca & Firewall Policy-as-Code Mastery!
19:33 Enterprise Firewall Policy-as-Code Blueprint, Replication Kit & Udemy / TechToHire Resources

Check out our Udemy classes at https://www.udemy.com/user/ccai/ — and at https://techtohire.com we offer consulting services; please send a request if you need help and we will get back to you as soon as possible!

## Contents

- `README.md`
- `capirca-multivendor-firewall-policy-pipeline-chapters.txt`
- `capirca-multivendor-firewall-policy-pipeline-youtube-description.txt`
- `configs/compile_and_deploy.py`
- `configs/def/NETWORK.net`
- `configs/def/SERVICES.svc`
- `configs/dmz_services.py`
- `configs/pol/edge_dmz_phase1.pol`
- `configs/pol/edge_dmz_phase2.pol`
- `demo-walkthrough.md`
- `gns3/capirca-multivendor-firewall-policy-pipeline.gns3`
- `gns3/capirca-multivendor-firewall-policy-pipeline.gns3project`
- `gns3/topology.json`
- `gns3/topology.png`
- `scripts/build_gns3_lab.py`
- `scripts/setup_lab.py`
- `scripts/verify.py`

These files accompany the video on the Network Technician channel.
