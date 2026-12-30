# ControlPlane Kubesec Quantitative Risk-Scoring K8s Admission Gate

Watch the demo: https://www.youtube.com/watch?v=nWS_sP_HQ04

## Overview

GNS3 Live Masterclass #198 — Kubesec Risk-Scoring K8s Gate

Hands-on GNS3 live lab walkthrough covering SecOps with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/controlplaneio/kubesec

Chapters:
00:00 Intro: ControlPlane Kubesec v2.15.0 Quantitative Risk-Scoring Kubernetes Admission Gate
02:37 Core Concepts & Jargon Demystified: Kubesec Risk Scoring, Critical Penalties (-78), Hardening Floor (+5) & Offline Schemas
05:11 4-Node Segmented Air-Gapped Kubesec Quantitative Risk-Scoring Gate Topology
06:32 Hop-by-Hop Walk #1: Direct API Drop & Score +10 Hardened Pod Applied (HTTP 200)
07:49 Hop-by-Hop Walk #2: Score -78 Critical & Score 0 Bare Default Blocked (HTTP 403) — Clean Audit
09:02 Config Files & Syntax Walkthrough: edge-fw-iptables.sh & kubesec_gate.py
10:54 Live GNS3 CLI #1: Forced Hairpin Firewall Rules & Live Prometheus + Grafana OSS Install
12:36 Live GNS3 CLI #2: Direct K8s Bypass Timeout & Score +10 Hardened Pod Applied (HTTP 200)
13:26 Live GNS3 CLI #3: Score -78 & Score 0 Blocked (403) + Gate Stats & Production Ledger Audit
14:53 Live Light-Theme Web GUIs: Prometheus Scrape Targets & Grafana OSS Kubesec Risk-Scoring Dashboard
16:26 Knowledge Check Quiz: Test Your ControlPlane Kubesec Risk-Scoring Gate Mastery
18:47 Enterprise Kubesec Risk-Scoring Blueprint, Key Takeaways & Next Steps

## Contents

- `README.md` — this file
- `demo-walkthrough.md` — step-by-step walkthrough of the demo
- `kubesec-risk-scoring-admission-gate-chapters.txt` — video chapter timestamps
- `kubesec-risk-scoring-admission-gate-youtube-description.txt` — the video description text
- `scripts/` — build_gns3_lab.py, setup_lab.py, verify.py
- `configs/` — edge-fw-iptables.sh, kubesec_gate.py, prod_k8s_receiver.py
- `gns3/` — kubesec-risk-scoring-admission-gate.gns3, topology.json

These files accompany the video on the Network Technician channel.
