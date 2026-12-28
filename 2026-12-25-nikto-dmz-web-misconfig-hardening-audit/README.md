# Nikto Perimeter Web Server Misconfiguration Audit & NGINX Hardening Lab (GNS3)

- **Upstream Repository:** [sullo/nikto](https://github.com/sullo/nikto) (**10,940★** at discovery, `Nikto 2.6.1`)
- **Category:** Open-Source Security Tools
- **GNS3 Project:** `ag-demo-nikto-dmz-web-misconfig-hardening-audit`

## Overview & Learning Objectives
**Nikto** is one of the industry's most trusted open-source web server security scanners for catching missing HTTP hardening headers, version disclosure banners, and accidentally exposed backup/robots files. In this air-gapped 3-zone GNS3 lab, you will:
1. Enforce strict scanner scoping on `Edge-FRR-FW` so `Sec-Scanner` can audit `DMZ-Web-Target:80` while `Internal-Vault:8200` remains completely unreachable.
2. Run a **Phase 1 Nikto JSON audit** against an unhardened NGINX server (`server_tokens on`, missing security headers, exposed `/robots.txt` & `/backup.sql`).
3. Apply **Phase 2 NGINX hardening** (`server_tokens off`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Content-Security-Policy`, blocking `/backup.sql` & `/robots.txt` leaks) and re-run Nikto to prove remediation quantitatively.
4. Capture and verify live Nikto HTTP audit traffic on `Edge-FRR-FW eth1` PCAP.

## Topology Diagram
![Nikto Web Audit Topology](gns3/topology.png)

| Node | GNS3 Template | Interfaces & Lab IPs | Role |
|---|---|---|---|
| `Sec-Scanner` | `FRR - LabForge` | `eth0: 10.64.10.10/24` (`eth1` DOWN) | Authorized Nikto 2.6.1 web audit node |
| `Edge-FRR-FW` | `FRR - LabForge` | `eth0: 10.64.10.1/24`, `eth1: 172.16.64.1/24`, `eth2: 10.64.30.1/24` | Stateful `iptables-nft` firewall + `eth1` PCAP |
| `DMZ-Web-Target` | `FRR - LabForge` | `eth0: 172.16.64.10/24` (`eth1` DOWN) | NGINX DMZ web server (Phase 1 baseline → Phase 2 hardened) |
| `Internal-Vault` | `FRR - LabForge` | `eth0: 10.64.30.10/24` (`eth1` DOWN) | Isolated internal vault (`:8200`) blocked from scanner |

## Replication Paths
### Option A — Import Portable GNS3 Project
Import `gns3/nikto-dmz-web-misconfig-hardening-audit.gns3project`, start nodes, and run `python3 scripts/setup_lab.py` + `python3 scripts/verify.py`.

### Option B — Build From Scratch via GNS3 REST API
```bash
export GNS3_SERVER=http://127.0.0.1:3080
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Cleanup
Stop all nodes and close `ag-demo-nikto-dmz-web-misconfig-hardening-audit` in GNS3 when finished.
