# Live OSPFv3 on Cisco IOSv in GNS3

This lab uses three **Cisco IOSv 15.9.3-M12 (CML)** router nodes and two **CML Alpine 3.23.3 Host** endpoint nodes. The routers run Cisco IOSv on GNS3 QEMU/KVM. The Alpine nodes are traffic endpoints only.

Topology: H1 eth0 → R1 Gi0/0 → R1 Gi0/1 → R2 Gi0/0 → R2 Gi0/1 → R3 Gi0/0 → R3 Gi0/1 → H3 eth0. The GNS3 map uses adapter labels 0/0 and 1/0 for Gi0/0 and Gi0/1. No VLANs are used.

| Segment | Prefix | Area | Addresses |
|---|---|---|---|
| H1 to R1 | 2001:db8:10::/64 | 0, passive at R1 | H1 ::10, R1 ::1 |
| R1 to R2 | 2001:db8:12::/64 | 0 | R1 ::1, R2 ::2 |
| R2 to R3 | 2001:db8:23::/64 | 1 | R2 ::2, R3 ::3 |
| R3 to H3 | 2001:db8:30::/64 | 1, passive at R3 | R3 ::1, H3 ::30 |

The router configuration snapshots in `configs/` are from the real telnet consoles after preflight. Enable IPv6 unicast routing, set router IDs, and apply `ospfv3 10 ipv6 area` on the indicated interfaces. R2 acts as the area border router. Start `iperf3 -s -D` on H3; H1 can run `iperf3 -6 -c 2001:db8:30::30 -b 1M -t 5`. Verify neighbors, the database and Link LSAs, and IPv6 OSPF routes. On R3 Gi0/0, changing area 1 to area 0 drops the R2 adjacency; restore area 1 to recover.

The endpoint template did not include iperf3. It was installed with a temporary GNS3 NAT link during preparation; that link and NAT node were removed before recording.

This IOSv image also supports `address-family ipv4 unicast` under `router ospfv3 10`; it is present in all three router snapshots. No IPv4 OSPFv3 interfaces or IPv4 traffic are used in the IPv6 demo.
