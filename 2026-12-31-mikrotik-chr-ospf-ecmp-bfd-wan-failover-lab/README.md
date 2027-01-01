# MikroTik CHR 7.25.1 Underlay Dual-WAN OSPF ECMP & Native BFD Failover Lab

Watch the demo: https://www.youtube.com/watch?v=uFSzAGRrUl4

## Overview

Core Networking — MikroTik RouterOS 7.25.1 Dual-WAN OSPF ECMP & Native BFD

Hands-on GNS3 live lab walkthrough covering Core Networking with full automated verification and wire packet capture proof.

This lab proves real MikroTik RouterOS 7 underlay dual-WAN failover across transparent Layer-2 ISP transit bridges where an upstream carrier blackhole leaves the router's physical interface RUNNING. Measured live: 38.64 seconds outage without BFD (185 lost pings) versus 2.90 seconds with RouterOS 7 Native BFD at 300ms × 3 (13 lost pings) — a 13.3× faster failover — with hitless failback and symmetric ECMP restored.

## Contents

- `scripts/` — build_gns3_lab.py, mikrotik_bfd_portal.py, run_demo_steps.sh, setup_lab.py, verify.py
- `configs/` — ecmp-and-silent-fault.sh, mt-branch-r1.rsc, mt-hq-r2.rsc
- `gns3/` — mikrotik-chr-ospf-ecmp-bfd-wan-failover-lab.gns3project, topology.json, topology.svg
- `demo-walkthrough.md`
- `mikrotik-chr-ospf-ecmp-bfd-wan-failover-lab-chapters.txt`
- `mikrotik-chr-ospf-ecmp-bfd-wan-failover-lab-youtube-description.txt`

These files accompany the video on the Network Technician channel.
