# VictoriaMetrics + vmalert Real-Time Network SecOps & MetricsQL Alerting (GNS3 Lab)

**Category:** Security Operations (SecOps)  
**Upstream Repository:** [VictoriaMetrics/VictoriaMetrics](https://github.com/VictoriaMetrics/VictoriaMetrics) (`18,427★` at discovery • release `v1.159.0`)  
**GNS3 Project Name:** `ag-demo-victoriametrics-secops-metricsql-alerting`

## Overview & Why VictoriaMetrics Is Trending
[VictoriaMetrics](https://github.com/VictoriaMetrics/VictoriaMetrics) is one of the fastest-growing open-source time-series databases and monitoring stacks on GitHub (`18,427★`, actively updated daily). Compared to traditional Prometheus + Alertmanager setups, VictoriaMetrics runs as single static Go binaries (`victoria-metrics-prod` + `vmalert-prod`), delivers up to 10× lower RAM footprint and higher compression, natively scrapes Prometheus targets via `-promscrape.config`, and extends PromQL with **MetricsQL** for high-speed anomaly detection and security telemetry alerting.

In this hands-on GNS3 lab, you deploy a real 3-zone routed enterprise network (`WAN` → `Edge-FRR` → `DMZ` & `SecOps`) and prove how **VictoriaMetrics v1.159.0** + **`vmalert-prod`** detect and alert on a multi-vector network attack across three MITRE ATT&CK tactics in real time:
- **MITRE T1110 (`SecOpsAuthBruteForceSpike`):** HTTP 401 credential stuffing bursts against `DMZ-Web-App` (`/api/login`)
- **MITRE T1190 (`SecOpsWafProbeBurst`):** HTTP 403 SQLi & path-traversal exploit probes against `DMZ-Web-App`
- **MITRE T1498 (`EdgeFirewallDropSpike`):** Excess WAN→DMZ TCP/8080 flood packets dropped by `Edge-FRR`'s stateful `iptables-nft` rate-limit guard

## Learning Objectives
1. Deploy `victoria-metrics-prod` (`:8428`) with built-in cross-zone Promscrape (`configs/scrape.yml`) scraping both an L3 firewall telemetry exporter (`Edge-FRR:9100`) and a DMZ application (`DMZ-Web-App:8080`) across routed subnets.
2. Build a stateful `iptables-nft` WAN→DMZ flood guard on `Edge-FRR` (`configs/edge-frr-firewall.sh`) and expose live kernel drop counters (`secops_edge_nft_dropped_packets_total`) via `configs/edge_exporter.py`.
3. Write **MetricsQL** security detection rules in `configs/secops-alerts.yml` mapped to MITRE ATT&CK `T1110`, `T1190`, and `T1498` with zero baseline false positives.
4. Run `vmalert-prod` (`:8880`) to evaluate rules every 2 seconds, transition alerts to `firing`, and push structured JSON alert notifications to an Alertmanager-compatible webhook receiver (`:9093`).
5. Validate every telemetry layer end-to-end with `scripts/verify.py`, capturing live JSON alert payloads (`captures/vmalert-fired-alerts.json`), MetricsQL TSDB snapshots (`captures/metricsql-query-results.json`), and a wire-level GNS3 DMZ PCAP (`captures/vm-secops-dmz.pcap`).

## Topology Diagram
![VictoriaMetrics SecOps GNS3 Topology](gns3/topology.png)

## IP Addressing & Interface Table

| Node | GNS3 Template | Interface | IP Address / Mask | Zone / Role |
|------|---------------|-----------|-------------------|-------------|
| `WAN-Attacker` | `FRR - LabForge` | `eth0` | `10.240.10.10/24` | Untrusted WAN adversary (gw `10.240.10.1`) |
| `Edge-FRR` | `FRR - LabForge` | `eth0` | `10.240.10.1/24` | WAN gateway + `iptables-nft` flood guard |
| `Edge-FRR` | `FRR - LabForge` | `eth1` | `172.16.240.1/24` | DMZ gateway + GNS3 wire PCAP tap |
| `Edge-FRR` | `FRR - LabForge` | `eth2` | `10.240.30.1/24` | SecOps gateway + `:9100/metrics` exporter |
| `DMZ-Web-App` | `FRR - LabForge` | `eth0` | `172.16.240.10/24` | DMZ Corp API (`:8080`, `/metrics`, gw `172.16.240.1`) |
| `SecOps-VictoriaMetrics` | `FRR - LabForge` | `eth0` | `10.240.30.10/24` | VictoriaMetrics (`:8428`), `vmalert` (`:8880`), Webhook (`:9093`) |
| `SecOps-VictoriaMetrics` | `FRR - LabForge` | `eth1` | DHCP (OOB-NAT) | Bootstrap binary download only (`DOWN` during tests) |

## Prerequisites
- GNS3 Server `2.2.x` (`GNS3_SERVER`, default `http://127.0.0.1:3080`)
- GNS3 Templates: `FRR - LabForge` (Docker, Alpine Linux with `python3` and `iptables-nft`) and built-in `NAT`
- Local Python 3 (`3.9+`) and Docker CLI access to GNS3 Docker nodes

## Two Ways to Replicate

### Option A: Import Portable GNS3 Project
1. In GNS3 GUI: **File → Import portable project** → select `gns3/victoriametrics-secops-metricsql-alerting.gns3project`.
2. Start all nodes and run `python3 scripts/setup_lab.py`.

### Option B: Build From Scratch via GNS3 REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
```

## Step-by-Step Demo & Verification

1. **Run the automated 6-check verification suite:**
```bash
python3 scripts/verify.py | tee captures/verify-output.txt
```
Expected summary: `SUMMARY: 6/6 CHECKS PASSED`.

2. **Inspect MetricsQL telemetry directly on `SecOps-VictoriaMetrics`:**
```bash
curl -s 'http://10.240.30.10:8428/api/v1/query?query=sum+by+(src_ip)+(secops_auth_failures_total)'
curl -s 'http://10.240.30.10:8428/api/v1/query?query=sum+by+(src_ip)+(secops_sqli_probes_total)'
curl -s 'http://10.240.30.10:8428/api/v1/query?query=secops_edge_nft_dropped_packets_total'
```

3. **Inspect live `vmalert` firing alerts and webhook deliveries:**
```bash
curl -s http://10.240.30.10:8880/api/v1/alerts | python3 -m json.tool
curl -s http://10.240.30.10:9093/captured | python3 -m json.tool
```

4. **Manually replay the routed multi-vector attack from `WAN-Attacker`:**
```bash
sh scripts/attack_replay.sh http://172.16.240.10:8080
```

## Repository Structure
- `gns3/` — Portable `.gns3project`, `.gns3` snapshot, `topology.json`, `topology.svg`, `topology.png`
- `configs/` — `scrape.yml`, `secops-alerts.yml`, `edge-frr-firewall.sh`, `edge_exporter.py`, `dmz_web_app.py`, `alert_webhook.py`
- `scripts/` — `build_gns3_lab.py`, `setup_lab.py`, `verify.py`, `attack_replay.sh`
- `captures/` — `verify-output.txt`, `vmalert-fired-alerts.json`, `metricsql-query-results.json`, `vm-secops-dmz.pcap`
- `demo-walkthrough.md` — Recording-ready presenter script with CTAs and hop-by-hop packet walk cues

## Troubleshooting & Cleanup
- **If `vmalert` takes a few seconds to fire:** VictoriaMetrics batches inverted-index flushes every ~1s (`-search.latencyOffset=1s`); allow 6–12 seconds after attack replay for `for: 2s` alerts to transition from `pending` to `firing`.
- **Firewall rules on Alpine containers:** Use `iptables-nft` (not `iptables-legacy`) on modern Linux kernels using `nf_tables`.
- **Cleanup:** Stop all nodes and close `ag-demo-victoriametrics-secops-metricsql-alerting` in GNS3 when finished to reclaim RAM and CPU.
