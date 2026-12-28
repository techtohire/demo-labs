# Traefik v3.8.3 Zero-Trust mTLS, IPAllowList & RateLimit Edge Gateway Lab (GNS3)

- **Featured GitHub Project:** [traefik/traefik](https://github.com/traefik/traefik) (**66,187★**, cloud-native edge router & zero-trust reverse proxy, `v3.8.3`)
- **Category:** Network Security
- **GNS3 Project:** `ag-demo-traefik-edge-mtls-ipallowlist-ratelimit`

## Overview & Learning Objectives

Exposing internal microservices without layered transport and middleware enforcement leaves APIs vulnerable to credential theft, lateral subnet pivoting, and request flooding. In this 3-zone air-gapped GNS3 lab, you will:

1. Lock down direct L3 forwarding (`iptables-nft FORWARD DROP`) on `Traefik-Edge-GW` so neither `Corp-Client` nor `Guest-Untrusted` can bypass Traefik to reach `Backend-API` (`172.16.70.10:8080`).
2. Enforce strict **mutual TLS (`RequireAndVerifyClientCert`)** in **Traefik `v3.8.3`** so unauthenticated TLS clients are rejected at handshake time.
3. Layer Traefik's **`ipAllowList`** (`10.70.10.0/24` only) so `Guest-Untrusted` (`10.70.30.10`) receives **`HTTP 403 Forbidden`** even when holding a valid lab client certificate.
4. Verify authorized `Corp-Client` requests receive **`HTTP 200 OK`** plus Traefik security headers (`X-Frame-Options: DENY`, `Strict-Transport-Security`, `X-Content-Type-Options: nosniff`), and prove **`rateLimit`** triggers **`HTTP 429 Too Many Requests`** under burst load with an encrypted `:443` wire PCAP (`cleartext_leak=False`).

## Topology

![Traefik v3.8.3 Zero-Trust Edge Gateway Topology](gns3/topology.png)

| Node | Template | Interface | IPv4 Address | Zone / Role |
|---|---|---|---|---|
| `Corp-Client` | `FRR - LabForge` | `eth0` | `10.70.10.10/24` | Authorized Corp Subnet (Valid mTLS Cert) |
| `Guest-Untrusted` | `FRR - LabForge` | `eth0` | `10.70.30.10/24` | Untrusted Guest Subnet (403 IPAllowList) |
| `Traefik-Edge-GW` | `FRR - LabForge` | `eth0` / `eth1` / `eth2` | `10.70.10.1` / `172.16.70.1` / `10.70.30.1` | Traefik `v3.8.3` `:443` + Anti-Bypass FW |
| `Backend-API` | `FRR - LabForge` | `eth0` | `172.16.70.10/24` | Protected Internal HTTP API (`:8080`) |

## Prerequisites

- Local GNS3 `2.2.x` server (`GNS3_SERVER`, defaulting to `http://127.0.0.1:3080`)
- GNS3 templates: `FRR - LabForge`, `Ethernet switch`, `NAT`
- Docker CLI & Python `3.10+` on the GNS3 host

## Replication Paths

### Option A: Import Portable GNS3 Project
1. In GNS3 GUI: **File -> Import portable project** and select `gns3/traefik-edge-mtls-ipallowlist-ratelimit.gns3project`.
2. Start nodes and run `python3 scripts/setup_lab.py`.

### Option B: Build from Scratch via REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
```

## Step-by-Step Verification

```bash
python3 scripts/verify.py
```

Expected results (`6/6 PASS`):
- `T1_ANTI_BYPASS_BLOCKS_DIRECT_BACKEND`: Both clients blocked from direct `:8080` backend access.
- `T2_MTLS_REJECTS_MISSING_CLIENT_CERT`: Missing client cert rejected during TLS handshake.
- `T3_IPALLOWLIST_BLOCKS_GUEST_403_WITH_CERT`: Guest subnet blocked with `HTTP 403` even with a valid cert.
- `T4_CORP_MTLS_200_AND_SEC_HEADERS`: Authorized `Corp-Client` gets `200 OK` + backend payload + 4 security headers.
- `T5_TRAEFIK_RATELIMIT_429_ENFORCED`: Burst traffic triggers `HTTP 429 Too Many Requests`.
- `T6_WIRE_PCAP_ENCRYPTED_MTLS_ZERO_LEAK`: Encrypted `:443` PCAP captured with `cleartext_leak=False`.

## Cleanup

Stop all nodes and close the GNS3 project when finished.
