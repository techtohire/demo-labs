# Lab Topology & Addressing Plan (`rita-zeek-qwen`)

All addresses use RFC 1918 private space (`10.0.0.0/8`, `192.168.122.0/24`) and RFC 5737 documentation space (`198.51.100.0/24`). No real-world hostnames or external targets are used.

## ASCII Topology Diagram

```text
                       +------------------+
                       |       nat0       |
                       | 192.168.122.0/24 |
                       +--------+---------+
                                | eth0 (DHCP)
                       +--------+---------+
                       |      sensor      |
                       |  Ubuntu 24.04    |
                       | Zeek + RITA v5   |
                       +---+----------+---+
                 eth1      |          | eth2 (SPAN, NO IP, promisc)
             10.20.0.50/24 |          |
                           | eth3     | eth4 (OVS mirror out)
  +------------+ eth1  +---+----------+---+  eth0  +-----------+  eth1    +------------+  eth1    +-----------+  eth1    +------------------+
  |   wkstn1   +-------+     ovs-br1      +--------+  vyos-r1  +----------+  frr-core  +----------+  vyos-r2  +----------+      c2srv       |
  | 10.20.0.10 |       | Open vSwitch L2  |        | 10.20.0.1 |10.12.0/30|  AS 65001  |10.23.0/30|  AS 65002 |198.51.100|  198.51.100.10   |
  |  (beacon)  |       |   10.20.0.0/24   |        | OSPF A0   |  OSPF    | OSPF+eBGP  |   eBGP   |  198.51.  |   .0/24  |  198.51.100.20   |
  +------------+       | Mirror:          |        | Firewall  |          | 10.255.0.2 |          |  100.1/24 |          |  198.51.100.30   |
                       | eth1,eth2 -> eth4|        +-----------+          +------------+          +-----------+          | (nginx + dnsmasq)|
  +------------+ eth2  |                  |                                                                              +------------------+
  |   wkstn2   +-------+                  |
  | 10.20.0.20 |       +------------------+
  | (benign    |
  |  periodic) |
  +------------+
```

## Node Inventory & Resource Budget

Total QEMU RAM = **9,728 MB (9.5 GiB)**, within the 10 GiB lab budget on the 15 GiB `demo-lab` VM.

| Node | Role | OS / Image | vCPU | RAM | Disk | NICs | Management / Primary IPs | Credentials (Lab Only) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :--- | :--- |
| `nat0` | Lab internet gateway | GNS3 built-in NAT (`virbr0`) | — | — | — | 1 | `192.168.122.1/24` | — |
| `sensor` | Zeek + RITA v5 + triage host | Ubuntu 24.04 Cloud (`ubuntu-24.04-sensor-20261213.qcow2`) | 2 | 4096 MB | 20G | 3 (`eth0`–`eth2`) | `eth0` DHCP (`192.168.122.x`), `eth1` `10.20.0.50/24`, `eth2` SPAN (no IP) | `netops` / `ChangeMe-Lab-Passw0rd` + SSH key |
| `ovs-br1` | Branch L2 switch with SPAN mirror | Open vSwitch Docker (`gns3/openvswitch:latest`) | — | — | — | 8 (`eth0`–`eth7`) | L2 bridge `br0` only | GNS3 Docker console |
| `vyos-r1` | Branch edge router + containment FW | VyOS Rolling (`vyos-rolling-2026.12.15-0019-rolling.qcow2`) | 2 | 1280 MB | 4G | 2 (`eth0`, `eth1`) | `eth0` `10.20.0.1/24`, `eth1` `10.12.0.1/30`, `lo` `10.255.0.1/32` | `vyos` / `ChangeMe-Lab-Passw0rd` |
| `frr-core` | Core router (OSPF + eBGP AS 65001) | Ubuntu 24.04 + FRR (`ubuntu-24.04-frr-20261213.qcow2`) | 1 | 768 MB | 6G | 2 (`eth0`, `eth1`) | `eth0` `10.12.0.2/30`, `eth1` `10.23.0.1/30`, `lo` `10.255.0.2/32` | `netops` / `ChangeMe-Lab-Passw0rd` + SSH key |
| `vyos-r2` | Far-side router (eBGP AS 65002) | VyOS Rolling (`vyos-rolling-2026.12.15-0019-rolling.qcow2`) | 1 | 1280 MB | 4G | 2 (`eth0`, `eth1`) | `eth0` `10.23.0.2/30`, `eth1` `198.51.100.1/24`, `lo` `10.255.0.3/32` | `vyos` / `ChangeMe-Lab-Passw0rd` |
| `wkstn1` | Branch workstation 1 (beacon + normal) | Ubuntu 24.04 Host (`ubuntu-24.04-host-20261213.qcow2`) | 1 | 768 MB | 6G | 1 (`eth0`) | `10.20.0.10/24`, gw `10.20.0.1`, DNS `198.51.100.20` | `netops` / `ChangeMe-Lab-Passw0rd` + SSH key |
| `wkstn2` | Branch workstation 2 (benign periodic + normal) | Ubuntu 24.04 Host (`ubuntu-24.04-host-20261213.qcow2`) | 1 | 768 MB | 6G | 1 (`eth0`) | `10.20.0.20/24`, gw `10.20.0.1`, DNS `198.51.100.20` | `netops` / `ChangeMe-Lab-Passw0rd` + SSH key |
| `c2srv` | Lab HTTP/DNS server (3 RFC 5737 IPs) | Ubuntu 24.04 + nginx/dnsmasq (`ubuntu-24.04-c2srv-20261213.qcow2`) | 1 | 768 MB | 6G | 1 (`eth0`) | `198.51.100.10/24`, `.20/24`, `.30/24`, gw `198.51.100.1` | `netops` / `ChangeMe-Lab-Passw0rd` + SSH key |

