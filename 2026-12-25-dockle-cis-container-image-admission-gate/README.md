# GoodwithTech Dockle Air-Gapped CIS Container Image Admission Gate

Watch the demo: https://www.youtube.com/watch?v=pO8ncc_EuI8

## Overview

GNS3 Live Masterclass #186 — GoodwithTech Dockle CIS Container Gate

Hands-on GNS3 live lab walkthrough covering Open-Source Security Tools with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/goodwithtech/dockle

## Contents

- `scripts/` — GNS3 lab build, setup, and verification scripts
  - `scripts/build_gns3_lab.py`
  - `scripts/setup_lab.py`
  - `scripts/verify.py`
- `configs/` — Dockle gate, test image builder, production registry, and edge firewall
  - `configs/dockle-gate.py`
  - `configs/edge-iptables.sh`
  - `configs/make-test-images.py`
  - `configs/prod-registry.py`
- `gns3/` — GNS3 project and topology files
  - `gns3/dockle-cis-container-image-admission-gate.gns3`
  - `gns3/dockle-cis-container-image-admission-gate.gns3project`
  - `gns3/topology.json`
  - `gns3/topology.png`
  - `gns3/topology.svg`
- `demo-walkthrough.md` — step-by-step lab walkthrough
- `dockle-cis-container-image-admission-gate-chapters.txt` — video chapters
- `dockle-cis-container-image-admission-gate-youtube-description.txt` — video description text

These files accompany the video on the Network Technician channel.
