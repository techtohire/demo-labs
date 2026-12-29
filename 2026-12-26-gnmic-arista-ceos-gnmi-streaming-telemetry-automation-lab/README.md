# Real Arista cEOS 4.37.0F OpenConfig gNMI Automation & Streaming Telemetry to Prometheus with openconfig/gnmic

Watch the demo: https://www.youtube.com/watch?v=izLlaLveN3M

## Overview

Hands-on GNS3 live lab walkthrough covering Network Automation with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/openconfig/gnmic

This 7-node GNS3 lab runs two real Arista cEOS 4.37.0F switches behind an out-of-band gNMI firewall and proves end-to-end OpenConfig gNMI automation with gnmic: YANG capability discovery, declarative gnmic set/get configuration, and real-time streaming telemetry into Prometheus, with live wire packet capture proof. Verification passed 6/6 checks.

## Contents

- `scripts/` — GNS3 lab build, setup, and verification scripts
  - `scripts/build_gns3_lab.py`
  - `scripts/setup_lab.py`
  - `scripts/verify.py`
- `configs/` — cEOS switch configs, gnmic subscription, and Prometheus configuration
  - `configs/ceos-leaf1.cfg`
  - `configs/ceos-leaf2.cfg`
  - `configs/gnmic-subscribe.yaml`
  - `configs/prometheus.yml`
- `gns3/` — GNS3 project and topology files
  - `gns3/gnmic-arista-ceos-gnmi-streaming-telemetry-automation-lab.gns3`
  - `gns3/gnmic-arista-ceos-gnmi-streaming-telemetry-automation-lab.gns3project`
  - `gns3/topology.json`
  - `gns3/topology.png`
  - `gns3/topology.svg`
- `demo-walkthrough.md` — step-by-step lab walkthrough
- `gnmic-arista-ceos-gnmi-streaming-telemetry-automation-lab-chapters.txt` — video chapters
- `gnmic-arista-ceos-gnmi-streaming-telemetry-automation-lab-youtube-description.txt` — video description text

These files accompany the video on the Network Technician channel.
