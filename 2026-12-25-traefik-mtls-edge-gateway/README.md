# Traefik v3.8.3 Zero-Trust mTLS Edge Gateway, Rate-Limit & IP-Allowlist Lab in GNS3

- **Featured Open-Source Project:** [traefik/traefik](https://github.com/traefik/traefik) (**66,181★** on GitHub at discovery, cloud-native Go edge security proxy, v3.8.3)
- **Category:** Network Security
- **Date:** 2026-12-25
- **GNS3 Project Name:** `ag-demo-traefik-mtls-edge-gateway`

## Overview & Learning Objectives

Deploy **Traefik v3.8.3** as a Zero-Trust Edge Security Gateway inside a routed 3-zone GNS3 network (`WAN` → `Edge-FRR` → `Traefik-GW` → `Backend-API` & `Admin-Jump`), enforcing four layered controls simultaneously:
- **Mutual TLS (`RequireAndVerifyClientCert`):** Rejects both unauthenticated and rogue self-signed client certificates at the TLS handshake before a single HTTP byte reaches `Backend-API`.
- **Security Headers Middleware:** Injects `Strict-Transport-Security`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, and `X-Gateway-Engine`.
- **Token-Bucket Rate Limiting (`average: 2, burst: 3`):** Enforces `HTTP 429 Too Many Requests` under burst abuse.
- **L7 Route-Specific IP Allowlist (`ipAllowList`):** Blocks `/admin` from untrusted WAN (`HTTP 403`) even WITH a valid client certificate while allowing internal `Admin-Jump` (`172.16.170.20` → `HTTP 200 OK`).

## Lab Topology

![Traefik v3.8.3 mTLS Edge Gateway Topology](gns3/topology.png)

## Replication Paths

```bash
export GNS3_SERVER=http://127.0.0.1:3080
python3 scripts/build_gns3_lab.py
python3 scripts/deploy_lab.py
python3 scripts/verify.py
```
Or import `gns3/traefik-mtls-edge-gateway.gns3project` directly in GNS3.
