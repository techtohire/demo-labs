# Yelp detect-secrets 1.5.0 Forced DevSecOps Secret-Scanning Push Gate

Watch the demo: https://www.youtube.com/watch?v=zYJu_emcZo4

## Overview

GNS3 Live Masterclass #184 — Yelp detect-secrets DevSecOps Push Gate

Hands-on GNS3 live lab walkthrough covering Open-Source Security Tools with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/Yelp/detect-secrets

## Contents

- `scripts/` — GNS3 lab build, setup, and verification scripts
  - `scripts/build_gns3_lab.py`
  - `scripts/setup_lab.py`
  - `scripts/verify.py`
- `configs/` — SecretGate proxy, production Git registry, and edge firewall
  - `configs/edge-firewall.sh`
  - `configs/prod_git_registry.py`
  - `configs/secretgate_proxy.py`
- `gns3/` — GNS3 project and topology files
  - `gns3/detect-secrets-egress-push-gate.gns3`
  - `gns3/detect-secrets-egress-push-gate.gns3project`
  - `gns3/topology.json`
  - `gns3/topology.png`
- `demo-walkthrough.md` — step-by-step lab walkthrough
- `detect-secrets-egress-push-gate-chapters.txt` — video chapters
- `detect-secrets-egress-push-gate-youtube-description.txt` — video description text

These files accompany the video on the Network Technician channel.
