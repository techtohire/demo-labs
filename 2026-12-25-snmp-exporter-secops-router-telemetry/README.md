# Prometheus SNMP Exporter v0.31.0 Multi-Zone SecOps Router Telemetry Lab

- **Upstream Repository:** [prometheus/snmp_exporter](https://github.com/prometheus/snmp_exporter) (2,214★ at discovery, actively maintained — latest release `v0.31.0`)
- **Category:** Security Operations (SecOps)
- **GNS3 Project:** `ag-demo-snmp-exporter-secops-router-telemetry`

## Overview & Learning Objectives
Allowing every monitoring server or engineer workstation to hold SNMP community strings and query routers directly over UDP/161 creates credential sprawl and wide lateral attack surfaces. In this 5-node, 4-zone segmented GNS3 lab, you deploy **Prometheus `snmp_exporter v0.31.0`** (`SNMP-Exporter-Hub`) as a centralized telemetry proxy between `SecOps-Scraper` and a managed `Core-FRR-Router` running hardened `net-snmp` `snmpd`. `Mgmt-FRR-FW` enforces default `FORWARD DROP` — permitting ONLY `SecOps-Scraper → :9116` and `SNMP-Exporter-Hub → Core-FRR-Router UDP/161` while dropping BOTH `WAN-Spoofer` probes and direct `SecOps-Scraper → UDP/161` bypasses — and proves live `ifOperStatus` link-flap detection (`1 → 2 → 1`) with wire PCAP proof of both HTTP/9116 and SNMP UDP/161!

## Topology Diagram
![Prometheus SNMP Exporter SecOps Router Telemetry Topology](gns3/topology.png)

| Node | Template | Interfaces & IPs | Role |
|---|---|---|---|
| `SecOps-Scraper` | `FRR - LabForge` | `eth0: 10.78.10.10/24` | Authorized SecOps Prometheus scraper (`:9116` allowed; direct UDP/161 blocked!) |
| `Mgmt-FRR-FW` | `FRR - LabForge` | `eth0: .10.1`, `eth1: 172.16.78.1`, `eth2: .20.1`, `eth3: .30.1` | 4-zone `iptables-nft` default `FORWARD DROP` firewall & wire PCAP sensor |
| `SNMP-Exporter-Hub` | `FRR - LabForge` | `eth0: 172.16.78.10/24` | Prometheus `snmp_exporter v0.31.0` proxy (`:9116`) holding scoped `secops_v2` auth |
| `Core-FRR-Router` | `FRR - LabForge` | `eth0: 10.78.20.10/24`, `dummy0: 10.255.78.1/32` | Managed router running hardened `snmpd` (`rocommunity` locked to `172.16.78.10/32`) |
| `WAN-Spoofer` | `FRR - LabForge` | `eth0: 10.78.30.10/24` | Untrusted WAN host dropped cold on `:9116` and UDP/161 |

## Prerequisites
- GNS3 2.2.x server (`GNS3_SERVER`, defaulting to `http://127.0.0.1:3080`)
- GNS3 templates: `FRR - LabForge`, `Ethernet switch`, and `NAT` (temporary OOB package provisioning only)
- Python 3.10+ on the host to run `scripts/build_gns3_lab.py`, `scripts/setup_lab.py`, and `scripts/verify.py`

## Replication Paths
### Option A — Import Portable GNS3 Project
1. In GNS3, click **File → Import portable project** and select `gns3/snmp-exporter-secops-router-telemetry.gns3project`.
2. Start all nodes and run `python3 scripts/setup_lab.py`.

### Option B — Build from Scratch via GNS3 REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Verification & Expected Output
Running `python3 scripts/verify.py` executes 6 live checks and archives `captures/verify-output.txt`, `captures/snmp-baseline-metrics.prom`, `captures/snmp-flap-metrics.prom`, and `captures/snmp-exporter-telemetry.pcap`:
1. `T1_FW_BLOCKS_WAN_AND_DIRECT_SNMP_BYPASS`: `Mgmt-FRR-FW` drops `WAN-Spoofer` (`:9116` & UDP/161) AND blocks direct `SecOps-Scraper → Core-FRR-Router` UDP/161 bypass.
2. `T2_SNMP_EXPORTER_BASELINE_SCRAPE`: `SecOps-Scraper` scrapes `:9116/snmp?target=10.78.20.10&module=if_mib_core&auth=secops_v2` and verifies `sysName="Core-FRR-Router-78"`, `sysUpTime`, `ifInOctets`/`ifOutOctets`, and `ifOperStatus==1` for `eth0` & `dummy0`.
3. `T3_LIVE_INTERFACE_DOWN_DETECTED`: Shutting `dummy0` down drops live `ifOperStatus{ifDescr="dummy0"}` from `1` to `2` immediately!
4. `T4_INTERFACE_RECOVERY_VERIFIED`: Restoring `dummy0` returns `ifOperStatus==1` alongside `snmp_scrape_duration_seconds`.
5. `T5_INVALID_AUTH_REJECTED_AND_SELF_METRICS`: Unknown `auth=unknown_profile` returns `HTTP 400`, and `:9116/metrics` exposes healthy exporter self-telemetry.
6. `T6_WIRE_PCAP_HTTP_9116_AND_SNMP_161`: Wire PCAP proves routed HTTP `:9116` scrapes AND routed UDP/161 SNMP walks across `Mgmt-FRR-FW`.

## Cleanup
Stop all nodes and close `ag-demo-snmp-exporter-secops-router-telemetry` in GNS3 when finished.
