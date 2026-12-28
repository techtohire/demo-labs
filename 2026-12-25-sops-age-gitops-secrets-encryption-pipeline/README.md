# SOPS v3.13.3 + Age v1.4.0 Zero-Cleartext GitOps Secrets Encryption Pipeline

Watch the demo: https://www.youtube.com/watch?v=oH5Th3Yz_1o

## Overview

GNS3 Live Masterclass #71 — SOPS v3.13.3 + Age v1.4.0 GitOps Secrets & Grafana

Hands-on GNS3 live lab walkthrough covering Open-Source Security Tools with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/getsops/sops
Full Networking, Routing, Automation & Security Courses on Udemy: https://www.udemy.com/user/ccai/
Consulting Services (Need help? Send a request and we'll get back to you ASAP): https://techtohire.com
Engineering Guides & About: https://www.techtohire.com/about

Chapters:
00:00 Intro: SOPS v3.13.3 + Age v1.4.0 Zero-Cleartext GitOps Secrets & Live Grafana Masterclass
02:25 Core Concepts & Jargon Demystified: SOPS, Age (X25519), AES-256-GCM, Envelope Encryption, MAC & GitOps!
05:19 3-Zone GNS3 Architecture (Dev-Workstation → Edge-FRR-FW → GitOps-Artifact-Hub & Prod-Deployer)
06:41 Hop-by-Hop Walk #1: Separation of Duties, Public-Key Encryption & Ciphertext-Only Hub Push!
08:07 Hop-by-Hop Walk #2: Prod Decryption, MAC Tamper Rejection & Live Prometheus/Grafana Proof!
09:28 Config Files Line-by-Line Walkthrough: secrets-template.yaml, edge-firewall.sh, gitops_hub.py & prometheus.yml!
12:31 Live Terminal #1: Real Internet Install of SOPS v3.13.3 + Age v1.4.0 & 0600 Private Keygen!
14:09 Live Terminal #2: Supporting Stack — SOPS Exporter (:9171), Prometheus v3.2.1 & Grafana OSS!
15:56 Live Terminal #3: Dev-Workstation — FW Drop, Public-Key Encrypt, Cannot Decrypt & Hub Push!
17:35 Live Terminal #4: Prod-Deployer — Pull Ciphertext, Private Age Decrypt & MAC Tamper Failure!
19:02 Live Light-Theme Google Chrome Web GUI Tour: Prometheus (:9090) & Grafana OSS (:3000)!
20:51 Knowledge Check Quiz: Test Your SOPS, Age Asymmetric Encryption & MAC Integrity Mastery!
22:47 Enterprise GitOps Secrets Blueprint, Lab Replication Kit & Udemy / TechToHire Resources

Check out our Udemy classes at https://www.udemy.com/user/ccai/ — and at https://techtohire.com we offer consulting services; please send a request if you need help and we will get back to you as soon as possible!

## Contents

- `README.md`
- `configs/edge-firewall.sh`
- `configs/gitops_hub.py`
- `configs/secrets-template.yaml`
- `demo-walkthrough.md`
- `gns3/sops-age-gitops-secrets-encryption-pipeline.gns3`
- `gns3/sops-age-gitops-secrets-encryption-pipeline.gns3project`
- `gns3/topology.json`
- `gns3/topology.png`
- `scripts/build_gns3_lab.py`
- `scripts/setup_lab.py`
- `scripts/verify.py`
- `sops-age-gitops-secrets-encryption-pipeline-chapters.txt`
- `sops-age-gitops-secrets-encryption-pipeline-youtube-description.txt`

These files accompany the video on the Network Technician channel.
