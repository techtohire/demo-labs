# BGP graceful restart live lab

This lab was verified in GNS3 on mydell1 using two **VyOS 1.5-rolling (golden)** vendor router templates, one **CML Alpine WANEM 3.23.3** impairment node, and two **CML Alpine 3.23.3 Host** endpoints. The VyOS guest boot banner reports **VyOS 2026.11.17-0016-rolling**. The WANEM and hosts do not route.

| Node | Role | Interfaces |
| --- | --- | --- |
| H1 | Traffic source | eth0 10.1.0.10/24, default via 10.1.0.1 |
| R1 | VyOS router, AS 65001 | eth3 10.1.0.1/24, eth2 10.77.0.1/30, lo 10.1.1.1/32 |
| WANEM | TCP/179 impairment only | eth0 toward R1, eth1 toward R2 |
| R2 | VyOS router, AS 65002 | eth2 10.77.0.2/30, eth3 10.2.0.1/24, lo 10.2.2.2/32 |
| H2 | Traffic destination | eth0 10.2.0.10/24, default via 10.2.0.1 |

Each router advertises its host subnet and loopback. Both VyOS neighbors enable graceful restart, with `stalepath-time 360` and BGP hold and keepalive timers of 15 and 5 seconds. This VyOS build rejects an explicit `restart-time` configuration path. The negotiated peer restart timer observed in the live lab was 120 seconds.

The fault test applies `tc` ingress filters on both WANEM ports matching only TCP source or destination port 179. During the interruption R1's BGP table marked learned routes `S>` and the BGP routes remained installed; H1 reached H2. Clearing the filters allowed the BGP session to reestablish. The neighbor detail output also includes `IPv4 Unicast(not preserved)`; this lab's route-retention claim is based on the observed stale and installed routes and endpoint traffic, not on an assertion that this capability line says preserved.

The original Cisco IOSv, CSR1000v, and Catalyst 8000V pair tests negotiated graceful restart after `bgp graceful-restart all` but did not preserve IPv4 Unicast routes on this host. Other installed real vendor templates were attempted as recorded in BUILD_NOTES.txt. No router was emulated by Linux, FRR, BIRD, or a container script.

See `r1.commands.txt`, `r2.commands.txt`, and `wanem-fault.commands.txt` for the commands. Do not assume the WANEM fault should be left in place after a test.
