# Zero-Trust OAuth 2.1 M2M Network API Gateway & Admin-Plane Isolation with `ory/hydra`

- **Category:** Network Security
- **Upstream Project:** [`ory/hydra`](https://github.com/ory/hydra) (`v26.2.0`, **17,742★**) — Internet-scale OpenID Certified OAuth 2.1 & OpenID Connect server written in Go
- **GNS3 Project Name:** `ag-demo-ory-hydra-oauth21-zero-trust-m2m-api-gateway-lab`

## Overview & Learning Objectives

Static long-lived API keys shared across automation bots cannot be scoped finely or revoked cleanly across distributed microservices. **`ory/hydra`** brings hardened OAuth 2.1 machine-to-machine (`client_credentials`) authentication with **strict separation between its Public API (`:4444`) and Admin API (`:4445`)**, enabling real-time **RFC 7662 token introspection** and instant revocation.

In this 4-node segmented GNS3 Network Security lab, you will:
1. Lock down Ory Hydra's Admin API (`:4445`) at `Edge-Firewall-FRR` (`iptables-nft`) so `NetOps-M2M-Client` is DROPPED on `:4445` while `Core-API-Resource-Server` can still call `/admin/oauth2/introspect`.
2. Mint a scoped opaque OAuth 2.1 access token (`scope=netops:read_routes`) from `Ory-Hydra-IdP` (`:4444/oauth2/token`).
3. Verify live RFC 7662 introspection on `Core-API-Resource-Server` (`:8080`): missing/forged bearer tokens get `HTTP 401`, valid `netops:read_routes` calls to `GET /routes` get `HTTP 200 OK`, and out-of-scope escalation to `POST /flush-bgp` gets `HTTP 403 insufficient_scope`.
4. Revoke the token live via `POST /oauth2/revoke` and prove `Core-API-Resource-Server` immediately rejects the previously valid token with `HTTP 401 token_inactive_or_revoked`!
5. Audit the live Hydra DMZ wire PCAP showing both Public `:4444` token/revoke flows and Admin `:4445` introspection calls with zero WAN leakage.

---

## Topology & Addressing

![Topology](gns3/topology.png)

| Node | GNS3 Template | Role | Interface(s) |
| --- | --- | --- | --- |
| `NetOps-M2M-Client` | `FRR - LabForge` | OAuth 2.1 M2M client (blocked from Hydra Admin `:4445`) | `eth0: 10.184.10.10/24` (gw `10.184.10.1`) |
| `Edge-Firewall-FRR` | `FRR - LabForge` | L3 Perimeter Firewall (`iptables-nft` Admin-plane isolation) | `eth0: .10.1`, `eth1: .20.1`, `eth2: .30.1` |
| `Ory-Hydra-IdP` | `BIRD - LabForge` | `ory/hydra v26.2.0` (`:4444` Public / `:4445` Admin) | `eth0: 10.184.20.10/24` (gw `10.184.20.1`) |
| `Core-API-Resource-Server` | `FRR - LabForge` | Protected Core API (`:8080`) with RFC 7662 introspection | `eth0: 10.184.30.10/24` (gw `10.184.30.1`) |

---

## Replication Paths

### Option A — Import Portable GNS3 Project
Import `gns3/ory-hydra-oauth21-zero-trust-m2m-api-gateway-lab.gns3project`, start all 4 nodes, and run `setup_lab.py` + `verify.py`.

### Option B — Build Fresh via GNS3 REST API
```bash
export GNS3_SERVER=http://127.0.0.1:3080
export HYDRA_BIN=/path/to/hydra

python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

---

## Key Files

- [`gns3/topology.json`](gns3/topology.json), [`gns3/topology.svg`](gns3/topology.svg), [`gns3/topology.png`](gns3/topology.png)
- [`gns3/ory-hydra-oauth21-zero-trust-m2m-api-gateway-lab.gns3project`](gns3/ory-hydra-oauth21-zero-trust-m2m-api-gateway-lab.gns3project) & [`gns3/ory-hydra-oauth21-zero-trust-m2m-api-gateway-lab.gns3`](gns3/ory-hydra-oauth21-zero-trust-m2m-api-gateway-lab.gns3)
- [`configs/hydra.yml`](configs/hydra.yml)
- [`scripts/build_gns3_lab.py`](scripts/build_gns3_lab.py), [`scripts/setup_lab.py`](scripts/setup_lab.py), [`scripts/verify.py`](scripts/verify.py)
- [`captures/verify-output.txt`](captures/verify-output.txt), [`captures/oauth21-audit-trail.json`](captures/oauth21-audit-trail.json), [`captures/hydra-oauth21-dmz.pcap`](captures/hydra-oauth21-dmz.pcap)

---

## Cleanup

Stop all nodes and close `ag-demo-ory-hydra-oauth21-zero-trust-m2m-api-gateway-lab` in GNS3 when finished.
