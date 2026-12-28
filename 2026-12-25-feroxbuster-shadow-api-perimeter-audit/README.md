# Feroxbuster Shadow API & Perimeter Lockout Audit Lab (GNS3)

- **Featured GitHub Project:** [epi052/feroxbuster](https://github.com/epi052/feroxbuster) (**8,247★**, Rust-powered recursive content discovery, `v2.14.0`)
- **Category:** Open-Source Security Tools
- **GNS3 Project:** `ag-demo-feroxbuster-shadow-api-perimeter-audit`

## Overview & Learning Objectives

Modern DMZ API gateways frequently leak undocumented **shadow endpoints** (`/internal/debug`, `/internal/metrics`, `/admin/tokens`, `/backup/db.sql`) behind permissive NGINX path rules or forgotten directory redirects. In this hands-on 3-zone GNS3 lab, you will:

1. Enforce strict **scope containment** on `Edge-FRR-FW` (`iptables-nft`) so `Sec-Scanner` (`10.68.10.10`) can audit `DMZ-API-Gateway` (`172.16.68.10:80`) while being hard-dropped from reaching `Internal-DB` (`10.68.30.10:5432`).
2. Run **Feroxbuster `v2.14.0`** with `--depth 2 --json` to automatically follow `301` redirects and recursively uncover all 4 hidden shadow routes in structured NDJSON.
3. Harden the NGINX perimeter (`configs/nginx-phase2-hardened.conf`) with explicit allowlist routing and `server_tokens off`, then re-run Feroxbuster to prove shadow exposures drop from **4 to 0** while `/` and `/health` remain `200 OK`.
4. Inspect live wire evidence captured on `Edge-FRR-FW:eth1` (`captures/ferox-dmz-audit.pcap`).

## Topology

![Feroxbuster Shadow API Perimeter Audit Topology](gns3/topology.png)

| Node | Template | Interface | IPv4 Address | Zone / Role |
|---|---|---|---|---|
| `Sec-Scanner` | `FRR - LabForge` | `eth0` | `10.68.10.10/24` | Security-Audit (`feroxbuster v2.14.0`) |
| `Edge-FRR-FW` | `FRR - LabForge` | `eth0` / `eth1` / `eth2` | `10.68.10.1` / `172.16.68.1` / `10.68.30.1` | 3-Zone L3 Router & `iptables-nft` FW |
| `DMZ-API-Gateway` | `FRR - LabForge` | `eth0` | `172.16.68.10/24` | DMZ NGINX API Target (`:80`) |
| `Internal-DB` | `FRR - LabForge` | `eth0` | `10.68.30.10/24` | Isolated Internal DB Stub (`:5432`) |

## Prerequisites

- Local GNS3 `2.2.x` server (`GNS3_SERVER`, defaulting to `http://127.0.0.1:3080`)
- GNS3 templates: `FRR - LabForge`, `Ethernet switch`, `NAT`
- Docker CLI & Python `3.10+` on the GNS3 host

## Replication Paths

### Option A: Import Portable GNS3 Project
1. In GNS3 GUI: **File -> Import portable project** and select `gns3/feroxbuster-shadow-api-perimeter-audit.gns3project`.
2. Start nodes and run `python3 scripts/setup_lab.py`.

### Option B: Build from Scratch via REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
```

## Step-by-Step Verification

Run the automated 6-test verification suite:
```bash
python3 scripts/verify.py
```

Expected results (`6/6 PASS`):
- `T1_EDGE_FW_ISOLATES_INTERNAL_DB`: `Sec-Scanner -> 10.68.30.10:5432` blocked with incrementing `Edge-FRR-FW` DROP counter.
- `T2_PHASE1_RECURSIVE_SHADOW_DISCOVERY`: Feroxbuster `--depth 2 --json` discovers all 4 nested shadow routes (`/internal/debug`, `/internal/metrics`, `/admin/tokens`, `/backup/db.sql`).
- `T3_PHASE1_SENSITIVE_PAYLOADS_VERIFIED`: Confirms live secret/debug payloads returned in Phase 1.
- `T4_PHASE2_LOCKOUT_ZERO_SHADOW_APIS`: Hardened NGINX lockout drops shadow discoveries from **4 -> 0** (only `/health` returned).
- `T5_PUBLIC_200_AND_SHADOW_404`: `/` and `/health` stay `200 OK`; all shadow routes return `404`.
- `T6_WIRE_PCAP_AUDIT_CAPTURED`: Live HTTP audit traffic captured to `captures/ferox-dmz-audit.pcap`.

## Cleanup

Stop all nodes and close the GNS3 project when finished to reclaim CPU and RAM.
