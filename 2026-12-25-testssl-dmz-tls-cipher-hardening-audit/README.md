# testssl.sh Routed DMZ TLS Protocol & Cipher Hardening Audit

- **Upstream GitHub Repo:** https://github.com/testssl/testssl.sh (`v3.2.5`, **9,350★** at discovery)
- **Category:** Network Security
- **GNS3 Project:** `ag-demo-testssl-dmz-tls-cipher-hardening-audit`

## Overview & Learning Objectives
Validating TLS posture across perimeter DMZ gateways requires real protocol probing and regression checks before and after hardening. In this 4-node, 3-zone GNS3 lab, **SecOps-TLS-Auditor** runs **`testssl/testssl.sh v3.2.5`** across **Edge-FRR-FW** against **DMZ-Web-Gateway** (`172.16.129.20:8443`), proving first that legacy TLS 1.2 + missing HSTS is caught in JSON output, then hardening the gateway to **TLS 1.3 ONLY + HSTS**, verifying zero TLS 1.2 downgrade from `WAN-Client`, and keeping admin control `:9443` firewalled from WAN.

## Topology Diagram
![Topology Diagram](gns3/topology.png)

| Node | Template | Zone | Interfaces | Role |
|---|---|---|---|---|
| `SecOps-TLS-Auditor` | `FRR-Docker (frrouting/frr:latest)` | SecOps Audit LAN | `eth0: 10.129.10.10/24` | Runs `testssl.sh v3.2.5` JSON audits before/after hardening |
| `Edge-FRR-FW` | `FRR-Docker (frrouting/frr:latest)` | 3-Zone Edge FW | `eth0: 10.129.10.1/24`, `eth1: 172.16.129.1/24`, `eth2: 198.51.100.1/24` | Permits WAN HTTPS `:8443` only; blocks WAN admin `:9443` |
| `DMZ-Web-Gateway` | `FRR-Docker (frrouting/frr:latest)` | DMZ Web Zone | `eth0: 172.16.129.20/24` | HTTPS gateway (`:8443`) + SecOps reload API (`:9443`) |
| `WAN-Client` | `FRR-Docker (frrouting/frr:latest)` | Untrusted WAN | `eth0: 198.51.100.20/24` | Tests TLS 1.2 downgrade rejection, TLS 1.3 + HSTS, admin drop |

## Replication Paths
```bash
export GNS3_SERVER=http://127.0.0.1:3080
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```
Or import `gns3/testssl-dmz-tls-cipher-hardening-audit.gns3project` via **File → Import portable project** in GNS3.

## Cleanup
Stop all nodes and close `ag-demo-testssl-dmz-tls-cipher-hardening-audit` in GNS3.
