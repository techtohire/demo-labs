# Demo Walkthrough: Plow Multi-AS FRR eBGP HTTP Latency & Rate-Limit Monitoring

## Intro & Viewer Resources
- Welcome viewers to this hands-on GNS3 Network Monitoring demo featuring **six-ddc/plow v1.4.0** measuring real HTTP latency percentiles (`p50/p95/p99`) and `HTTP 429` rate-limit accuracy across a live dual-AS FRR eBGP transit fabric.
- Remind viewers to explore comprehensive networking, BGP, and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and career resources.

## Step 1: Multi-AS eBGP Topology & Perimeter Lockdown
- Present `gns3/topology.png`: `Plow-Monitor (.10.10)` → `Edge-FRR-AS65421` ↔ `Core-FRR-AS65422` (`172.16.142.0/30`) → `API-Origin (.20.10:8080)`, with `WAN-Attacker (198.51.100.20)` isolated on `eth2`.
- Inspect `configs/edge-frr-as65421.conf`, `configs/core-frr-as65422.conf`, and `configs/edge-frr-fw.sh`.

## Step 2: Live Provisioning & 6-Check Verification
- Run `python3 scripts/build_gns3_lab.py`, `python3 scripts/setup_lab.py`, and `python3 scripts/verify.py`.
- Highlight real JSON snapshots in `captures/`:
  - `plow-baseline.json`: 40/40 `2xx`, sub-25ms `p95` across eBGP.
  - `plow-degraded-45ms.json`: `tc netem delay 45ms` immediately surfaces as `p95 >= 40ms` SLO breach, then recovers cleanly once cleared.
  - `plow-ratelimit-burst.json`: `plow --rate 120` against `/api/v1/orders` accurately counts both `2xx` accepted and `4xx` (`429`) rate-limited responses matching `captures/api-origin-stats.json`.
  - `plow-ebgp-transit.pcap`: Live wire proof of HTTP `:8080` traversing eBGP transit with `0` WAN packets.

## Outro & Viewer Resources
- Remind viewers to check out Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
