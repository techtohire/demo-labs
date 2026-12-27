# Zero-Trust AI Agent Policy Gateway, Prompt-Injection Shield & Kill Switch with Microsoft AGT

Watch the demo: https://www.youtube.com/watch?v=KNr5tEnMtHk

## Overview

Hands-on GNS3 live lab walkthrough covering AI Defensive Security with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/microsoft/agent-governance-toolkit

This 6-node GNS3 lab deploys Microsoft's agent-governance-toolkit v4.1.0 behind a mandatory hairpin firewall to enforce four zero-trust gates — network hairpin enforcement, Ed25519 DID verification, prompt-injection detection, and a scoped capability gate with an emergency KillSwitch and Merkle AuditChain — before any AI agent command can reach the protected Core-Router-API. Verification passed 6/6 checks.

## Contents

- `scripts/` — GNS3 lab build, setup, and verification scripts
  - `scripts/build_gns3_lab.py`
  - `scripts/setup_lab.py`
  - `scripts/verify.py`
- `configs/` — governance gateway and protected core router API
  - `configs/agt_gateway.py`
  - `configs/core_router_api.py`
- `gns3/` — GNS3 project and topology files
  - `gns3/microsoft-agent-governance-toolkit-zero-trust-ai-gateway-lab.gns3`
  - `gns3/microsoft-agent-governance-toolkit-zero-trust-ai-gateway-lab.gns3project`
  - `gns3/topology.json`
  - `gns3/topology.png`
  - `gns3/topology.svg`
- `demo-walkthrough.md` — step-by-step lab walkthrough
- `microsoft-agent-governance-toolkit-zero-trust-ai-gateway-lab-chapters.txt` — video chapters
- `microsoft-agent-governance-toolkit-zero-trust-ai-gateway-lab-youtube-description.txt` — video description text

These files accompany the video on the Network Technician channel.
