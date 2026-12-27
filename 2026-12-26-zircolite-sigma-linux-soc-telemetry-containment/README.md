# Zircolite v4.12.0 Sigma Linux Telemetry Detection & Automated Containment — GNS3 Lab

## Featured Open-Source Project
- **Upstream Repository:** [wagga40/Zircolite](https://github.com/wagga40/Zircolite)
- **Category:** SecOps
- **Version Tested:** `Zircolite v4.12.0` (LGPL-3.0, released December 2026)
- **Stars at Discovery:** 914+ stars (standalone Sigma-based detection engine with 217+ Linux rules, Cython flattening, SQLite/DuckDB execution, and MITRE ATT&CK mapping)

## Learning Objectives
1. Ship live Sysmon-for-Linux-compatible JSONL telemetry from `DMZ-App-Sensor` (`10.152.20.10:8080`) across `Edge-FRR-FW` to `Zircolite-SOC-Collector` (`10.152.30.10:9100`).
2. Execute **real `Zircolite v4.12.0` against 217 official Sigma Linux rules** (`rules/rules_linux.json`) to detect `CRITICAL` Reverse Shell (`T1059.004`), interactive bash, and post-exploitation activity in under 0.5 seconds.
3. Close the loop automatically: trigger `Edge-FRR-FW`'s token-authenticated Containment API (`:9000/contain-ip`, `401/200`) to isolate the compromised host (`10.152.10.10`) via live `iptables-nft` rules and verify wire proof in `captures/zircolite-soc-telemetry.pcap`.

## Topology Diagram
![Zircolite v4.12.0 Sigma SOC Containment Topology](gns3/topology.png)

## Node & IP Addressing Table
| Node | Template | Interfaces & IPs | Role |
| --- | --- | --- | --- |
| `Branch-Workstation` | `FRR - LabForge` | `eth0: 10.152.10.10/24` (gw `.10.1`) | Simulated compromised host (isolated at T5) |
| `Edge-FRR-FW` | `FRR - LabForge` | `eth0:.10.1`, `eth1:.20.1`, `eth2:.30.1`, `eth3:198.51.100.1` | Firewall + Containment API (`:9000`) |
| `DMZ-App-Sensor` | `FRR - LabForge` | `eth0: 10.152.20.10/24` (`:8080`) | App + Sysmon-for-Linux JSONL shipper |
| `Zircolite-SOC-Collector` | `BIRD - LabForge` | `eth0: 10.152.30.10/24` (`:9100`) | Real `Zircolite v4.12.0` Sigma engine |
| `WAN-Attacker` | `FRR - LabForge` | `eth0: 198.51.100.20/24` | Blocked cold at `eth3` |

## Prerequisites & Replication
- GNS3 2.2.x at `GNS3_SERVER` (default `http://127.0.0.1:3080`) with `FRR - LabForge` and `BIRD - LabForge`.
- Download `Zircolite-4.12.0-linux-x64.zip` from [wagga40/Zircolite/releases](https://github.com/wagga40/Zircolite/releases) and set `ZIRCOLITE_DIR` + `PORTABLE_PY312_DIR`.
- **Option A:** Import `gns3/zircolite-sigma-linux-soc-telemetry-containment.gns3project`, start all 5 nodes, then run `python3 scripts/setup_lab.py`.
- **Option B:** `python3 scripts/build_gns3_lab.py && python3 scripts/setup_lab.py`.
- **Verify:** `python3 scripts/verify.py` (`SUMMARY: 6/6 PASS`, saved in `captures/verify-output.txt`, `captures/zircolite-detections.json`, and `captures/zircolite-soc-telemetry.pcap`).
- **Cleanup:** Stop all 5 nodes and close `ag-demo-zircolite-sigma-linux-soc-telemetry-containment`.
