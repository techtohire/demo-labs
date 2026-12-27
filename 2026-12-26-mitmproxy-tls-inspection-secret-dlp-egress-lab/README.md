# mitmproxy/mitmproxy v12.3.2 — Enterprise TLS Inspection, Secret-Exfiltration DLP & Egress Enforcement Lab

- **Upstream Repository:** [mitmproxy/mitmproxy](https://github.com/mitmproxy/mitmproxy) (**48,108★** at discovery time, MIT)
- **Category:** Network Security / TLS Inspection & Data Loss Prevention (DLP)
- **GNS3 Project:** `ag-demo-mitmproxy-tls-inspection-secret-dlp-egress-lab`

## Overview & Learning Objectives

[Mitmproxy](https://github.com/mitmproxy/mitmproxy) is one of the world's most popular open-source TLS-capable intercepting HTTP/HTTPS proxies and programmable Python traffic-inspection engines. In enterprise security architectures, outbound HTTPS encryption blinds traditional perimeter firewalls to credential leaks — unless traffic is forced through a TLS-inspecting security gateway.

In this air-gapped 4-node GNS3 lab, you enforce a **mandatory hairpin TLS egress architecture** on `Edge-Firewall` (`iptables-nft`), deploy **`mitmdump v12.3.2`** with full **dual-leg certificate verification** (Enterprise Root CA on the client leg + SaaS Root CA on the upstream leg), run a programmable Python DLP addon (`configs/dlp_guard.py`) that blocks AWS keys, production Bearer tokens, and hot-reloaded custom codenames inside encrypted HTTPS payloads with `HTTP 403`, and prove zero secret leakage on both `External-SaaS-API` and a live GNS3 wire PCAP.

## Topology Diagram

![Mitmproxy TLS Inspection & DLP Topology](gns3/topology.png)

### Node, Interface & IP Table

| Node | GNS3 Template | Interface | IPv4 / CIDR | Role |
|---|---|---|---|---|
| `Corp-Workstation` | `FRR - LabForge` | `eth0` | `10.167.10.10/24` | HTTPS client trusting Enterprise Mitmproxy CA |
| `Edge-Firewall` | `FRR - LabForge` | `eth0` / `eth1` / `eth2` | `.10.1` / `.20.1` / `.30.1` | 3-zone L3 router enforcing mandatory hairpin proxy (`iptables-nft`) |
| `Mitmproxy-TLS-Gateway` | `BIRD - LabForge` | `eth0` | `10.167.20.10/24` | `mitmdump v12.3.2` (`:8080`), `dlp_guard.py` addon & Policy API (`:9090`) |
| `External-SaaS-API` | `FRR - LabForge` | `eth0` | `10.167.30.10/24` | TLS 1.3 HTTPS server (`saas.external.lab:443`) verifying zero leakage |

## Prerequisites

- Local GNS3 server (`GNS3_SERVER`, default `http://127.0.0.1:3080`)
- GNS3 Docker templates: `FRR - LabForge` and `BIRD - LabForge`
- Python 3.9+, `openssl` CLI, and official Linux x86_64 `mitmdump` (`v12.3.2`) binary in `MITMPROXY_BIN_DIR` (default `/usr/local/bin`)

## Replication Paths

### Option A — Import Portable GNS3 Project
1. Import `gns3/mitmproxy-tls-inspection-secret-dlp-egress-lab.gns3project` via **File → Import portable project**.
2. Start all 4 nodes, then run `scripts/setup_lab.py` and `scripts/verify.py`.

### Option B — Build From Scratch via GNS3 REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
export MITMPROXY_BIN_DIR="/path/to/mitmproxy-12.3.2"

python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Verification Checks (`scripts/verify.py`)

1. **Hairpin Bypass Blocked & CA Trust Enforced:** Direct `Corp-Workstation → External-SaaS-API` HTTPS dropped by `Edge-Firewall`; untrusted client rejected by TLS certificate verification.
2. **Clean HTTPS Inspected & Tagged:** Valid HTTPS POST succeeds (`200 OK`) with `X-DLP-Inspected: mitmproxy-12.3.2` and upstream TLS verified against `saas-ca.pem`.
3. **Secret Exfiltration Blocked Inside TLS:** Encrypted POST payloads containing AWS `AKIA...` keys or `Bearer sk-prod-...` headers return `HTTP 403 Forbidden` before reaching `External-SaaS-API`.
4. **Authenticated Dynamic Policy Hot-Reload:** Unauthenticated `POST /dlp-policy` returns `401`; authenticated `X-API-Key` call returns `200` and hot-blocks `Project-Orion-X99` with zero proxy restart.
5. **Zero Leakage Audit:** `External-SaaS-API` log proves zero secrets arrived; `mitmproxy-dlp-sample.jsonl` records every `ALLOW` and `BLOCK` decision.
6. **Wire PCAP Forensics:** `captures/mitmproxy-external-egress.pcap` confirms TLS `:443` traffic originates strictly from `Mitmproxy-TLS-Gateway`, zero packets from `Corp-Workstation`, zero secrets on wire, and zero WAN traffic.

## Files Included

- `gns3/mitmproxy-tls-inspection-secret-dlp-egress-lab.gns3project` & `gns3/mitmproxy-tls-inspection-secret-dlp-egress-lab.gns3`
- `gns3/topology.json`, `gns3/topology.svg`, `gns3/topology.png`
- `configs/dlp_guard.py`, `configs/external-saas-https.py`
- `scripts/build_gns3_lab.py`, `scripts/setup_lab.py`, `scripts/verify.py`
- `captures/verify-output.txt`, `captures/mitmproxy-dlp-sample.jsonl`, `captures/mitmproxy-external-egress.pcap`
- `demo-walkthrough.md` & `metadata.json`
