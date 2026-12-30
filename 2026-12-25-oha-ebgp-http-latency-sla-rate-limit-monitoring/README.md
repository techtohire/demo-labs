# hatoo/oha Routed FRR eBGP HTTP Latency SLA & Rate-Limit Monitoring

Watch the demo: https://www.youtube.com/watch?v=2bY-j_9Y0Mc

## Overview

GNS3 Live Masterclass #202 — Arista cEOS eBGP + hatoo/oha + VictoriaMetrics vmui

Hands-on GNS3 live lab walkthrough covering Network Monitoring with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/hatoo/oha

The lab builds a 5-node multi-vendor eBGP topology (FRR ↔ Arista cEOS), benchmarks HTTP latency with hatoo/oha across the routed path, injects a tc netem latency spike and an HTTP 429 burst, and watches the SLA impact and recovery live in VictoriaMetrics vmui.

## Contents

- `scripts/` — build_gns3_lab.py, setup_lab.py, verify.py
- `configs/` — prod-api-server.py, r1-frr.conf, r1-iptables.sh, r2-arista-bgp.eos, r2-frr.conf, vm-scrape.yml
- `gns3/` — oha-ebgp-http-latency-sla-rate-limit-monitoring.gns3, oha-ebgp-http-latency-sla-rate-limit-monitoring.gns3project, topology.json, topology.png, topology.svg
- `demo-walkthrough.md` — the step-by-step lab walkthrough
- `oha-ebgp-http-latency-sla-rate-limit-monitoring-chapters.txt` — video chapters
- `oha-ebgp-http-latency-sla-rate-limit-monitoring-youtube-description.txt` — the video description text

These files accompany the video on the Network Technician channel.
