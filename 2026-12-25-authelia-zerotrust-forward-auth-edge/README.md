# Authelia v4.39.28 Zero-Trust Forward-Auth Edge SSO & RBAC Policy Lab

- **Upstream Repository:** [authelia/authelia](https://github.com/authelia/authelia) (30,016★ at discovery, actively maintained — latest release `v4.39.28`)
- **Category:** Network Security
- **GNS3 Project:** `ag-demo-authelia-zerotrust-forward-auth-edge`

## Overview & Learning Objectives
Protecting internal web applications with a centralized identity-aware forward-auth proxy eliminates scattered login pages and enforces consistent group-based access control at the network perimeter. In this 5-node, 4-zone air-gapped GNS3 lab, you deploy **Authelia `v4.39.28`** behind an **NGINX HTTPS `:443` `auth_request` gateway** (`Auth-Edge-Gateway`) protecting `Internal-App (:8080)` across `Edge-FRR-FW`. You prove Layer 3 anti-bypass drops on BOTH `:8080` and `:9091`, unauthenticated `HTTP 401` denial, real Argon2id `/api/firstfactor` SSO authentication with `Remote-User`/`Remote-Groups` header injection for `alice` on `app.lab.internal`, RBAC least-privilege `HTTP 403` denial when `alice` requests `admin.lab.internal`, `HTTP 200` admin authorization for `netadmin` (`group:netsec-admins`), and zero-cleartext HTTPS `:443` wire PCAP proof!

## Topology Diagram
![Authelia v4.39.28 Zero-Trust Forward-Auth Edge Topology](gns3/topology.png)

| Node | Template | Interfaces & IPs | Role |
|---|---|---|---|
| `Corp-Client` | `FRR - LabForge` | `eth0: 10.79.10.10/24` | Corporate workstation testing SSO (`alice` vs `netadmin`); direct `:8080`/`:9091` dropped |
| `Edge-FRR-FW` | `FRR - LabForge` | `eth0: .10.1`, `eth1: 172.16.79.1`, `eth2: .20.1`, `eth3: .30.1` | 4-zone `iptables-nft` default `FORWARD DROP` anti-bypass firewall & wire PCAP sensor |
| `Auth-Edge-Gateway` | `FRR - LabForge` | `eth0: 172.16.79.10/24` | NGINX HTTPS `:443` `auth_request` + Authelia `v4.39.28` (`127.0.0.1:9091`) |
| `Internal-App` | `FRR - LabForge` | `eth0: 10.79.20.10/24` | Protected JSON service (`:8080`) echoing verified `Remote-User` & `Remote-Groups` |
| `WAN-Untrusted` | `FRR - LabForge` | `eth0: 10.79.30.10/24` | Untrusted WAN host testing L3 bypass drops & unauthenticated `HTTP 401` block |

## Prerequisites
- GNS3 2.2.x server (`GNS3_SERVER`, defaulting to `http://127.0.0.1:3080`)
- GNS3 templates: `FRR - LabForge`, `Ethernet switch`, and `NAT` (temporary OOB package provisioning only)
- Python 3.10+ on the host to run `scripts/build_gns3_lab.py`, `scripts/setup_lab.py`, and `scripts/verify.py`

## Replication Paths
### Option A — Import Portable GNS3 Project
1. In GNS3, click **File → Import portable project** and select `gns3/authelia-zerotrust-forward-auth-edge.gns3project`.
2. Start all nodes and run `python3 scripts/setup_lab.py`.

### Option B — Build from Scratch via GNS3 REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Verification & Expected Output
Running `python3 scripts/verify.py` executes 6 live checks and archives `captures/verify-output.txt`, `captures/authelia-alice-app-200.json`, `captures/authelia-admin-200.json`, and `captures/authelia-edge-sso.pcap`:
1. `T1_FW_BLOCKS_DIRECT_APP_AND_AUTHELIA_BYPASS`: `Edge-FRR-FW` drops direct `:8080` and `:9091` from BOTH `WAN-Untrusted` & `Corp-Client`.
2. `T2_UNAUTHENTICATED_REQUESTS_BLOCKED_401`: Unauthenticated requests to `app.lab.internal` & `admin.lab.internal` fail closed with `HTTP 401`.
3. `T3_ALICE_SSO_LOGIN_AND_APP_200_HEADERS`: `alice` (`group:corp-users`) authenticates via `/api/firstfactor` and receives `HTTP 200` on `app.lab.internal` with `Remote-User: alice`.
4. `T4_RBAC_DENIES_ALICE_ON_ADMIN_403`: Authenticated `alice` is blocked with `HTTP 403` on `admin.lab.internal` (requires `group:netsec-admins`).
5. `T5_NETADMIN_SSO_ALLOWED_ON_ADMIN_200`: `netadmin` (`group:netsec-admins`) logs in and receives `HTTP 200` on `admin.lab.internal` with verified group headers.
6. `T6_WIRE_PCAP_ENCRYPTED_SSO_ZERO_LEAK`: `Edge-FRR-FW` `eth1` PCAP confirms encrypted HTTPS `:443` SSO traffic with `cleartext_leak=False`.

## Cleanup
Stop all nodes and close `ag-demo-authelia-zerotrust-forward-auth-edge` in GNS3 when finished.
