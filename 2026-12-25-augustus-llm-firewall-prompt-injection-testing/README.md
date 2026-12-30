# Praetorian Augustus Automated LLM Firewall & Prompt-Injection Validation

Watch the demo: https://www.youtube.com/watch?v=XEFqMmMK_Sk

## Overview

GNS3 Live Masterclass #179 — Praetorian Augustus v0.17.1 LLM Firewall Validation

Hands-on GNS3 live lab walkthrough covering AI Defensive Security with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/praetorian-inc/augustus

## Contents

- `scripts/` — GNS3 lab build, setup, and verification scripts
  - `scripts/build_gns3_lab.py`
  - `scripts/setup_lab.py`
  - `scripts/verify.py`
- `configs/` — firewall, LLM server, and guardrail gateway configuration
  - `configs/edge-iptables.sh`
  - `configs/internal-llm-server.py`
  - `configs/llm-guardrail-gateway.py`
- `gns3/` — GNS3 project and topology files
  - `gns3/augustus-llm-firewall-prompt-injection-testing.gns3`
  - `gns3/augustus-llm-firewall-prompt-injection-testing.gns3project`
  - `gns3/topology.json`
  - `gns3/topology.png`
  - `gns3/topology.svg`
- `demo-walkthrough.md` — step-by-step lab walkthrough
- `augustus-llm-firewall-prompt-injection-testing-chapters.txt` — video chapters
- `augustus-llm-firewall-prompt-injection-testing-youtube-description.txt` — video description text

These files accompany the video on the Network Technician channel.
