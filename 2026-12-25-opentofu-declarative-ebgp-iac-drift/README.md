# OpenTofu Declarative eBGP Fabric Provisioning & Live Drift Remediation

Watch the demo: https://www.youtube.com/watch?v=lGGGH3BSJvo

## Overview

GNS3 Live Masterclass #30 — OpenTofu v1.13.13 Declarative eBGP & Drift

Hands-on GNS3 live lab walkthrough covering Network Automation with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/opentofu/opentofu
Full Networking, Routing, Automation & Security Courses on Udemy: https://www.udemy.com/user/ccai/
Consulting Services (Need help? Send a request and we'll get back to you ASAP): https://techtohire.com
Engineering Guides & About: https://www.techtohire.com/about

Chapters:
00:00 Intro: OpenTofu v1.13.13 Declarative eBGP Fabric IaC, Drift & Grafana Masterclass
02:28 Core Concepts & Jargon Demystified: IaC, HCL, Drift, eBGP, ASN, RFC 8212 & TSDB!
06:13 Live-NAT IaC & eBGP Fabric Topology (IaC-OpenTofu → Mgmt-Switch → FRR-Router-A & B)
07:33 Hop-by-Hop Walk #1: Declarative tofu apply Provisions AS 65301 ↔ AS 65302 eBGP Peering!
09:02 Hop-by-Hop Walk #2: Rogue Manual CLI Shutdown Drift → Detection → tofu apply -replace Self-Heal!
10:36 Config Files Line-by-Line Walkthrough: main.tf, FRR BGP vtysh Commands & prometheus.yml!
16:46 Live GNS3 Device: Real Internet Install of OpenTofu v1.13.13 & Declarative eBGP Fabric Apply
21:25 Live GNS3 Device: Real Internet Install of Supporting Prometheus v3.2.1 & Grafana OSS v11.5.2
26:28 Live GNS3 Outage: Verifying Established eBGP, Then Injecting Unauthorized Manual vtysh Drift!
28:43 Live GNS3 Self-Heal: Targeted tofu apply -replace Restores Established eBGP & Canonical Intent!
30:54 Real Chrome Web GUI: Prometheus Scrape Target & Grafana Live Apply → Drift → Self-Heal Curve!
32:14 Knowledge Check Quiz: Test Your OpenTofu, Declarative eBGP & Drift Remediation Mastery!
34:04 Enterprise Declarative Network IaC Blueprint, Replication Kit & Udemy/TechToHire Resources

Check out our Udemy classes at https://www.udemy.com/user/ccai/ — and at https://techtohire.com we offer consulting services; please send a request if you need help and we will get back to you as soon as possible!

## Contents

- `README.md`
- `configs/frr_netconf_api.py`
- `configs/main.tf`
- `demo-walkthrough.md`
- `gns3/opentofu-declarative-ebgp-iac-drift.gns3`
- `gns3/opentofu-declarative-ebgp-iac-drift.gns3project`
- `gns3/topology.json`
- `gns3/topology.png`
- `gns3/topology.svg`
- `opentofu-declarative-ebgp-iac-drift-chapters.txt`
- `opentofu-declarative-ebgp-iac-drift-youtube-description.txt`
- `scripts/build_gns3_lab.py`
- `scripts/setup_lab.py`
- `scripts/verify.py`

These files accompany the video on the Network Technician channel.
