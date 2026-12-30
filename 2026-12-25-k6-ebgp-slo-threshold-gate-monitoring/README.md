# Grafana k6 eBGP Multi-AS SLO Threshold Gate Monitoring

Watch the demo: https://www.youtube.com/watch?v=ZSzjxoCks08

## Overview

Hands-on GNS3 live lab walkthrough covering Network Monitoring with full automated verification and wire packet capture proof. In this 5-node FRR eBGP (AS 65351 / AS 65352) GNS3 lab, grafana/k6 v2.4.0 executes SLO threshold checks (configs/slo-check.js) across the routed network, proving a baseline pass (exit 0), a 55 ms tc netem latency breach (exit 99), a 25% HTTP 503 error-budget breach (exit 99), and full recovery (exit 0).

## Contents

- `configs/` — prod-api-service.py, r1-frr.conf, r1-iptables.sh, r2-frr.conf, slo-check.js
- `gns3/` — k6-ebgp-slo-threshold-gate-monitoring.gns3, k6-ebgp-slo-threshold-gate-monitoring.gns3project, topology.json, topology.png
- `scripts/` — build_gns3_lab.py, setup_lab.py, verify.py
- `demo-walkthrough.md`
- `k6-ebgp-slo-threshold-gate-monitoring-chapters.txt`
- `k6-ebgp-slo-threshold-gate-monitoring-youtube-description.txt`

These files accompany the video on the Network Technician channel.
