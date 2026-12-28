# Telegraf SecOps Syslog, Webhook & In-Flight Secret Redaction Lab (GNS3)

- **Upstream Repository:** [influxdata/telegraf](https://github.com/influxdata/telegraf) (**17,970★** at discovery, `Telegraf 1.22.4`)
- **Category:** Security Operations (SecOps)
- **GNS3 Project:** `ag-demo-telegraf-secops-syslog-telemetry-pipeline`

## Overview & Learning Objectives
Security Operations teams frequently ingest high-volume JSON security alerts and RFC 5424 syslog streams from dozens of production firewalls and hosts—often accidentally containing leaked API tokens or bearer credentials inside raw log lines. In this air-gapped 3-zone GNS3 lab, you will deploy **InfluxData Telegraf** as a hardened SecOps telemetry collector that:
1. Shields ingestion (`:8080`, `:6514`) and Prometheus exporter (`:9273`) endpoints behind a stateful `Edge-FRR-FW` firewall that drops untrusted `WAN-Spoofer` log-poisoning and scrape probes.
2. Ingests structured HTTP JSON security webhooks (`[[inputs.http_listener_v2]]`) and enriches every event with `soc_tier="secops-prod"`.
3. Scrubs leaked `sk-live-...` API tokens **in-flight** using `[[processors.regex]]` before events ever touch disk (`secops-clean.jsonl`).
4. Parses RFC 5424 TCP syslog streams (`[[inputs.syslog]]` on `:6514`) with the same in-flight secret redaction pipeline.
5. Exposes live Prometheus SecOps telemetry counters on `:9273/metrics` (`[[outputs.prometheus_client]]`) and verifies every flow on a live `Edge-FRR-FW eth1` PCAP.

## Topology Diagram
![Telegraf SecOps Pipeline Topology](gns3/topology.png)

| Node | GNS3 Template | Interfaces & Lab IPs | Role |
|---|---|---|---|
| `Prod-Sensor` | `FRR - LabForge` | `eth0: 10.61.10.10/24` (`eth1` DOWN) | Authorized production host emitting JSON & RFC 5424 syslog events |
| `Edge-FRR-FW` | `FRR - LabForge` | `eth0: 10.61.10.1/24`, `eth1: 172.16.61.1/24`, `eth2: 10.61.30.1/24` | Stateful `iptables-nft` firewall + `eth1` wire PCAP |
| `SOC-Telegraf` | `FRR - LabForge` | `eth0: 172.16.61.10/24` (`eth1` DOWN) | Telegraf 1.40.2 collector (`:8080`, `:6514`, `:9273`) |
| `WAN-Spoofer` | `FRR - LabForge` | `eth0: 10.61.30.10/24` (`eth1` DOWN) | Untrusted WAN host attempting alert injection & metric scraping |

## Prerequisites
- GNS3 2.2+ server (`GNS3_SERVER` env var, defaults to `http://127.0.0.1:3080`)
- Templates: `FRR - LabForge`, `Ethernet switch`, `NAT`
- Python 3.10+ & Docker CLI access to GNS3 node containers

## Replication Paths
### Option A — Import Portable GNS3 Project
1. In GNS3 GUI: **File → Import portable project** → select `gns3/telegraf-secops-syslog-telemetry-pipeline.gns3project`.
2. Start all nodes and run `python3 scripts/setup_lab.py` then `python3 scripts/verify.py`.

### Option B — Build From Scratch via GNS3 REST API
```bash
export GNS3_SERVER=http://127.0.0.1:3080
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Verification & Expected Output
Running `python3 scripts/verify.py` executes 6 automated live checks (sample saved in `captures/verify-output.txt`):
1. **CHECK 1/6:** Air-gapped OOB teardown + `Edge-FRR-FW` drops `WAN-Spoofer` on `:8080` & `:9273`.
2. **CHECK 2/6:** Authorized `Prod-Sensor` JSON alert ingested (`HTTP 204`) & enriched with `soc_tier="secops-prod"`.
3. **CHECK 3/6:** `[[processors.regex]]` redacts `sk-live-SUPERSECRET60` → `[REDACTED_SECRET]` with `0` raw leaks in `captures/secops-clean.jsonl`.
4. **CHECK 4/6:** RFC 5424 TCP `:6514` syslog parsed (`edge-secops`) with `sk-live-SYSLOGKEY60` redacted in-flight.
5. **CHECK 5/6:** Live Prometheus exporter (`:9273/metrics`) returns `secops_events_alert_score`, `syslog_*`, and `internal_agent_metrics_written`.
6. **CHECK 6/6:** `captures/telegraf-secops.pcap` proves real wire traffic across TCP `:8080`, `:6514`, and `:9273`.

## Cleanup
Stop all nodes and close `ag-demo-telegraf-secops-syslog-telemetry-pipeline` inside GNS3 when finished.
