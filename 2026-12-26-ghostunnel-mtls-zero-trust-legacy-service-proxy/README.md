# Ghostunnel v1.12.0 Zero-Trust mTLS Proxy for Legacy Plaintext APIs — GNS3 Lab

## Featured Open-Source Project
- **Upstream Repository:** [ghostunnel/ghostunnel](https://github.com/ghostunnel/ghostunnel)
- **Category:** Network Security
- **Version Tested:** `Ghostunnel v1.12.0` (Go, Apache-2.0)
- **Stars at Discovery:** 2,343+ stars (Square/CashApp's production mutual-TLS proxy securing non-TLS legacy services with strict X.509 CN/OU/SAN/OPA identity enforcement and zero application code changes)

## Learning Objectives
1. Enforce a **mandatory hairpin mTLS architecture** on `Edge-FRR-FW` (`iptables-nft`) so `Authorized-Client` (`10.153.10.10`) can NEVER reach `Legacy-Plaintext-API` (`10.153.20.10:8080`) directly in cleartext.
2. Deploy **Ghostunnel v1.12.0** (`--allow-cn payments-svc.corp.lab --cacert /etc/mtls/ca.crt`) and prove all 3 PKI authentication cases live: no-cert TLS rejected, valid CA-signed rogue cert (`CN=rogue-intern.corp.lab`) rejected, and authorized cert (`CN=payments-svc.corp.lab`) succeeds (`HTTP 200`).
3. Verify Ghostunnel's live `/_status` health endpoint and confirm zero cleartext secrets (`MTLS-PROTECTED-LEDGER-OK`) appear on the Client LAN wire in `captures/ghostunnel-mtls-wire.pcap`.

## Topology Diagram
![Ghostunnel v1.12.0 Zero-Trust mTLS Proxy Topology](gns3/topology.png)

## Node & IP Addressing Table
| Node | Template | Interfaces & IPs | Role |
| --- | --- | --- | --- |
| `Authorized-Client` | `FRR - LabForge` | `eth0: 10.153.10.10/24` (gw `.10.1`) | Tests no-cert, rogue cert, and valid `payments-svc.corp.lab` cert |
| `Edge-FRR-FW` | `FRR - LabForge` | `eth0:.10.1`, `eth1:.30.1`, `eth2:.20.1`, `eth3:198.51.100.1` | `iptables-nft` hairpin lockdown |
| `Ghostunnel-mTLS-Proxy` | `BIRD - LabForge` | `eth0: 10.153.30.10/24` (`:8443`) | Real `Ghostunnel v1.12.0` mTLS server |
| `Legacy-Plaintext-API` | `FRR - LabForge` | `eth0: 10.153.20.10/24` (`:8080`) | Plaintext legacy Treasury API (`/ledger`) |
| `WAN-Attacker` | `FRR - LabForge` | `eth0: 198.51.100.20/24` | Blocked cold at `eth3` |

## Prerequisites & Replication
- GNS3 2.2.x at `GNS3_SERVER` (default `http://127.0.0.1:3080`) with `FRR - LabForge` and `BIRD - LabForge`.
- Download `ghostunnel-linux-amd64` v1.12.0 from [ghostunnel/ghostunnel/releases](https://github.com/ghostunnel/ghostunnel/releases) and set `GHOSTUNNEL_BIN`.
- **Option A:** Import `gns3/ghostunnel-mtls-zero-trust-legacy-service-proxy.gns3project`, start all 5 nodes, then run `python3 scripts/setup_lab.py`.
- **Option B:** `python3 scripts/build_gns3_lab.py && python3 scripts/setup_lab.py`.
- **Verify:** `python3 scripts/verify.py` (`SUMMARY: 6/6 PASS`, outputs in `captures/verify-output.txt`, `captures/ghostunnel-audit.json`, and `captures/ghostunnel-mtls-wire.pcap`).
- **Cleanup:** Stop all 5 nodes and close `ag-demo-ghostunnel-mtls-zero-trust-legacy-service-proxy`.
