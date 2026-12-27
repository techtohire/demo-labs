# Recording Walkthrough — Historical Hop-by-Hop Latency & eBGP Path-Change Monitoring (`mgumz/mtr-exporter` + Prometheus)

## Intro & Viewer Reminder
- Welcome viewers to this hands-on GNS3 Network Monitoring lab covering **historical per-hop latency, packet loss, and eBGP path-change observability** using **`mgumz/mtr-exporter`** and **Prometheus TSDB** — answering the exact real-world question: *"How do I save Trippy / MTR hop telemetry historically in Prometheus and Grafana instead of losing it when I close my terminal?"*
- **CTA Reminder (Beginning):** Invite viewers to check out our in-depth networking and security courses on Udemy at **https://www.udemy.com/user/ccai/** and explore career and consulting resources at **https://www.techtohire.com/about**.

---

## Segment 1 — The Observability Gap & Lab Architecture
- Display `gns3/topology.png` on screen.
- Explain the 6-node 4-AS FRR eBGP topology:
  - **Monitoring Plane:** `Prometheus-TSDB` scraping `MTR-Exporter-Probe` over HTTP every 3 seconds.
  - **Edge Router:** `R1-Edge-FRR` (AS 65701) preferring `R2-Primary-FRR` (AS 65702, Local Preference 200) over `R3-Backup-FRR` (AS 65703, Local Preference 100).
  - **Target:** `App-Target-FRR` (AS 65704) advertising its dual-homed application loopback across both transit paths.
- Highlight why per-hop metrics beat black-box ping probes: black-box ping tells you the app is slow; per-hop Prometheus metrics prove *which transit router* caused the spike and *when BGP rerouted*.

---

## Segment 2 — Deploying the Live GNS3 Lab
- Run:
  ```bash
  python3 scripts/build_gns3_lab.py
  MTR_PROM_DIR=/path/to/binaries python3 scripts/setup_lab.py
  ```
- Show `vtysh -c "show bgp ipv4 unicast"` on `R1-Edge-FRR` highlighting the Primary path with Local Preference `200` (`*>`) and Backup path with Local Preference `100`.
- Inspect `configs/prometheus.yml` and curl `http://<MTR-Exporter-Probe>:8080/metrics` to point out the live `mtr_report_*` Prometheus series with `hop`, `host`, and `dst` labels.

---

## Segment 3 — Healthy Baseline in Prometheus TSDB
- Query Prometheus `/api/v1/query` for `mtr_report_avg`, `mtr_report_loss`, and `mtr_report_path_id`.
- Highlight on screen:
  - Hop 1 (`R1-Edge-FRR`): `< 2ms`, `0%` loss
  - Hop 2 (`R2-Primary-FRR`): `< 2ms`, `0%` loss
  - Hop 3 (`App-Target-FRR`): `< 2ms`, `0%` loss

---

## Segment 4 — Mid-Path Fault Injection (`tc netem`) & Hop Localization
- Inject realistic WAN congestion on `R2-Primary-FRR`:
  ```bash
  tc qdisc replace dev eth0 root netem delay 55ms loss 20%
  ```
- Wait 10 seconds for `mtr-exporter` and Prometheus to scrape 3 cycles, then re-query Prometheus.
- Highlight the textbook hop-by-hop diagnostic signature:
  - Hop 1 stays `< 2ms` (proving the local LAN and edge router are clean).
  - Hop 2 and Hop 3 jump past `55ms` with non-zero packet loss (isolating the fault squarely to Primary Transit AS 65702).

---

## Segment 5 — Live eBGP Failover & Historical PromQL Proof
- Shut down the degraded Primary eBGP peer on `R1-Edge-FRR`:
  ```bash
  vtysh -c "conf t" -c "router bgp 65701" -c "neighbor 10.174.12.2 shutdown"
  ```
- Show BGP converging instantly to `R3-Backup-FRR` (AS 65703).
- Run a PromQL `/api/v1/query_range` query spanning the entire 60-second window and walk through the three recorded epochs stored inside Prometheus TSDB:
  1. Healthy baseline via Primary Transit (`< 2ms`)
  2. Transit congestion spike via Primary Transit (`> 50ms`)
  3. Post-failover recovery via Backup Transit (`< 2ms`, Hop 2 identity changed from Primary to Backup!)
- Open `configs/grafana-hop-dashboard.json` and explain how those exact PromQL queries power Grafana latency graphs, loss gauges, and route-change annotations.

---

## Segment 6 — Wire PCAP Verification & Production Best Practices
- Show the automated 6/6 PASS output from `python3 scripts/verify.py` and the `captures/mtr-probe-link.pcap` summary confirming Prometheus HTTP scrapes and ICMP TTL-expired probes with zero WAN leakage.
- Share production sizing tips: keep scrape intervals at `15s–60s`, monitor critical VIPs/gateways to prevent Prometheus label cardinality explosions, and pair with Trippy's `--mode json` if you want custom AS/ECMP labels.

---

## Outro & Viewer Reminder
- Recap the full pipeline: continuous `mtr` -> `mtr-exporter` -> Prometheus TSDB -> Grafana historical dashboards & route-flap alerts.
- **CTA Reminder (End):** Remind viewers to check out our complete networking, cloud, and security courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for more engineering resources.
