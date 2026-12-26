# Trippy 0.13.0 Multi-Hop eBGP Path Monitoring, tc netem Fault Isolation & Segmented Probe Control Plane

Watch the demo: https://www.youtube.com/watch?v=YpQ2fimq_vY

## Overview

GNS3 Live Masterclass #89 — Trippy Multi-Hop BGP Diagnostics

Hands-on GNS3 live lab walkthrough covering Network Monitoring with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/fujiapple852/trippy

This lab builds a 5-node FRR eBGP routed fabric in GNS3, runs Trippy multi-hop ICMP and TCP/8080 traces to baseline a healthy 3-hop path, injects live tc netem transit degradation and isolates it to the exact hop, then verifies SLO recovery and wire-level proof.

## Contents

- `README.md`
- `demo-walkthrough.md`
- `trippy-multi-hop-bgp-path-diagnostics-chapters.txt`
- `trippy-multi-hop-bgp-path-diagnostics-youtube-description.txt`
- `scripts/build_gns3_lab.py`
- `scripts/setup_lab.py`
- `scripts/verify.py`
- `configs/app_server.py`
- `configs/r1-bgp.conf`
- `configs/r1-firewall.sh`
- `configs/r2-bgp.conf`
- `configs/trippy_slo_audit.py`
- `gns3/topology.json`
- `gns3/topology.png`
- `gns3/trippy-multi-hop-bgp-path-diagnostics.gns3`
- `gns3/trippy-multi-hop-bgp-path-diagnostics.gns3project`

These files accompany the video on the Network Technician channel.
