# IS-IS on Cisco IOSv in GNS3

Recorded on mydell1 on 2027-01-01. Router template: **Cisco IOSv 15.9.3-M12 (CML)**, image `cisco-iosv/cisco-iosv-15-9-3-m12.qcow2` (three nodes). Endpoint template: **CML Alpine 3.23.3 Host**, image `cml-alpine/alpine-base-3-23-3.qcow2` (two nodes). These are real IOSv router CLIs reached through GNS3 telnet consoles. The Alpine nodes are endpoints only. The lab does not include a router or switch emulated by Linux.

![Network diagram](network-diagram.png)

| Link | End A | End B | Subnet | IS-IS circuit |
|---|---|---|---|---|
| H1–R1 | H1 eth0 | R1 Gi0/0 | 10.10.1.0/24 | Host LAN, advertised by R1 |
| R1–R2 | R1 Gi0/1 | R2 Gi0/0 | 10.0.12.0/30 | L1 and L2, metric 10 |
| R2–R3 | R2 Gi0/1 | R3 Gi0/0 | 10.0.23.0/30 | L2, metric 10 |
| R1–R3 | R1 Gi0/2 | R3 Gi0/2 | 10.0.13.0/30 | L2, metric 100 |
| R3–H2 | R3 Gi0/1 | H2 eth0 | 10.10.3.0/24 | Host LAN, advertised by R3 |

R1 and R2 run L1-2; R3 runs L2 only. All routers use wide metrics. The lower-cost H1 to H2 path runs through R2. An authentication mismatch or R2–R3 shutdown moves the route to the direct R1–R3 link.

## Build

Create a GNS3 project from the installed templates. Use the exact adapter and port numbers returned by each node's `ports` API before adding links. All IOSv links above use one port on adapters 0, 1, or 2; the Alpine host link uses adapter 0. Apply the router configs in `configs/` at the Cisco CLI. On each Alpine host, log in as root and run its setup script from `hosts/`. The temporary NAT nodes used to install iperf3 were removed before recording; no internet segment is part of this lab.

## Verify

On each router, run `show clns neighbors`, `show isis neighbors`, `show isis database`, and `show ip route isis`. From H1, run `ping -c 5 10.10.3.10` and `iperf3 -c 10.10.3.10 -b 1M -t 10` after starting `iperf3 -s -D` on H2. To reproduce the failure, set an interface IS-IS password on only one end of R2–R3, wait for the adjacency hold timer, and inspect R1's route to the H2 LAN. Remove the mismatch and confirm the lower-cost path returns. Then shut R2 Gi0/1 and inspect the route and traffic again. Restore the link when finished.

No Cisco image is distributed in this folder. Use your own installed, licensed GNS3 template.
