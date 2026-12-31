# Vegeta Routed eBGP WAN SLA & Rate-Limit Benchmarking

Watch the demo: https://www.youtube.com/watch?v=YlW7PbcQzE4

## Overview

Hands-on GNS3 live lab walkthrough covering Network Monitoring with full automated verification and wire packet capture proof. A 5-node routed FRR eBGP (AS 65301 ↔ AS 65302) GNS3 lab using tsenart/vegeta v12.13.0 for constant-rate HTTP SLA latency percentile monitoring (p50/p95/p99), live tc netem WAN latency breach detection, and API token-bucket rate-limit (HTTP 429) validation.

Upstream GitHub Repository: https://github.com/tsenart/vegeta

## Contents

- `demo-walkthrough.md` — recording walkthrough steps for the lab
- `vegeta-bgp-wan-sla-rate-limit-benchmark-chapters.txt` — video chapter timestamps
- `vegeta-bgp-wan-sla-rate-limit-benchmark-youtube-description.txt` — the video description text
- `scripts/` — `build_gns3_lab.py`, `setup_lab.py`, `verify.py`
- `configs/` — `prod_api.py`, `r1-arista-edge.eos`, `r1-frr.conf`, `r1-iptables.sh`, `r2-bird.conf`, `r2-frr.conf`
- `gns3/` — `topology.json`, `topology.png`, `vegeta-bgp-wan-sla-rate-limit-benchmark.gns3`, `vegeta-bgp-wan-sla-rate-limit-benchmark.gns3project`

These files accompany the video on the Network Technician channel.
