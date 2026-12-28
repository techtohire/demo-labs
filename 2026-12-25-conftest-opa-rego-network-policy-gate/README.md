# OPA Conftest v0.71.1 Rego Policy-as-Code Network & Router Config Audit Gate Lab

Watch the demo: https://www.youtube.com/watch?v=Le0WYorcnto

## Overview

GNS3 Live Masterclass #79 — OPA Conftest v0.71.1 Rego Policy Gate & Grafana

Hands-on GNS3 live lab walkthrough covering Network Security with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/open-policy-agent/conftest
Full Networking, Routing, Automation & Security Courses on Udemy: https://www.udemy.com/user/ccai/
Consulting Services (Need help? Send a request and we'll get back to you ASAP): https://techtohire.com
Engineering Guides & About: https://www.techtohire.com/about

Chapters:
00:00 Intro: OPA Conftest v0.71.1 Rego v1 Network Policy Audit Gate & Live Grafana Masterclass
02:18 Core Concepts & Jargon Demystified: OPA, Rego v1, Conftest, BGP GTSM (TTL Security), SNMPv3 & CI Gates!
04:53 3-Zone Policy-Gate Architecture (Policy-Auditor → Mgmt-FRR-FW → Router-Config-Agent & WAN)
05:56 Hop-by-Hop Walk #1: Perimeter Lockdown, Auth Guard & Phase 1 Catches 4/4 Rego Violations!
07:09 Hop-by-Hop Walk #2: Hardened Remediation Push, 0-Violation Pass & Live Grafana Crossover!
08:18 Config Files Line-by-Line Walkthrough: network_security.rego, hardened_config.json, mgmt-firewall.sh & prometheus.yml!
11:13 Live Terminal #1: Real Internet Install of OPA Conftest v0.71.1 & Rego v1 Policy Walkthrough!
12:25 Live Terminal #2: Supporting Stack — Conftest Exporter (:9179), Prometheus v3.2.1 & Grafana!
13:50 Live Terminal #3: Phase 1 — Unauth HTTP 401 + OPA Conftest Catches 4/4 Rego Violations!
14:52 Live Terminal #4: Phase 2 — Hardened Remediation Push & OPA Conftest Confirms 0 Failures!
15:59 Live Light-Theme Google Chrome Web GUI Tour: Prometheus (:9090) & Grafana OSS (:3000)!
17:38 Knowledge Check Quiz: Test Your OPA Conftest, Rego v1 & Network Policy Gate Mastery!
19:12 Enterprise OPA Policy-as-Code Blueprint, Replication Kit & Udemy / TechToHire Resources

Check out our Udemy classes at https://www.udemy.com/user/ccai/ — and at https://techtohire.com we offer consulting services; please send a request if you need help and we will get back to you as soon as possible!

## Contents

- `README.md`
- `configs/hardened_config.json`
- `configs/mgmt-firewall.sh`
- `configs/policy/network_security.rego`
- `configs/router_config_agent.py`
- `conftest-opa-rego-network-policy-gate-chapters.txt`
- `conftest-opa-rego-network-policy-gate-youtube-description.txt`
- `demo-walkthrough.md`
- `gns3/conftest-opa-rego-network-policy-gate.gns3`
- `gns3/conftest-opa-rego-network-policy-gate.gns3project`
- `gns3/topology.json`
- `gns3/topology.png`
- `scripts/build_gns3_lab.py`
- `scripts/setup_lab.py`
- `scripts/verify.py`

These files accompany the video on the Network Technician channel.
