# Scrapli Concurrent Multi-Router eBGP Audit & Drift Remediation in a 3-Zone GNS3 Lab

- **Featured Open-Source Project:** [`carlmontanari/scrapli`](https://github.com/carlmontanari/scrapli) (**712★**, actively maintained modern Python SSH/NetOps library)
- **Category:** Network Automation
- **GNS3 Project:** `ag-demo-scrapli-async-multirouter-bgp-audit`

## Overview & Learning Objectives
Fast, repeatable network automation demands strict transport security, zero cleartext credentials, and live state verification against real routing protocols. In this hands-on 5-node + L2 OOB management switch GNS3 lab, you will:

1. Isolate out-of-band router management (`172.16.84.0/24`) behind `Mgmt-FRR-FW` (`iptables-nft` default-drop `FORWARD`) so ONLY `Scrapli-Controller` (`10.84.10.10`) can reach `Core-R1` (`172.16.84.11:22`) and `Core-R2` (`172.16.84.12:22`), while `Corp-User` (`10.84.30.10`) is dropped cold.
2. Run live **FRR eBGP (`AS 65101` ↔ `AS 65102`)** over a dedicated `10.84.100.0/30` transit link between `Core-R1` (advertising `10.84.111.0/24`) and `Core-R2` (advertising `10.84.222.0/24`).
3. Enforce **strict SSH host-key pinning (`auth_strict_key=True`)** and passwordless Ed25519 key authentication in `Scrapli` (`GenericDriver`, `transport="system"`), proving unpinned/spoofed host keys fail closed.
4. Execute concurrent multi-router eBGP audits (`vtysh -c "show bgp ipv4 unicast summary json"` + `show ip route bgp json`), detect live injected BGP peer shutdown & prefix withdrawal drift, and push automated Scrapli remediation to restore full eBGP convergence.
5. Verify encrypted SSHv2 wire traffic on `Mgmt-FRR-FW` (`captures/scrapli-ssh.pcap`) with zero cleartext commands and zero `Corp-User` packets reaching the management segment.

## Topology
![Scrapli Multi-Router eBGP Audit Topology](gns3/topology.png)

| Node | Template | Interfaces & IPs | Role |
|---|---|---|---|
| `Scrapli-Controller` | `FRR - LabForge` | `eth0: 10.84.10.10/24` | `carlmontanari/scrapli` concurrent SSHv2 automation host |
| `Corp-User` | `FRR - LabForge` | `eth0: 10.84.30.10/24` | Unauthorized user blocked from `172.16.84.0/24:22` |
| `Mgmt-FRR-FW` | `FRR - LabForge` | `eth0 .10.1`, `eth1 .84.1`, `eth2 .30.1` | 3-Zone OOB management firewall (`FORWARD DROP`) |
| `Core-R1` | `FRR - LabForge` | `eth0 172.16.84.11/24`, `eth1 10.84.100.1/30` | FRR eBGP `AS 65101`, advertises `10.84.111.0/24` |
| `Core-R2` | `FRR - LabForge` | `eth0 172.16.84.12/24`, `eth1 10.84.100.2/30` | FRR eBGP `AS 65102`, advertises `10.84.222.0/24` |

## Prerequisites
- GNS3 2.2+ (`GNS3_SERVER`, default `http://127.0.0.1:3080`) with templates: `FRR - LabForge`, `Ethernet switch`, `NAT`.
- Python 3.10+ and Docker CLI access on the GNS3 compute node.

## Replication Paths
### Option A: Import Portable GNS3 Project
Import [`gns3/scrapli-async-multirouter-bgp-audit.gns3project`](gns3/scrapli-async-multirouter-bgp-audit.gns3project) via **File -> Import portable project**, start nodes, and run `python3 scripts/setup_lab.py`.

### Option B: Build from Scratch via REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Verification (`scripts/verify.py`)
Runs 6 live automated tests saved to [`captures/verify-output.txt`](captures/verify-output.txt) along with [`captures/baseline-audit.json`](captures/baseline-audit.json), [`captures/drift-audit.json`](captures/drift-audit.json), [`captures/remediated-audit.json`](captures/remediated-audit.json), and [`captures/scrapli-ssh.pcap`](captures/scrapli-ssh.pcap).

## Cleanup
Stop all nodes and close `ag-demo-scrapli-async-multirouter-bgp-audit` in GNS3 when done.
