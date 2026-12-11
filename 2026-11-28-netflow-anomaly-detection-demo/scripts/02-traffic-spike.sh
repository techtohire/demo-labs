#!/usr/bin/env bash
# Pattern 2: Short high-rate traffic spike from lab-client (192.0.2.10) to lab-web (10.198.51.10:5201)
set -euo pipefail
echo "[pattern-2] Running 10-second iperf3 burst (4 parallel streams, 25 Mbps) to 10.198.51.10..."
iperf3 -c 10.198.51.10 -p 5201 -t 10 -P 4 -b 25M
echo "[pattern-2] Traffic spike complete."
