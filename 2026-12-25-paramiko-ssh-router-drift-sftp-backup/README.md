# Paramiko SSHv2 FRR Router Drift Audit, Remediation & SFTP Golden Backup Lab (GNS3)

- **Upstream Repository:** [paramiko/paramiko](https://github.com/paramiko/paramiko) (**9,928★** at discovery, `v2.11.0`)
- **Category:** Network Automation
- **GNS3 Project:** `ag-demo-paramiko-ssh-router-drift-sftp-backup`

## Overview & Learning Objectives
**Paramiko** is Python's pure-SSHv2 protocol library powering enterprise network automation frameworks worldwide. In this air-gapped 3-zone GNS3 lab, you will build a zero-trust SSHv2 automation workflow against a live FRR router (`Core-FRR-R1`) that:
1. Shields router TCP/22 management behind `Mgmt-FRR-FW` (`DROP Corp-User → :22`, `ALLOW NetAuto-Controller → :22`) and disables password authentication (`PasswordAuthentication no`).
2. Enforces `paramiko.RejectPolicy()` with pinned Ed25519 `known_hosts` so MITM / unknown host keys are rejected cryptographically.
3. Detects an unauthorized blackhole route drift (`198.51.100.0/24 blackhole`) live via `vtysh` over SSHv2 and automatically remediates it back to `COMPLIANT`.
4. Uses `SSHClient.open_sftp()` to pull the verified golden `frr.conf` snapshot with SHA-256 integrity validation and confirms zero cleartext config leakage in wire PCAP.

## Topology Diagram
![Paramiko SSHv2 Automation Topology](gns3/topology.png)

| Node | GNS3 Template | Interfaces & Lab IPs | Role |
|---|---|---|---|
| `NetAuto-Controller` | `FRR - LabForge` | `eth0: 10.63.10.10/24` (`eth1` DOWN) | Paramiko 2.11.0 controller (`Ed25519`, `RejectPolicy`, `SFTPClient`) |
| `Mgmt-FRR-FW` | `FRR - LabForge` | `eth0: 10.63.10.1/24`, `eth1: 172.16.63.1/24`, `eth2: 10.63.30.1/24` | Stateful `iptables-nft` management firewall + `eth1` PCAP |
| `Core-FRR-R1` | `FRR - LabForge` | `eth0: 172.16.63.10/24`, `lo: 10.255.63.1/32` | Live FRR router with hardened pubkey-only OpenSSH + SFTP |
| `Corp-User` | `FRR - LabForge` | `eth0: 10.63.30.10/24` (`eth1` DOWN) | Untrusted user subnet blocked from router `:22` |

## Replication Paths
### Option A — Import Portable GNS3 Project
Import `gns3/paramiko-ssh-router-drift-sftp-backup.gns3project`, start nodes, and run `python3 scripts/setup_lab.py` + `python3 scripts/verify.py`.

### Option B — Build From Scratch via GNS3 REST API
```bash
export GNS3_SERVER=http://127.0.0.1:3080
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Cleanup
Stop all nodes and close `ag-demo-paramiko-ssh-router-drift-sftp-backup` in GNS3 when finished.
