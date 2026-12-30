# LLDAP v0.6.4 Segmented Zero-Trust LDAPv3 & NetOps RBAC Lab

Watch the demo: https://www.youtube.com/watch?v=EZWUFWl2LcI

## Overview

GNS3 Live Masterclass #239 — Cisco IOSv + LLDAP v0.6.4 Zero-Trust RBAC Lab

Hands-on GNS3 live lab walkthrough covering Open-Source Security Tools with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/lldap/lldap

This hands-on GNS3 security lab demonstrates [lldap/lldap](https://github.com/lldap/lldap) (`v0.6.4` — a lightweight, fast, memory-safe Rust LDAPv3 & GraphQL identity server) deployed inside an isolated **Identity Zone** behind an `iptables-nft` segmented firewall (`Edge-Firewall-FRR`).

Rather than exposing directory servers to end-user subnets or hardcoding local router/API credentials, this topology enforces:
- **Zero-Trust Identity Plane Isolation:** Workstation clients (`10.187.10.0/24`) are strictly blocked from reaching LLDAP LDAPv3 (`:3890`) or GraphQL Admin (`:17170`) directly.
- **Live RFC 4511 LDAPv3 Authentication & Group RBAC:** `Core-NetOps-Gateway` (`:8080`) performs live ASN.1 BER Simple Bind + Group Membership Search against `LLDAP-Server` on every request, distinguishing `netops_readonly` (`GET /bgp/status` allowed, `POST /bgp/reset` denied `403`) from `netops_admins`.
- **Instant Privilege Revocation:** Removing a compromised user from `netops_admins` via LLDAP's GraphQL mutation (`removeUserFromGroup`) immediately blocks destructive API actions (`403 Forbidden`) with zero gateway restarts or stale token windows.

## Topology
![Topology Diagram](gns3/topology.png)

| Node | Template | Interfaces | Role |
|---|---|---|---|
| `NetOps-Client` | `FRR - LabForge` | `eth0: 10.187.10.10/24` | Workstation client testing bypass, RBAC, and post-revocation denial |
| `Edge-Firewall-FRR` | `FRR - LabForge` | `eth0: 10.187.10.1/24`, `eth1: 10.187.20.1/24`, `eth2: 10.187.30.1/24` | Segmented L3 router + `iptables-nft` default-DROP policy |
| `Core-NetOps-Gateway` | `FRR - LabForge` | `eth0: 10.187.20.10/24` | NetOps API Gateway (`:8080`) with pure-Python RFC 4511 LDAPv3 client |
| `LLDAP-Server` | `FRR - LabForge` | `eth0: 10.187.30.10/24` | Real `lldap v0.6.4` Rust static binary + SQLite (`:3890` LDAP, `:17170` GraphQL) |

## Prerequisites
- GNS3 2.2+ server running (default `GNS3_SERVER=http://127.0.0.1:3080`) with template `FRR - LabForge`.
- Python 3.10+ and `docker` CLI access to GNS3 Docker containers.
- `lldap v0.6.4` static binary (`amd64-lldap.tar.gz` from [lldap releases](https://github.com/lldap/lldap/releases/tag/v0.6.4)) extracted to `$LLDAP_BIN_DIR`.

## Replication Paths

### Option A: Import Portable GNS3 Project
1. In GNS3, select **File -> Import portable project** and choose `gns3/lldap-segmented-ldap-rbac-netops-auth-lab.gns3project`.
2. Start all 4 nodes.

### Option B: Build via GNS3 REST API Script
```bash
export GNS3_SERVER=http://127.0.0.1:3080
python3 scripts/build_gns3_lab.py
```

## Setup & End-to-End Verification
```bash
export LLDAP_BIN_DIR=/path/to/amd64-lldap
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

### Expected Output (`captures/verify-output.txt`)
- **Check 1:** `Edge-Firewall-FRR` drops direct `NetOps-Client -> LLDAP-Server` (`:3890` and `:17170`).
- **Check 2:** LLDAP GraphQL provisions `netops_admins`, `netops_readonly`, `netops-admin`, and `readonly-auditor`; Gateway rejects unauthenticated and wrong-password requests (`401`).
- **Check 3:** `readonly-auditor` gets `200 OK` on `GET /bgp/status` and `403 Forbidden` on `POST /bgp/reset`; `netops-admin` gets `200 OK` on both (`resets_executed=1`).
- **Check 4:** Live GraphQL `removeUserFromGroup` revokes `netops-admin` from `netops_admins`; next `POST /bgp/reset` immediately returns `403 Forbidden`.
- **Check 5:** Gateway audit log (`captures/gateway_audit.json`) and LLDAP log (`captures/lldap_server.log`) prove `resets_executed=1` unchanged post-revocation.
- **Check 6:** Live wire PCAP (`captures/lldap_identity_zone.pcap`) confirms real RFC 4511 LDAPv3 `:3890` and GraphQL `:17170` packets with `wan_pkts=0`.

## Contents

- `scripts/` — build_gns3_lab.py, render_topology.py, setup_lab.py, verify.py
- `configs/` — cisco-identity-r1.cfg, edge_firewall_policy.sh, lldap_config.toml, netops_gateway.py
- `gns3/` — lldap-segmented-ldap-rbac-netops-auth-lab.gns3, lldap-segmented-ldap-rbac-netops-auth-lab.gns3project, topology.json, topology.png, topology.svg
- `demo-walkthrough.md` — the step-by-step lab walkthrough
- `lldap-segmented-ldap-rbac-netops-auth-lab-chapters.txt` — video chapters
- `lldap-segmented-ldap-rbac-netops-auth-lab-youtube-description.txt` — the video description text

## Cleanup
Stop all nodes and close the GNS3 project when finished to reclaim host RAM and CPU.

These files accompany the video on the Network Technician channel.
