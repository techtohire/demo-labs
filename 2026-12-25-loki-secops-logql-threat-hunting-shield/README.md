# Grafana Loki v3.7.11 SecOps LogQL Threat-Hunting & Anti-Spoof Shield Lab (GNS3)

- **Featured GitHub Project:** [grafana/loki](https://github.com/grafana/loki) (**29,686★**, horizontally scalable Prometheus-inspired log aggregation & LogQL engine, `v3.7.11`)
- **Category:** Security Operations (SecOps)
- **GNS3 Project:** `ag-demo-loki-secops-logql-threat-hunting-shield`

## Overview & Learning Objectives

Centralized log ingestion endpoints (`/loki/api/v1/push`) are high-value targets for attackers trying to flood SOC pipelines with forged noise or blind detections. In this hands-on 3-zone GNS3 SecOps lab, you will:

1. Deploy **Grafana Loki `v3.7.11`** in lightweight single-binary **TSDB v13** mode on `Loki-SecOps-Hub` (`172.16.69.10:3100`).
2. Enforce strict **anti-spoof perimeter filtering** on `Edge-FRR-FW` (`iptables-nft`) so `WAN-Spoofer` (`10.69.30.10`) is dropped cold from poisoning `:3100` while authorized `Prod-App` (`10.69.10.10`) pushes structured JSON telemetry cleanly (`HTTP 204`).
3. Run live **LogQL threat-hunting queries** (`{job="secops-sensor",severity="critical"} |= "PRIV_ESC"`) and **LogQL metric aggregations** (`sum(count_over_time({job="secops-sensor"}[10m]))`) to isolate privilege-escalation alerts with zero spoofed streams.
4. Capture real TCP/3100 push and query packets on `Edge-FRR-FW:eth1` into `captures/loki-secops-telemetry.pcap`.

## Topology

![Grafana Loki SecOps Threat-Hunting Topology](gns3/topology.png)

| Node | Template | Interface | IPv4 Address | Zone / Role |
|---|---|---|---|---|
| `Prod-App` | `FRR - LabForge` | `eth0` | `10.69.10.10/24` | Prod-App Telemetry Shipper & LogQL Client |
| `Edge-FRR-FW` | `FRR - LabForge` | `eth0` / `eth1` / `eth2` | `10.69.10.1` / `172.16.69.1` / `10.69.30.1` | 3-Zone Router & `iptables-nft` Anti-Spoof FW |
| `Loki-SecOps-Hub` | `FRR - LabForge` | `eth0` | `172.16.69.10/24` | Grafana Loki `v3.7.11` TSDB v13 (`:3100`) |
| `WAN-Spoofer` | `FRR - LabForge` | `eth0` | `10.69.30.10/24` | Untrusted WAN Attacker (Blocked `:3100`) |

## Prerequisites

- Local GNS3 `2.2.x` server (`GNS3_SERVER`, defaulting to `http://127.0.0.1:3080`)
- GNS3 templates: `FRR - LabForge`, `Ethernet switch`, `NAT`
- Docker CLI & Python `3.10+` on the GNS3 host

## Replication Paths

### Option A: Import Portable GNS3 Project
1. In GNS3 GUI: **File -> Import portable project** and select `gns3/loki-secops-logql-threat-hunting-shield.gns3project`.
2. Start nodes and run `python3 scripts/setup_lab.py`.

### Option B: Build from Scratch via REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
```

## Step-by-Step Verification

```bash
python3 scripts/verify.py
```

Expected results (`6/6 PASS`):
- `T1_EDGE_FW_BLOCKS_WAN_LOG_POISONING`: `WAN-Spoofer -> 172.16.69.10:3100` dropped with incrementing `Edge-FRR-FW` DROP counter.
- `T2_LOKI_TSDB_READY_VERIFIED`: `GET /ready` returns `ready` from `Prod-App`.
- `T3_STRUCTURED_SECOPS_LOG_INGEST`: 6 structured SecOps events (`info`, `warn`, `critical`) pushed via `/loki/api/v1/push` (`HTTP 204`).
- `T4_LOGQL_PRIV_ESC_THREAT_HUNT`: LogQL `{job="secops-sensor",severity="critical"} |= "PRIV_ESC"` isolates exact 2 `PRIV_ESC` alerts with `0` noise.
- `T5_LOGQL_AGGREGATION_ZERO_SPOOF`: `sum(count_over_time({job="secops-sensor"}[10m])) >= 6` and `{job="wan-forged"}` returns `0` streams.
- `T6_WIRE_PCAP_LOKI_TELEMETRY`: Live TCP/3100 wire PCAP archived to `captures/loki-secops-telemetry.pcap`.

## Cleanup

Stop all nodes and close the GNS3 project after verification.
