# Recording-Ready Demo Walkthrough: VictoriaMetrics + vmalert Network SecOps & MetricsQL Alerting

## Intro & Viewer Resources
- **On screen:** Show `gns3/topology.png` and the GitHub page `https://github.com/VictoriaMetrics/VictoriaMetrics` (`18,427★`).
- **Narration cue:**
  > Welcome back! Before we dive into this hands-on GNS3 SecOps lab, be sure to check out our complete networking, cloud, and security courses on Udemy at https://www.udemy.com/user/ccai/ and explore additional engineering resources at https://www.techtohire.com/about.
  > Today we're deploying **VictoriaMetrics v1.159.0** and **vmalert** across a real 3-zone routed GNS3 topology to build a high-speed, low-footprint SecOps detection and MetricsQL alerting pipeline that catches credential stuffing, SQLi/traversal probes, and edge firewall flood drops in real time.

## Segment 1: 3-Zone Routed Architecture (`WAN` → `Edge-FRR` → `DMZ` + `SecOps`)
- **Highlight:**
  - `WAN-Attacker` (`10.240.10.10/24`)
  - `Edge-FRR` (`10.240.10.1` WAN, `172.16.240.1` DMZ, `10.240.30.1` SecOps) enforcing `iptables-nft` rate-limiting (`>10/s burst 10` on TCP/8080) and exporting kernel counters on `:9100/metrics`
  - `DMZ-Web-App` (`172.16.240.10:8080`) exposing native Prometheus counters on `/metrics`
  - `SecOps-VictoriaMetrics` (`10.240.30.10`) running `victoria-metrics-prod` (`:8428`), `vmalert-prod` (`:8880`), and our Alertmanager-compatible JSON webhook receiver (`:9093`), with temporary OOB-NAT (`eth1`) shut down for air-gapped testing.

## Segment 2: Config Deep Dive
- **Commands / files to show:**
  - `configs/scrape.yml` — 2-second cross-zone Promscrape config targeting `172.16.240.10:8080` and `10.240.30.1:9100`
  - `configs/edge-frr-firewall.sh` & `configs/edge_exporter.py` — stateful `iptables-nft` flood guard + live counter exporter
  - `configs/secops-alerts.yml` — three MITRE ATT&CK MetricsQL rules:
    1. `SecOpsAuthBruteForceSpike` (`T1110`): `sum by (src_ip) (increase(secops_auth_failures_total[5m])) >= 20`
    2. `SecOpsWafProbeBurst` (`T1190`): `sum by (src_ip) (increase(secops_sqli_probes_total[5m])) >= 10`
    3. `EdgeFirewallDropSpike` (`T1498`): `increase(secops_edge_nft_dropped_packets_total[5m]) >= 5`

## Segment 3: Live Lab Build & Baseline Check
- **Commands:**
  ```bash
  python3 scripts/build_gns3_lab.py
  python3 scripts/setup_lab.py
  ```
- **Highlight:** Show `/api/v1/targets` reporting BOTH `dmz-web-app` and `edge-frr-firewall` as `UP`, and verify clean baseline traffic triggers **zero** false-positive alerts in `vmalert`.

## Segment 4: Hop-by-Hop Multi-Vector Attack & Alert Firing
- **Command:**
  ```bash
  python3 scripts/verify.py | tee captures/verify-output.txt
  ```
- **Highlight hop-by-hop:**
  1. `WAN-Attacker` → `Edge-FRR` → `DMZ-Web-App`: 30× HTTP 401 credential stuffing + 20× HTTP 403 SQLi probes + 60× concurrent flood burst.
  2. `Edge-FRR` drops excess SYN packets above 10/s burst 10 and increments `wan_dmz_flood_drop`.
  3. `SecOps-VictoriaMetrics` scrapes `Edge-FRR:9100` and `DMZ-Web-App:8080` across routed L3 links.
  4. `vmalert-prod` evaluates MetricsQL rules every 2 seconds, transitions all 3 MITRE alerts to `firing`, and delivers JSON webhook payloads to `:9093`.
  5. Open `captures/vmalert-fired-alerts.json`, `captures/metricsql-query-results.json`, and `captures/vm-secops-dmz.pcap` to prove wire-to-alert correlation!

## Outro & Viewer Resources
- **On screen:** Show `SUMMARY: 6/6 CHECKS PASSED` and the Udemy + TechToHire links.
- **Narration cue:**
  > Everything is verified 6 out of 6 with full configs, replication scripts, JSON alert captures, and a portable GNS3 project you can import right away. If you enjoyed this lab and want to go deeper on cloud networking, automation, and security engineering, check out our Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for more hands-on guides and career resources. Thanks for watching, and see you in the next lab!
