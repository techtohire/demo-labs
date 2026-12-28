# Headscale v0.29.9 Self-Hosted Mesh Control Plane, HuJSON ACLs & Perimeter Shield Lab

Watch the demo: https://www.youtube.com/watch?v=GfIrXdkMRgk

## Overview

Watch real, un-doctored GNS3 device screens and real Google Chrome Web GUIs as we install Headscale v0.29.9, Prometheus v3.2.1 (:9091), and Grafana OSS v11.5.2 (:3000) live from the internet! Mint single-use ephemeral pre-auth keys via Bearer API, enforce database-backed HuJSON tag ACLs (tag:netops -> tag:routers:22 & tag:secops -> tag:routers:9100), inspect live Prometheus & Grafana API/401 security telemetry in Chrome, prove Edge-FRR-FW drops WAN :9090 metrics & :50443 gRPC cold, and test your knowledge with a 3-question Quiz!

## Contents

- `scripts/` — build_gns3_lab.py, setup_lab.py, verify.py
- `configs/` — acl-policy.hujson, derp.yaml, edge-firewall.sh, headscale-config.yaml
- `gns3/` — headscale-mesh-control-plane-acl-shield.gns3, headscale-mesh-control-plane-acl-shield.gns3project, topology.json, topology.png
- `README.md` (this file)
- `demo-walkthrough.md`
- `headscale-mesh-control-plane-acl-shield-chapters.txt`
- `headscale-mesh-control-plane-acl-shield-youtube-description.txt`

These files accompany the video on the Network Technician channel.
