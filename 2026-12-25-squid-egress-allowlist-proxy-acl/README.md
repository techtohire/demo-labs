# Squid Zero-Trust Egress Forward Proxy, Domain Allowlist & Method Control Lab (GNS3 Demo #45)

Build and verify a 100% air-gapped 3-zone Zero-Trust egress security lab in GNS3 using **[squid-cache/squid](https://github.com/squid-cache/squid)** (3,200★ on GitHub, Squid v5.5).

## Learning Objectives
- Enforce mandatory proxy egress at the perimeter firewall (`Edge-FRR-FW` default `FORWARD DROP` blocks direct `Corp-Client -> WAN` bypasses).
- Configure Squid `dstdomain` allowlists (`updates.corp.lab`, `api.trusted.lab`) with fail-closed `http_access deny all` so unlisted C2 and exfiltration domains (`evil-c2.attacker.lab`, `exfil.shadow.lab`) receive `HTTP 403 Forbidden` with **0 WAN hits**.
- Block dangerous HTTP methods (`DELETE`, `TRACE`, `PUT`) and non-SSL `CONNECT` tunnel abuse (`CONNECT :22`) via `Safe_ports`, `SSL_ports`, and `forbidden_methods` ACLs.
- Correlate `Via` / `X-Forwarded-For` attribution headers, `/var/log/squid/access.log` (`TCP_MISS/200` vs `TCP_DENIED/403`), and live DMZ wire PCAP (`TCP/3128` + `TCP/80`).

## Topology & IP Plan

![Topology](gns3/topology.png)

| Node | GNS3 Template | Interface / IP | Role |
|---|---|---|---|
| `Corp-Client` | `FRR - LabForge` | `eth0: 10.45.10.10/24` | Internal corporate workstation testing proxy & direct bypass |
| `Edge-FRR-FW` | `FRR - LabForge` | `eth0: 10.45.10.1/24`, `eth1: 172.16.45.1/24`, `eth2: 198.51.100.1/24` | Perimeter router + `iptables-nft` default `FORWARD DROP` + PCAP sensor |
| `DMZ-Squid-Proxy` | `FRR - LabForge` | `eth0: 172.16.45.10/24` | Squid v5.5 Zero-Trust Egress Proxy (`:3128`) |
| `WAN-Sim-Targets` | `FRR - LabForge` | `eth0: 198.51.100.10/24` | Multi-vhost HTTP origin (`ThreadingHTTPServer :80`) tracking per-Host hits |

## Prerequisites
- GNS3 2.2.x server (`GNS3_SERVER`, default `http://127.0.0.1:3080`)
- Templates: `FRR - LabForge`, `Ethernet switch`, `NAT`
- Python 3 + Docker CLI access on the GNS3 host

## Two Replication Paths

### Option A: Import Portable GNS3 Project
1. Open GNS3 → **File → Import portable project** → select `gns3/squid-egress-allowlist-proxy-acl.gns3project`.
2. Run provisioning & verification:
   ```bash
   python3 scripts/setup_lab.py
   python3 scripts/verify.py
   ```

### Option B: Build from Scratch via GNS3 REST API
```bash
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Expected Verification Output (`6/6 PASS`)
- **Check 1:** OOB interfaces `DOWN`; direct `Corp-Client -> WAN (198.51.100.10:80)` bypass dropped by `Edge-FRR-FW`.
- **Check 2:** Allowlisted `updates.corp.lab` and `api.trusted.lab` succeed (`200 OK`) via Squid `:3128` carrying `Via: 1.1 squid-egress-gw.corp.lab` and `X-Forwarded-For: 10.45.10.10`.
- **Check 3:** Unlisted `evil-c2.attacker.lab` and `exfil.shadow.lab` return `HTTP 403` with **0 WAN hits** on `WAN-Sim-Targets`.
- **Check 4:** `DELETE` against an allowlisted domain and `CONNECT updates.corp.lab:22` SSH-tunnel attempt both return `HTTP 403`.
- **Check 5:** `/var/log/squid/access.log` logs both `TCP_MISS/200` and `TCP_DENIED/403` (saved in `captures/squid-access.log`).
- **Check 6:** Real DMZ wire PCAP (`captures/squid-egress.pcap`) captures both `TCP/3128` client-to-proxy and `TCP/80` proxy-to-WAN packets.

## Cleanup
Stop all nodes and close project `ag-demo-squid-egress-allowlist-proxy-acl` in GNS3 when finished.
