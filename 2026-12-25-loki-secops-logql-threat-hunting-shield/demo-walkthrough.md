# Demo Walkthrough: Grafana Loki v3.7.11 SecOps LogQL Threat-Hunting & Anti-Spoof Shield

## Intro & Course Resources
Welcome to this hands-on GNS3 SecOps engineering walkthrough! Before we build our segmented telemetry pipeline and hunt live alerts with LogQL, check out our structured Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and career resources.

## 1. Architecture & Anti-Spoof Ingestion Design
- Walk through `gns3/topology.png`: `Prod-App` (`10.69.10.10`), `Edge-FRR-FW` (`10.69.10.1` / `172.16.69.1` / `10.69.30.1`), `Loki-SecOps-Hub` (`172.16.69.10:3100`), and `WAN-Spoofer` (`10.69.30.10`).
- Highlight `configs/edge-firewall.sh`: default `FORWARD DROP`, explicit drop rule for `WAN-Spoofer` hitting `:3100`, and narrow allowlist for `Prod-App -> Loki-SecOps-Hub:3100`.

## 2. Live Provisioning & TSDB v13 Startup
```bash
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
```
- Inspect `configs/loki-config.yaml` (single-binary `schema: v13`, `store: tsdb`, `object_store: filesystem`, structured metadata enabled).

## 3. Anti-Spoof Proof, Structured Push & LogQL Threat Hunting
- Run `python3 scripts/verify.py` and walk through all 6 passing checks:
  1. `WAN-Spoofer` forged log injection dropped cold at `Edge-FRR-FW`.
  2. Loki `/ready` confirmed from `Prod-App`.
  3. 6 structured JSON security events ingested (`HTTP 204`).
  4. LogQL `{job="secops-sensor",severity="critical"} |= "PRIV_ESC"` returns exact privilege-escalation alerts with zero noise.
  5. LogQL metric aggregation confirms total ingested events and `0` `wan-forged` streams.
  6. Live TCP/3100 wire telemetry archived in `captures/loki-secops-telemetry.pcap`.

## Outro & Next Steps
You now have a complete, air-gapped GNS3 reference lab for Grafana Loki TSDB v13 log aggregation, LogQL threat hunting, and network-layer ingestion protection. Check out our full Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about to keep building your networking and security skills.
