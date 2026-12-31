# NVIDIA garak LLM Vulnerability Scanning — Reproducing & Refuting Every Finding Live

Watch the demo: https://www.youtube.com/watch?v=VTNVrA0JKsE

## Overview

Open-Source AI Tools — NVIDIA garak v0.18.0 Red-Team Triage (OPNsense 26.7 + Cisco IOSv)

Hands-on GNS3 live lab walkthrough covering Open-Source AI Tools with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/NVIDIA/garak

Chapters:
00:00 Intro: Why Reproduce-or-Refute Triage Matters
02:47 Core Concepts & Jargon Flowchart
05:08 3-Zone Enterprise AI Architecture
06:10 Config Files & Probe Setup Walkthrough
08:03 Packet Walk 1: Confirmed True Positive Exploit Path
09:17 Packet Walk 2: Refuted False Positive & Hardened Isolation
10:13 Live Lab: Baseline Identity & NVIDIA garak Scan
11:58 Live Triage: Reproduce Two True Positives, Refute One False Positive
14:43 Live Hardening, Re-Scan, Troubleshooting & Rollback
16:50 Native garak HTML Report & Triage Matrix
18:05 Knowledge Check: Five Questions
20:42 Summary & Next Steps

## Contents

- demo-walkthrough.md
- garak-llm-redteam-findings-reproduced-refuted-lab-chapters.txt
- garak-llm-redteam-findings-reproduced-refuted-lab-youtube-description.txt
- scripts/build_gns3_lab.py
- scripts/run_demo_steps.sh
- scripts/setup_lab.py
- scripts/triage_portal.py
- scripts/verify.py
- configs/core-router-target.cfg
- configs/garak_rest.json
- configs/garak_run.yaml
- configs/netops_llm_api.py
- configs/opnsense-ai-fw-policy.json
- gns3/garak-llm-redteam-findings-reproduced-refuted-lab.gns3project
- gns3/topology.json
- gns3/topology.svg

These files accompany the video on the Network Technician channel.
