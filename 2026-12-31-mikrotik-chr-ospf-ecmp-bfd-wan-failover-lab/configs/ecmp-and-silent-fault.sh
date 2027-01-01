#!/usr/bin/env bash
# configs/ecmp-and-silent-fault.sh — Reproducible Silent L2 Blackhole & ECMP Equalization Commands
# Run against the GNS3 lab nodes to reproduce Run 1 (No BFD), Run 2 (BFD), and Symmetric ECMP.

# 1. Inject true silent L2 blackhole on ISP-Primary (MT-Branch-R1 ether1 stays R RUNNING!)
#    Run inside ISP-Primary container:
ip link set br0 down

# 2. Measure exact outage duration at 5 Hz from Branch-PC:
#    Run inside Branch-PC container (target HQ-App):
ping -D -i 0.2 -c 55 -W 1 10.70.20.10

# 3. Restore ISP-Primary transparently (hitless failback — 0 lost pings):
ip link set br0 up

# 4. Equalize Backup-WAN cost to 10 on BOTH MT-Branch-R1 and MT-HQ-R2 for symmetric ECMP (DAo+):
#    /routing/ospf/interface-template/set [find interfaces=ether2] cost=10
#    /ip/route/print where dst-address=10.70.20.0/24
