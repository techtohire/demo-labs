# Lab Topology & Addressing Plan

All addresses use RFC 1918 private space (`10.0.0.0/8`, `192.168.122.0/24`) and RFC 5737 documentation prefixes (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`). No real-world hostnames or external IPs are used.

## ASCII Topology Diagram

```text
                           +------------------+
                           |    GNS3 NAT      |
                           | 192.168.122.0/24 |
                           +--------+---------+
                                    | (eth0 DHCP)
                           +--------+---------+
                           |       ctrl       |
                           |   Ubuntu 24.04   |
                           |  Nornir + NAPALM |
                           +--------+---------+
                                    | eth1 (10.10.0.10/24)
                                    |
     +------------------------------+------------------------------+
     |                     ovs-sw1 (eth0..eth4)                    |
     |                  Management LAN 10.10.0.0/24                |
     +------+-----------------+------------------+-----------------+
            | eth1            | eth2             | eth3            | eth4
            |                 |                  |                 |
       eth0 | 10.10.0.11      | eth0 10.10.0.12  | eth0 10.10.0.13 | eth0 10.10.0.14
     +------+------+   eth1   +------+------+    |                 |
     |   vyos-r1   +----------+   vyos-r2   |    |                 |
     |  AS 65001   | OSPF A0  |  AS 65002   |    |                 |
     | 10.255.0.1  |10.12.0/30| 10.255.0.2  |    |                 |
     +--+-------+--+          +--+-------+--+    |                 |
   eth2 |       | eth3      eth3 |       | eth2  |                 |
10.13.0.1   10.14.0.1     10.23.0.1  10.24.0.1   |                 |
        |       |                |       |       |                 |
        | (eBGP)|   (Ticket 1)   |(Tkt 3)| (eBGP)|                 |
        |       +----------------+-------+-------+--------+        |
        |                        |       |       |        |        |
        +-------------+   +------+       +-------+----+   |        |
                      |   |                      |    |   |        |
                 eth1 |   | eth2                 |eth1|eth2        |
             10.13.0.2|   |10.23.0.2             |    |            |
                +-----+---+-----+          +-----+----+----+       |
                |    frr-r3     |          |    frr-r4     |       |
                |   AS 65003    |          |   AS 65004    |       |
                |  10.255.0.3   |          |  10.255.0.4   |       |
                | 198.51.100/24 |          | 203.0.113/24  |       |
                +---------------+          +---------------+
```

## Node Inventory

| Node | Role | OS / Image | vCPU | RAM | NICs | Management IP | Credentials (Lab Only) |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- | :--- |
| `ctrl` | Nornir/NAPALM control node | Ubuntu 24.04 Cloud | 2 | 2048 MB | 2 (`eth0`, `eth1`) | `10.10.0.10/24` (`eth1`), NAT DHCP (`eth0`) | `netops` / `CHANGE-ME-lab-password` + SSH key |
| `vyos-r1` | Edge router 1 (NAPALM managed) | VyOS Rolling Nightly | 2 | 1536 MB | 4 (`eth0`–`eth3`) | `10.10.0.11/24` (`eth0`) | `vyos` / `CHANGE-ME-lab-password` |
| `vyos-r2` | Edge router 2 (NAPALM managed) | VyOS Rolling Nightly | 2 | 1536 MB | 4 (`eth0`–`eth3`) | `10.10.0.12/24` (`eth0`) | `vyos` / `CHANGE-ME-lab-password` |
| `frr-r3` | External BGP peer 1 | Ubuntu 24.04 + FRR | 1 | 1024 MB | 3 (`eth0`–`eth2`) | `10.10.0.13/24` (`eth0`) | `netops` / `CHANGE-ME-lab-password` + SSH key |
| `frr-r4` | External BGP peer 2 | Ubuntu 24.04 + FRR | 1 | 1024 MB | 3 (`eth0`–`eth2`) | `10.10.0.14/24` (`eth0`) | `netops` / `CHANGE-ME-lab-password` + SSH key |
| `ovs-sw1` | Management L2 switch | Open vSwitch Docker (`gns3/openvswitch`) | — | — | 8 (`eth0`–`eth7`) | L2 bridge only | GNS3 Docker console |
| `nat0` | Lab internet gateway | GNS3 built-in NAT (`virbr0`) | — | — | 1 (`nat0`) | `192.168.122.1/24` | — |

## ASN, Loopbacks & Advertised Prefixes

| Router | BGP ASN | Loopback (`lo`) | Dummy / Advertised Prefix (`dum0`) |
| :--- | :---: | :--- | :--- |
| `vyos-r1` | `65001` | `10.255.0.1/32` | `192.0.2.1/24` (`192.0.2.0/24`) |
| `vyos-r2` | `65002` | `10.255.0.2/32` | `10.200.2.1/24` (`10.200.2.0/24`) |
| `frr-r3` | `65003` | `10.255.0.3/32` | `198.51.100.1/24` (`198.51.100.0/24`) |
| `frr-r4` | `65004` | `10.255.0.4/32` | `203.0.113.1/24` (`203.0.113.0/24`) |

## Cabling & Point-to-Point Link Matrix

| Link | Endpoint A | IP A | Endpoint B | IP B | Protocol / Purpose |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Internet NAT | `ctrl eth0` | DHCP (`192.168.122.x/24`) | `nat0` | `192.168.122.1/24` | Internet & LLM API access |
| Mgmt-ctrl | `ctrl eth1` | `10.10.0.10/24` | `ovs-sw1 eth0` | L2 | Management LAN |
| Mgmt-r1 | `vyos-r1 eth0` | `10.10.0.11/24` | `ovs-sw1 eth1` | L2 | Management LAN (SSH / NAPALM) |
| Mgmt-r2 | `vyos-r2 eth0` | `10.10.0.12/24` | `ovs-sw1 eth2` | L2 | Management LAN (SSH / NAPALM) |
| Mgmt-r3 | `frr-r3 eth0` | `10.10.0.13/24` | `ovs-sw1 eth3` | L2 | Management LAN (SSH) |
| Mgmt-r4 | `frr-r4 eth0` | `10.10.0.14/24` | `ovs-sw1 eth4` | L2 | Management LAN (SSH) |
| Core OSPF | `vyos-r1 eth1` | `10.12.0.1/30` | `vyos-r2 eth1` | `10.12.0.2/30` | OSPF Area 0 (baseline UP) |
| eBGP R1-R3 | `vyos-r1 eth2` | `10.13.0.1/30` | `frr-r3 eth1` | `10.13.0.2/30` | eBGP AS 65001 <-> AS 65003 (baseline UP) |
| eBGP R2-R4 | `vyos-r2 eth2` | `10.24.0.1/30` | `frr-r4 eth1` | `10.24.0.2/30` | eBGP AS 65002 <-> AS 65004 (baseline UP) |
| eBGP R1-R4 | `vyos-r1 eth3` | `10.14.0.1/30` | `frr-r4 eth2` | `10.14.0.2/30` | Pre-cabled for Ticket 1 (`frr-r4` ready; `vyos-r1` adds neighbor) |
| eBGP R2-R3 | `vyos-r2 eth3` | `10.23.0.1/30` | `frr-r3 eth2` | `10.23.0.2/30` | Pre-cabled for Ticket 3 (`frr-r3` has no BGP peer -> triggers rollback) |

## Deterministic QEMU Base MAC Addresses

GNS3 assigns sequential MAC addresses starting at each QEMU node's configured `mac_address` (`adapter N` = `base + N`):

| Node | Base MAC (`eth0`) | `eth1` | `eth2` | `eth3` |
| :--- | :--- | :--- | :--- | :--- |
| `ctrl` | `0c:42:00:00:10:00` | `0c:42:00:00:10:01` | — | — |
| `vyos-r1` | `0c:42:00:00:11:00` | `0c:42:00:00:11:01` | `0c:42:00:00:11:02` | `0c:42:00:00:11:03` |
| `vyos-r2` | `0c:42:00:00:12:00` | `0c:42:00:00:12:01` | `0c:42:00:00:12:02` | `0c:42:00:00:12:03` |
| `frr-r3` | `0c:42:00:00:13:00` | `0c:42:00:00:13:01` | `0c:42:00:00:13:02` | — |
| `frr-r4` | `0c:42:00:00:14:00` | `0c:42:00:00:14:01` | `0c:42:00:00:14:02` | — |