## Cabling & Link Matrix

| Link | Endpoint A | IP A | Endpoint B | IP B | Purpose |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Internet NAT | `sensor eth0` | DHCP (`192.168.122.x/24`) | `nat0` | `192.168.122.1/24` | Package install & local LLM API access |
| Branch GW | `vyos-r1 eth0` | `10.20.0.1/24` | `ovs-br1 eth0` | L2 (`br0`) | Branch LAN default gateway |
| Workstation 1 | `wkstn1 eth0` | `10.20.0.10/24` | `ovs-br1 eth1` | L2 (`br0`, mirror src/dst) | Simulated beacon + normal traffic |
| Workstation 2 | `wkstn2 eth0` | `10.20.0.20/24` | `ovs-br1 eth2` | L2 (`br0`, mirror src/dst) | Benign periodic control + normal traffic |
| Sensor Mgmt | `sensor eth1` | `10.20.0.50/24` | `ovs-br1 eth3` | L2 (`br0`, NOT mirrored) | Lab management & SSH to routers/hosts |
| Sensor SPAN | `sensor eth2` | None (promisc, UP) | `ovs-br1 eth4` | L2 (`br0`, mirror output) | Zeek passive SPAN capture |
| Core OSPF | `vyos-r1 eth1` | `10.12.0.1/30` | `frr-core eth0` | `10.12.0.2/30` | OSPF Area 0 |
| Core eBGP | `frr-core eth1` | `10.23.0.1/30` | `vyos-r2 eth0` | `10.23.0.2/30` | eBGP AS 65001 <-> AS 65002 |
| Far-Side LAN | `vyos-r2 eth1` | `198.51.100.1/24` | `c2srv eth0` | `198.51.100.{10,20,30}/24` | Simulated C2 + portal + updates + DNS |

## Static Routes on `sensor` (`eth1`)

`sensor` keeps its default route on `eth0` (`nat0`) and reaches all internal GNS3 subnets via `10.20.0.1` (`vyos-r1`):

- `10.12.0.0/30 via 10.20.0.1`
- `10.23.0.0/30 via 10.20.0.1`
- `10.255.0.0/24 via 10.20.0.1`
- `198.51.100.0/24 via 10.20.0.1`

## Open vSwitch Mirror (`ovs-br1` / `br0`)

- **Mirror Name**: `zeek-span`
- **`select-src-port`**: `[eth1, eth2]` (`wkstn1`, `wkstn2`)
- **`select-dst-port`**: `[eth1, eth2]` (`wkstn1`, `wkstn2`)
- **`output-port`**: `eth4` (`sensor eth2`)
- `eth3` (`sensor eth1` management) is intentionally excluded so SSH/API management traffic does not pollute Zeek/RITA analysis.

## Deterministic QEMU Base MAC Addresses

GNS3 assigns sequential MACs starting at each QEMU node's configured `mac_address` (`adapter N = base + N`):

| Node | `eth0` | `eth1` | `eth2` |
| :--- | :--- | :--- | :--- |
| `sensor` | `0c:42:00:00:20:00` | `0c:42:00:00:20:01` | `0c:42:00:00:20:02` |
| `vyos-r1` | `0c:42:00:00:21:00` | `0c:42:00:00:21:01` | — |
| `frr-core` | `0c:42:00:00:22:00` | `0c:42:00:00:22:01` | — |
| `vyos-r2` | `0c:42:00:00:23:00` | `0c:42:00:00:23:01` | — |
| `wkstn1` | `0c:42:00:00:24:00` | — | — |
| `wkstn2` | `0c:42:00:00:25:00` | — | — |
| `c2srv` | `0c:42:00:00:26:00` | — | — |
