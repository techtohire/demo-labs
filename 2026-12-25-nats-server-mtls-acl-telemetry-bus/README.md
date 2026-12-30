# NATS Server TLS 1.3 & Subject-ACL Routed Telemetry Bus

- **Upstream GitHub Repo:** https://github.com/nats-io/nats-server (`v2.15.4`, **21,446★** at discovery)
- **Category:** Network Monitoring
- **GNS3 Project:** `ag-demo-nats-server-mtls-acl-telemetry-bus`

## Overview & Learning Objectives
Modern NetOps and SecOps telemetry pipelines demand low-latency pub/sub messaging with strict transport encryption and least-privilege subject isolation. In this 5-node, 4-zone GNS3 lab, **NATS-Broker** (`nats-io/nats-server v2.15.4`) sits in a segmented DMZ behind **Edge-FRR-FW**, enforcing mandatory TLS 1.3 (`:4222`), per-user subject RBAC (`sensor` may publish ONLY `telemetry.netops.>`; `soc_reader` may subscribe ONLY `telemetry.netops.>`), and exposing live broker metrics on `:8222/varz`.

## Topology Diagram
![Topology Diagram](gns3/topology.png)

| Node | Template | Zone | Interfaces | Role |
|---|---|---|---|---|
| `Edge-Telemetry-Sensor` | `FRR-Docker (frrouting/frr:latest)` | Sensor LAN | `eth0: 10.127.10.10/24` | Publishes TLS 1.3 telemetry & tests RBAC/plaintext enforcement |
| `Edge-FRR-FW` | `FRR-Docker (frrouting/frr:latest)` | 4-Zone Edge FW | `eth0: 10.127.10.1/24`, `eth1: 172.16.127.1/24`, `eth2: 172.16.128.1/24`, `eth3: 198.51.100.1/24` | Stateful iptables-nft blocking WAN probes & lateral Sensor→SOC |
| `NATS-Broker` | `FRR-Docker (frrouting/frr:latest)` | DMZ Messaging Bus | `eth0: 172.16.127.10/24` | `nats-server v2.15.4` TLS 1.3 `:4222` + HTTP `/varz` `:8222` |
| `SOC-Consumer` | `FRR-Docker (frrouting/frr:latest)` | SOC Analytics Zone | `eth0: 172.16.128.20/24` | Subscribes to `telemetry.netops.>` over TLS 1.3 & polls `/varz` |
| `WAN-Attacker` | `FRR-Docker (frrouting/frr:latest)` | Untrusted WAN | `eth0: 198.51.100.20/24` | Unauthorized WAN probe blocked at `Edge-FRR-FW` |

## Replication Paths
```bash
export GNS3_SERVER=http://127.0.0.1:3080
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```
Or import `gns3/nats-server-mtls-acl-telemetry-bus.gns3project` via **File → Import portable project** in GNS3.

## Cleanup
Stop all nodes and close `ag-demo-nats-server-mtls-acl-telemetry-bus` in GNS3.
