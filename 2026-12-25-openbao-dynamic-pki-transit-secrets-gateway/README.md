# OpenBao Dynamic X.509 PKI & Transit Encryption Secrets Gateway

- **Upstream GitHub Repo:** https://github.com/openbao/openbao (`v2.7.4`, **9,851★** at discovery)
- **Category:** Network Security
- **GNS3 Project:** `ag-demo-openbao-dynamic-pki-transit-secrets-gateway`

## Overview & Learning Objectives
Eliminating static long-lived TLS certificates and plaintext credentials requires centralized dynamic secrets management behind strict perimeter controls. In this 4-node, 3-zone GNS3 lab, **OpenBao-Secrets-GW** (`openbao/openbao v2.7.4`) sits in an isolated DMZ behind **Edge-FRR-FW** blocking all WAN probes while serving **App-Workload** with short-lived dynamic X.509 certificates (`pki/issue/netops-role`), Transit Encryption-as-a-Service (`transit/encrypt/netops-bgp-key`), and least-privilege HCL policies denying access to admin secrets (`HTTP 403`).

## Topology Diagram
![Topology Diagram](gns3/topology.png)

| Node | Template | Zone | Interfaces | Role |
|---|---|---|---|---|
| `App-Workload` | `FRR-Docker (frrouting/frr:latest)` | App LAN | `eth0: 10.132.10.10/24` | Requests dynamic PKI certs, Transit crypto & tests HCL policy denial |
| `Edge-FRR-FW` | `FRR-Docker (frrouting/frr:latest)` | 3-Zone Edge FW | `eth0: 10.132.10.1/24`, `eth1: 172.16.132.1/24`, `eth2: 198.51.100.1/24` | Permits App→DMZ:8200 only; drops WAN probes & captures PCAP |
| `OpenBao-Secrets-GW` | `FRR-Docker (frrouting/frr:latest)` | DMZ Secrets Vault | `eth0: 172.16.132.10/24` | `openbao v2.7.4` with PKI CA, Transit EaaS & HCL RBAC (`:8200`) |
| `WAN-Attacker` | `FRR-Docker (frrouting/frr:latest)` | Untrusted WAN | `eth0: 198.51.100.20/24` | Unauthorized WAN probe dropped at `Edge-FRR-FW` |

## Replication Paths
```bash
export GNS3_SERVER=http://127.0.0.1:3080
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```
Or import `gns3/openbao-dynamic-pki-transit-secrets-gateway.gns3project` via **File → Import portable project** in GNS3.

## Cleanup
Stop all nodes and close `ag-demo-openbao-dynamic-pki-transit-secrets-gateway` in GNS3.
