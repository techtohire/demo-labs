# Lab Topology & Addressing Plan (`robot-scrapli-qwen-assurance`)

All addresses use RFC 1918 private space (`10.0.0.0/8`, `192.168.122.0/24`) and RFC 5737 documentation space (`198.51.100.0/24`). No real-world hostnames or external targets are used.

## ASCII Topology Diagram

```text
                       +------------------+
                       |       nat0       |
                       | 192.168.122.0/24 |
                       +--------+---------+
                                | eth0 (DHCP)
                       +--------+---------+
                       |        ci        |
                       |  Ubuntu 24.04    |
                       | Git Gate + Robot |
                       | Scrapli + Qwen   |
                       +--------+---------+
                                | eth1 (10.20.0.50/24)
                                | eth2
  +------------+ eth1  +--------+---------+  eth0  +-----------+  eth1    +------------+  eth1    +-----------+  eth1    +-----------+
  |  client1   +-------+     ovs-br1      +--------+  vyos-r1  +----------+  frr-core  +----------+  vyos-r2  +----------+  far-sw1  |
  | 10.20.0.10 |       | Open vSwitch L2  |        | 10.20.0.1 |10.12.0/30|  AS 65001  |10.23.0/30|  AS 65002 |198.51.100|  GNS3 L2  |
  |   /24      |       |   10.20.0.0/24   |        | lo .0.1   |   OSPF   | lo .0.2    |   eBGP   | lo .0.3   |   .1/24  | (carrier) |
  | (reachab.) |       |   bridge br0     |        | OSPF A0   |          | OSPF+eBGP  |          |           |          +-----------+
  +------------+       +------------------+        +-----------+          +------------+          +-----------+
```

## Node Inventory & Resource Budget

Total QEMU RAM = **6,144 MB (6.0 GiB)**, well within the 15 GiB `demo-lab` guest VM.

| Node | Role | OS / Image | vCPU | RAM | Disk | NICs | Management / Primary IPs | Credentials (Lab Only) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :--- | :--- |
| `nat0` | Lab internet gateway | GNS3 built-in NAT (`virbr0`) | — | — | — | 1 | `192.168.122.1/24` | — |
| `ci` | Git bare repo gate, Robot Framework, Scrapli, deployer/rollback | Ubuntu 24.04 Cloud (`ubuntu-24.04-ci-20261213.qcow2`) | 2 | 2048 MB | 12G | 2 (`eth0`, `eth1`) | `eth0` DHCP (`192.168.122.x`), `eth1` `10.20.0.50/24` | `netops` / `ChangeMe-Lab-Passw0rd` + SSH key |
| `ovs-br1` | Branch L2 switch | Open vSwitch Docker (`gns3/openvswitch:latest`) | — | — | — | 8 (`eth0`–`eth7`) | L2 bridge `br0` only | GNS3 Docker console |
| `vyos-r1` | Branch edge router | VyOS Rolling (`vyos-rolling-2026.12.15-0019-rolling.qcow2`) | 2 | 1280 MB | 4G | 2 (`eth0`, `eth1`) | `eth0` `10.20.0.1/24`, `eth1` `10.12.0.1/30`, `lo` `10.255.0.1/32` | `vyos` / `ChangeMe-Lab-Passw0rd` + SSH key |
| `frr-core` | Core router (OSPF + eBGP AS 65001) | Ubuntu 24.04 + FRR (`ubuntu-24.04-frr-20261213.qcow2`) | 1 | 768 MB | 6G | 2 (`eth0`, `eth1`) | `eth0` `10.12.0.2/30`, `eth1` `10.23.0.1/30`, `lo` `10.255.0.2/32` | `netops` / `ChangeMe-Lab-Passw0rd` + SSH key |
| `vyos-r2` | Far-side router (eBGP AS 65002) | VyOS Rolling (`vyos-rolling-2026.12.15-0019-rolling.qcow2`) | 1 | 1280 MB | 4G | 2 (`eth0`, `eth1`) | `eth0` `10.23.0.2/30`, `eth1` `198.51.100.1/24`, `lo` `10.255.0.3/32` | `vyos` / `ChangeMe-Lab-Passw0rd` + SSH key |
| `far-sw1` | Far-side LAN L2 switch (carrier) | GNS3 built-in Ethernet switch | — | 0 MB | — | 8 | L2 only (keeps `vyos-r2 eth1` UP) | — |
| `client1` | Branch client host (post-change reachability) | Ubuntu 24.04 Host (`ubuntu-24.04-host-20261213.qcow2`) | 1 | 768 MB | 6G | 1 (`eth0`) | `10.20.0.10/24`, gw `10.20.0.1` | `netops` / `ChangeMe-Lab-Passw0rd` + SSH key |

## Cabling & Link Matrix

| Link | Endpoint A | IP A | Endpoint B | IP B | Purpose |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Internet NAT | `ci eth0` | DHCP (`192.168.122.x/24`) | `nat0` | `192.168.122.1/24` | Python venv installs & local LLM API access |
| Branch GW | `vyos-r1 eth0` | `10.20.0.1/24` | `ovs-br1 eth0` | L2 (`br0`) | Branch LAN default gateway |
| Client 1 | `client1 eth0` | `10.20.0.10/24` | `ovs-br1 eth1` | L2 (`br0`) | Branch host for post-change ping/reachability tests |
| CI Mgmt | `ci eth1` | `10.20.0.50/24` | `ovs-br1 eth2` | L2 (`br0`) | SSH deploy/rollback & Scrapli Robot assurance |
| Core OSPF | `vyos-r1 eth1` | `10.12.0.1/30` | `frr-core eth0` | `10.12.0.2/30` | OSPF Area 0 |
| Core eBGP | `frr-core eth1` | `10.23.0.1/30` | `vyos-r2 eth0` | `10.23.0.2/30` | eBGP AS 65001 <-> AS 65002 |
| Far-Side LAN | `vyos-r2 eth1` | `198.51.100.1/24` | `far-sw1 eth0` | L2 | Far-side external RFC 5737 test prefix (carrier UP) |

## Static Routes on `ci` (`eth1`)

`ci` keeps its default route on `eth0` (`nat0`) and reaches all internal GNS3 subnets via `10.20.0.1` (`vyos-r1`):

- `10.12.0.0/30 via 10.20.0.1`
- `10.23.0.0/30 via 10.20.0.1`
- `10.255.0.0/24 via 10.20.0.1`
- `198.51.100.0/24 via 10.20.0.1`

## Deterministic QEMU Base MAC Addresses

GNS3 assigns sequential MACs starting at each QEMU node's configured `mac_address` (`adapter N = base + N`):

| Node | `eth0` | `eth1` |
| :--- | :--- | :--- |
| `ci` | `0c:42:00:00:30:00` | `0c:42:00:00:30:01` |
| `vyos-r1` | `0c:42:00:00:31:00` | `0c:42:00:00:31:01` |
| `frr-core` | `0c:42:00:00:32:00` | `0c:42:00:00:32:01` |
| `vyos-r2` | `0c:42:00:00:33:00` | `0c:42:00:00:33:01` |
| `client1` | `0c:42:00:00:34:00` | — |
