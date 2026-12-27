# Caddy v2.11.9 Automatic Internal PKI, Active HA Failover & Zero-Downtime Admin API Lab

- **Upstream GitHub Repository:** [caddyserver/caddy](https://github.com/caddyserver/caddy) (80,473★, `v2.11.9`)
- **Category:** Network Security
- **GNS3 Project:** `ag-demo-caddy-internal-pki-dmz-gateway`

## Overview
Deploy **Caddy v2.11.9** across a 3-zone routed DMZ in GNS3 (`WAN-Client` ↔ `Edge-FRR` ↔ `Caddy-GW` ↔ `App-Blue` & `App-Green`):
1. Automatic internal Enterprise Root/Intermediate PKI (`tls internal`) + automatic HTTP→HTTPS `308` upgrades + strict HSTS/CSP/DENY headers (stripping `Server` banner!).
2. Active round-robin load balancing across `App-Blue` (`172.16.210.11:8080`) and `App-Green` (`172.16.210.12:8080`) with 2-second `/health` probes.
3. Live backend crash (`App-Blue` killed) proving sub-3-second automatic failover to `App-Green` with ZERO HTTP 502 errors!
4. Zero-downtime live security policy reload via Caddy's `:2019/load` Admin API (same PID!) immediately blocking `/internal-debug/*` with `403 Forbidden`!

![Topology](gns3/topology.png)

## Replication Paths
- **Option A:** Import `gns3/caddy-internal-pki-dmz-gateway.gns3project` in GNS3, start nodes, run `scripts/deploy_lab.py` & `scripts/verify.py`.
- **Option B:** `python3 scripts/build_gns3_lab.py && python3 scripts/deploy_lab.py && python3 scripts/verify.py`
