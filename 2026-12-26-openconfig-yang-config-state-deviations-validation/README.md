# OpenConfig YANG Data Modeling Deep Dive in GNS3: config/state Pattern, Vendor Deviations & Validation

- **Companion Live GNS3 Lab for:** [OpenConfig YANG Data Modeling Deep Dive: config/state Pattern, Vendor Deviations & Validation](https://www.youtube.com/watch?v=XfEycfGXl0s)
- **Featured Open-Source Projects:**
  - [openconfig/public](https://github.com/openconfig/public) (Official OpenConfig YANG Models)
  - [openconfig/gnmic](https://github.com/openconfig/gnmic) (`v0.50.0`, Official OpenConfig gNMI CLI Client)
  - [mbj4668/pyang](https://github.com/mbj4668/pyang) (`2.7.1`, RFC 7950 YANG Validator & Deviation Tree Compiler)
  - [CZ-NIC/yangson](https://github.com/CZ-NIC/yangson) (RFC 7951 JSON Data-Model Validation Engine)
- **Category:** Network Automation
- **GNS3 Project:** `ag-demo-openconfig-yang-config-state-deviations-validation`

## Overview & Learning Objectives
This complete, live hands-on GNS3 lab turns every core concept of OpenConfig YANG modeling into live commands running against **dual real Arista cEOS 4.37.0F routers (`AS 65401 <-> AS 65402`)** behind a stateful `Edge-FRR-FW` firewall:
1. **`config` vs `state` Twin-Container Pattern (`pyang` + Live gNMI):** Inspect `openconfig-interfaces.yang` (`+--rw config` intended configuration vs `+--ro state` applied & operational state), push a live `gnmic set` update to `/interfaces/interface[name=Ethernet1]/config/description` on **Arista-cEOS1**, verify `/state/description` converges immediately alongside `oper-status: UP` and live `arista-intf-augments:*` telemetry, and prove that attempting `gnmic set` against read-only `/state/oper-status` is **rejected by live cEOS**!
2. **Real Vendor Deviations & Augments (`pyang --deviation-module` + Live gNMI `Capabilities`):** Compile `configs/corp-ceos-interfaces-deviations.yang` (`deviate not-supported` on `loopback-mode` & `68..9214` MTU range) AND query live gNMI `Capabilities` from **Arista-cEOS1 (`10.140.20.11:6030`)** and **Arista-cEOS2 (`10.140.20.12:6030`)** returning **303 YANG models** (**133 OpenConfig models**, **43 real Arista vendor deviation modules** such as `arista-bgp-deviations` & `arista-qos-notsupported-deviations`, and **37 Arista vendor augment modules** such as `arista-intf-augments`)!
3. **Pre-Flight RFC 7951 Validation Gate (`yangson`):** Validate OpenConfig JSON payloads BEFORE sending a single gNMI RPC — approving valid payloads while rejecting read-only `state` writes (`SchemaError`), `uint16` MTU overflows (`70000`, `YangTypeError`), and unknown leaves!
4. **Live OpenConfig eBGP State (`AS 65401 <-> AS 65402`) & PCAP Proof:** Verify `openconfig-network-instance` BGP `state/session-state == ESTABLISHED` on both routers while `Edge-FRR-FW` drops all untrusted WAN gNMI probes (`wan_pkts=0`).

## Topology & IP Allocation
![Topology Diagram](gns3/topology.png)

| Node | GNS3 Template | Zone | Interfaces & IPs | Role |
|---|---|---|---|---|
| `NetOps-YANG-Controller` | `FRR - LabForge (frrouting/frr:latest)` | Automation LAN | `eth0: 10.140.10.10/24` | `pyang 2.7.1`, `yangson`, `gnmic v0.50.0` |
| `Edge-FRR-FW` | `FRR - LabForge (frrouting/frr:latest)` | Perimeter FW | `eth0: 10.140.10.1/24`, `eth1: 10.140.20.1/24`, `eth2: 198.51.100.1/24` | Stateful `iptables-nft` gNMI perimeter firewall |
| `Mgmt-Switch` | `Ethernet switch` | Mgmt Fabric | `p0: FW`, `p1: cEOS1`, `p2: cEOS2` | L2 management fabric (`10.140.20.0/24`) |
| `Arista-cEOS1` | `Arista cEOS-lab (ceos:4.37.0F)` | Fabric (`AS 65401`) | `eth0: 10.140.20.11/24`, `Ethernet1: 172.16.140.1/30`, `Lo0: 10.140.255.1/32` | Live OpenConfig gNMI `:6030` + eBGP |
| `Arista-cEOS2` | `Arista cEOS-lab (ceos:4.37.0F)` | Fabric (`AS 65402`) | `eth0: 10.140.20.12/24`, `Ethernet1: 172.16.140.2/30`, `Lo0: 10.140.255.2/32` | Live OpenConfig gNMI `:6030` + eBGP peer |
| `WAN-Attacker` | `FRR - LabForge (frrouting/frr:latest)` | Untrusted WAN | `eth0: 198.51.100.20/24` | External unauthorized gNMI prober (dropped) |

## Replication Paths
### Path A — Import Portable GNS3 Project
1. **File -> Import portable project** -> `gns3/openconfig-yang-config-state-deviations-validation.gns3project`.
2. Start all nodes (wait ~25s for dual Arista cEOS routers to boot), then run:
```bash
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

### Path B — Build from Scratch via REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Verification & Cleanup
`scripts/verify.py` executes all 6 live end-to-end checks and saves real outputs to `captures/verify-output.txt`, `captures/pyang-yangson-validation.json`, `captures/ceos1-gnmi-capabilities.json`, `captures/ceos2-gnmi-capabilities.json`, `captures/ceos1-openconfig-if-config-state.json`, `captures/ceos1-openconfig-bgp-state.json`, `captures/ceos2-openconfig-bgp-state.json`, and `captures/openconfig-gnmi-fabric.pcap`. Stop all nodes and close `ag-demo-openconfig-yang-config-state-deviations-validation` in GNS3 when finished.
