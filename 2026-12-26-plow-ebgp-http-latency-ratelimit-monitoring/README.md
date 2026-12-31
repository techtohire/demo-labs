# Plow Multi-AS FRR eBGP HTTP Latency & Rate-Limit Monitoring

Watch the demo: https://www.youtube.com/watch?v=aYJusGPaWV4

## Overview

GNS3 Live Masterclass #250 — BIRD 2.14 ↔ Cisco IOSv + Plow Built-In Web UI

Hands-on GNS3 live lab walkthrough covering Network Monitoring with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/six-ddc/plow

The lab builds a dual-AS FRR eBGP topology (AS 65421 ↔ AS 65422, with BIRD and Cisco IOSv), benchmarks baseline HTTP p50/p95/p99 latency and RPS with Plow across eBGP transit, injects a 45ms netem impairment to trigger an SLO breach, and bursts a rate-limited endpoint to verify HTTP 429 enforcement, with live results in Plow's built-in web UI.

## Contents

- `scripts/` — build_gns3_lab.py, setup_lab.py, verify.py
- `configs/` — api-origin-server.py, core-cisco-ios.cfg, core-frr-as65422.conf, edge-bird-as65421.conf, edge-frr-as65421.conf, edge-frr-fw.sh
- `gns3/` — plow-ebgp-http-latency-ratelimit-monitoring.gns3, plow-ebgp-http-latency-ratelimit-monitoring.gns3project, topology.json, topology.png, topology.svg
- `demo-walkthrough.md` — the step-by-step lab walkthrough
- `plow-ebgp-http-latency-ratelimit-monitoring-chapters.txt` — video chapters
- `plow-ebgp-http-latency-ratelimit-monitoring-youtube-description.txt` — the video description text

These files accompany the video on the Network Technician channel.
