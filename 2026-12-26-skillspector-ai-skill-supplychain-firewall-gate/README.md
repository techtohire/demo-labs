# NVIDIA SkillSpector AI Agent Skill Supply-Chain Inspection Gate

Watch the demo: https://www.youtube.com/watch?v=TwmoGkeg564

## Overview

GNS3 Live Masterclass #142 — NVIDIA SkillSpector AI Supply-Chain Gate

Hands-on GNS3 live lab walkthrough covering AI Defensive Security with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/NVIDIA/SkillSpector
Full Networking, Routing, Automation & Security Courses on Udemy: https://www.udemy.com/user/ccai/
Engineering Guides & Career Mentorship: https://www.techtohire.com/about

Chapters:
00:00 Intro: Securing AI Agent Skill Supply Chains with NVIDIA SkillSpector in GNS3
02:29 5-Node Zero-Trust GNS3 Topology (Agent LAN → Hairpin FW → SkillSpector DMZ → Skill Registry & Blocked WAN)
03:48 Hop-by-Hop Walk #1: Clean AI Skill Hairpin Inspection & Verified SAFE Delivery!
05:26 Hop-by-Hop Walk #2: Direct Bypass Drop, WAN Block & Poisoned Skill Quarantine (HTTP 403)!
07:33 Why AI Agent Skills Are a High-Risk Supply-Chain Attack Surface
08:45 Zero-Trust Hairpin Firewall Policy Walkthrough (configs/edge-frr-fw.sh)
09:50 Inline NVIDIA SkillSpector v2.14.0 Proxy Engine Walkthrough (configs/skillspector-gate.py)
10:59 Dissecting the 3 Real Poisoned AI Skills & SkillSpector's Exact Findings
12:33 Automated Lab Provisioning & Portable Runtime Staging (build_gns3_lab.py + setup_lab.py)
13:42 Live Verification Checks 1–3: Bypass Blocked, Clean Skills SAFE & Reverse Shell Quarantined!
14:49 Live Verification Checks 4–6: 100/100 Prompt Injection Block, SOC /alerts & 17.2 KB PCAP Proof!
16:04 Knowledge Check: Test Your Understanding (3 Exam-Style AI Supply-Chain Security Questions)
18:57 Enterprise AI Skill Security Blueprint, Lab Replication & Outro

Check out our full Udemy catalog at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about!

## Contents

- `README.md`
- `configs/edge-frr-fw.sh`
- `configs/skill-registry-origin.py`
- `configs/skillspector-gate.py`
- `demo-walkthrough.md`
- `gns3/skillspector-ai-skill-supplychain-firewall-gate.gns3`
- `gns3/skillspector-ai-skill-supplychain-firewall-gate.gns3project`
- `gns3/topology.json`
- `gns3/topology.png`
- `gns3/topology.svg`
- `scripts/build_gns3_lab.py`
- `scripts/setup_lab.py`
- `scripts/verify.py`
- `skillspector-ai-skill-supplychain-firewall-gate-chapters.txt`
- `skillspector-ai-skill-supplychain-firewall-gate-youtube-description.txt`

These files accompany the video on the Network Technician channel.
