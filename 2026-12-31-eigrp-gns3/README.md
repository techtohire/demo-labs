# Named-mode EIGRP on real Cisco IOSv in GNS3

This live lab uses three **Cisco IOSv 15.9.3-M12 (CML)** routers and two **CML Alpine 3.23.3 Host** endpoints. The routers run the installed Cisco IOSv image in GNS3 with KVM on mydell1. The Alpine nodes generate and receive traffic; they do not route or switch.

The diagram shows each real interface, address and subnet. There are no VLANs in this routed topology. R1, R2 and R3 form a triangle in named EIGRP process `FABRIC`, IPv4 unicast address family, autonomous system 100. R1's GigabitEthernet0/0 and GigabitEthernet0/1 use `delay 2` to make the direct R3 path the successor and the R2 path a feasible successor for H3's LAN.

| Segment | Endpoint A | Endpoint B |
| --- | --- | --- |
| H1 LAN, 10.1.10.0/24 | H1 eth0 10.1.10.10 | R1 Gi0/2 10.1.10.1 |
| R1–R2, 10.0.12.0/30 | R1 Gi0/0 10.0.12.1 | R2 Gi0/0 10.0.12.2 |
| R2–R3, 10.0.23.0/30 | R2 Gi0/1 10.0.23.1 | R3 Gi0/0 10.0.23.2 |
| R1–R3, 10.0.13.0/30 | R1 Gi0/1 10.0.13.1 | R3 Gi0/1 10.0.13.2 |
| H3 LAN, 10.3.30.0/24 | R3 Gi0/2 10.3.30.1 | H3 eth0 10.3.30.10 |

H1 uses R1 as its default gateway; H3 uses R3. On R1, the H3 LAN's direct successor metric was 2,621,440. R2's alternative had composite metric 3,276,800 and reported distance 1,966,080, which meets the feasibility condition. Shutting R1 Gi0/1 moved the installed route to R2. After convergence, H1 reached H3 with ping and low-rate UDP iperf3. Restoring Gi0/1 returned the direct successor. Changing R2's metric weights to `0 1 1 1 0 0` dropped its EIGRP neighbors; restoring `0 1 0 1 0 0` reformed them.

The `R1.cfg`, `R2.cfg`, and `R3.cfg` files contain the router configurations used in the lab. Apply them only to matching IOSv nodes and adjust interface names if your installed template differs. The hosts need their addresses, default routes, and iperf3 for the traffic portion.
