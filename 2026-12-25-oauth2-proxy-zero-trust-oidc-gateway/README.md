# OAuth2-Proxy v7.15.6 Zero-Trust OIDC / RS256 JWT Identity-Aware Gateway (GNS3 Lab)

**Category:** Network Security  
**Upstream Repository:** [oauth2-proxy/oauth2-proxy](https://github.com/oauth2-proxy/oauth2-proxy) (`15,530★` at discovery • release `v7.15.6`)  
**GNS3 Project Name:** `ag-demo-oauth2-proxy-zero-trust-oidc-gateway`

## Overview & Why OAuth2-Proxy Is Trending
[OAuth2-Proxy](https://github.com/oauth2-proxy/oauth2-proxy) (`15,530★`, actively maintained with daily commits) is the industry-standard open-source **Zero-Trust Identity-Aware Reverse Proxy** protecting internal dashboards, Kubernetes tools, Prometheus/Grafana UIs, and legacy network management portals that lack built-in SSO or OIDC authentication.

In this hands-on 3-zone routed GNS3 Network Security lab, you combine **Layer 3/4 perimeter isolation (`Edge-FRR` default-DROP `iptables-nft`)** with **Layer 7 cryptographic OIDC/RS256 JWT identity enforcement (`OAuth2-Proxy v7.15.6`)** so NO WAN traffic can reach `Internal-Admin-App` (`10.250.30.10:8080`) without passing BOTH the firewall AND live JWKS signature + `corp.example` domain verification!

## Learning Objectives
1. Enforce a strict default-DROP `iptables-nft` Zero-Trust perimeter on `Edge-FRR` blocking direct WAN→Internal bypass (`wan_bypass_drop`).
2. Deploy `oauth2-proxy v7.15.6` in the DMZ (`172.16.250.10:4180`) connected to a live RFC 7517/7519 RS256 OIDC Discovery & JWKS Identity Provider (`10.250.30.10:5556`).
3. Prove fail-closed rejection of unauthenticated traffic, cryptographically forged RS256 JWTs, AND validly signed JWTs from unauthorized email domains (`evil.example`).
4. Prove verified `alice@corp.example` RS256 JWTs are validated against live JWKS, proxied across `Edge-FRR`, and enriched with trusted `X-Forwarded-Email` & `X-Forwarded-User` headers.
5. Capture wire-level GNS3 DMZ PCAP (`captures/oauth2-proxy-zt-dmz.pcap`), OAuth2-Proxy identity audit logs (`captures/oauth2-proxy-access.log`), and live JWKS JSON (`captures/oidc-jwks-snapshot.json`).

## Topology Diagram
![OAuth2-Proxy Zero-Trust GNS3 Topology](gns3/topology.png)

## IP Addressing & Interface Table

| Node | GNS3 Template | Interface | IP Address / Mask | Zone / Role |
|------|---------------|-----------|-------------------|-------------|
| `WAN-Client` | `FRR - LabForge` | `eth0` | `10.250.10.10/24` | Untrusted WAN client / adversary (gw `10.250.10.1`) |
| `Edge-FRR` | `FRR - LabForge` | `eth0` | `10.250.10.1/24` | WAN gateway + default-DROP `iptables-nft` ACL |
| `Edge-FRR` | `FRR - LabForge` | `eth1` | `172.16.250.1/24` | DMZ gateway + GNS3 wire PCAP tap |
| `Edge-FRR` | `FRR - LabForge` | `eth2` | `10.250.30.1/24` | Protected Internal zone gateway |
| `OAuth2-Proxy-GW` | `FRR - LabForge` | `eth0` | `172.16.250.10/24` | `oauth2-proxy v7.15.6` (`:4180`, gw `172.16.250.1`) |
| `OAuth2-Proxy-GW` | `FRR - LabForge` | `eth1` | DHCP (OOB-NAT) | Bootstrap binary download only (`DOWN` during tests) |
| `Internal-App-IdP` | `FRR - LabForge` | `eth0` | `10.250.30.10/24` | RS256 OIDC IdP (`:5556`) & `Internal-Admin-App` (`:8080`) |

## Prerequisites
- GNS3 Server `2.2.x` (`GNS3_SERVER`, default `http://127.0.0.1:3080`)
- GNS3 Templates: `FRR - LabForge` (Docker, Alpine Linux) and built-in `NAT`
- Local Python 3 (`3.9+`) and Docker CLI access

## Two Ways to Replicate

### Option A: Import Portable GNS3 Project
1. In GNS3 GUI: **File → Import portable project** → select `gns3/oauth2-proxy-zero-trust-oidc-gateway.gns3project`.
2. Start all nodes and run `python3 scripts/setup_lab.py`.

### Option B: Build From Scratch via GNS3 REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
```

## Verification & Cleanup
```bash
python3 scripts/verify.py | tee captures/verify-output.txt
```
Expected summary: `SUMMARY: 6/6 CHECKS PASSED`.  
When done, stop all nodes and close `ag-demo-oauth2-proxy-zero-trust-oidc-gateway` in GNS3.
