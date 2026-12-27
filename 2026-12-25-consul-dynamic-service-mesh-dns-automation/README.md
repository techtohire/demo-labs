# HashiCorp Consul v2.1.1 Dynamic Service Discovery, DNS Failover & NetOps KV Automation (GNS3 Lab)

**Category:** Network Automation  
**Upstream Repository:** [hashicorp/consul](https://github.com/hashicorp/consul) (`30,163★` at discovery • release `v2.1.1`)  
**GNS3 Project Name:** `ag-demo-consul-dynamic-service-mesh-dns-automation`

## Overview & Why HashiCorp Consul Is Trending
[HashiCorp Consul](https://github.com/hashicorp/consul) (`30,163★`, continuously maintained) is the flagship open-source distributed service registry, health-checked DNS engine, and versioned Key-Value (KV) control plane for modern network automation. Instead of hardcoding static backend IPs in load balancers, routers, or DNS zone files, Consul continuously probes every backend endpoint and automatically removes unhealthy nodes from DNS within seconds — and automatically re-admits them the instant they recover!

## Topology Diagram
![Consul Dynamic Service Discovery GNS3 Topology](gns3/topology.png)

## IP Addressing & Interface Table

| Node | GNS3 Template | Interface | IP Address / Mask | Zone / Role |
|------|---------------|-----------|-------------------|-------------|
| `Consul-Server` | `FRR - LabForge` | `eth0` | `10.26.10.10/24` | Consul v2.1.1 Raft Server (`:8500` API/KV, `:8600` DNS) |
| `Consul-Server` | `FRR - LabForge` | `eth1` | DHCP (OOB-NAT) | Bootstrap download only (`DOWN` during tests) |
| `Core-FRR` | `FRR - LabForge` | `eth0/eth1/eth2` | `10.26.10.1`, `172.16.26.1`, `10.26.30.1` | 3-Zone L3 Router |
| `App-Node-A` | `FRR - LabForge` | `eth0` | `172.16.26.11/24` | Primary Corp API (`:8080`, fault-injected & healed) |
| `App-Node-B` | `FRR - LabForge` | `eth0` | `172.16.26.12/24` | Secondary Corp API (`:8080`, failover survivor) |
| `Client-Edge` | `FRR - LabForge` | `eth0` | `10.26.30.10/24` | Routed client resolving `corp-api.service.consul` |

## Two Ways to Replicate

### Option A: Import Portable GNS3 Project
Import `gns3/consul-dynamic-service-mesh-dns-automation.gns3project` in GNS3, start all nodes, and run `python3 scripts/setup_lab.py`.

### Option B: Build From Scratch via GNS3 REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py | tee captures/verify-output.txt
```
Expected summary: `SUMMARY: 6/6 CHECKS PASSED`.  
When done, stop all nodes and close `ag-demo-consul-dynamic-service-mesh-dns-automation` in GNS3.
