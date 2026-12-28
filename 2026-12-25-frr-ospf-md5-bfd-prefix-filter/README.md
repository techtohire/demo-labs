# FRRouting OSPF MD5 Authentication, BFD Sub-Second Failover & Prefix-List Route Filtering Lab

Watch the demo: https://www.youtube.com/watch?v=oyDUTjoRZ4s

## Overview

FRRouting OSPF MD5 Auth, BFD Sub-Second Failover & Prefix-List Filtering + Prometheus & Grafana OSS Masterclass (Live Real-Screen GNS3 Lab #46!)

Watch real, un-doctored GNS3 FRRouting consoles and real Google Chrome Web GUIs as we bring up a 4-router OSPF Area 0 diamond fabric hardened with MD5 authentication & BFD UDP/3784, install Prometheus v3.2.1 (:9090) & Grafana OSS v11.5.2 (:3000) live from the internet, cut R2-Core-Primary live to prove sub-second BFD failover onto R3-Core-Backup, tour real Prometheus & Grafana failover dashboards, verify R4-DC-Edge prefix-list filtering blocking secret subnets, and test yourself with a 3-question Quiz!

Enroll in Full Hands-On Networking & Security Courses:
- Udemy Courses: https://www.udemy.com/user/ccai/
- Engineering Guides & Resources: https://www.techtohire.com/about
- Consulting Services: https://techtohire.com

Upstream Open-Source Project:
- FRRouting/frr: https://github.com/FRRouting/frr

## Contents

- `scripts/` — build_gns3_lab.py, setup_lab.py, verify.py
- `configs/` — r1-branch.conf, r2-core-primary.conf, r3-core-backup.conf, r4-dc-edge.conf
- `gns3/` — frr-ospf-md5-bfd-prefix-filter.gns3, frr-ospf-md5-bfd-prefix-filter.gns3project, topology.json, topology.png, topology.svg
- `demo-walkthrough.md`
- `frr-ospf-md5-bfd-prefix-filter-chapters.txt`
- `frr-ospf-md5-bfd-prefix-filter-youtube-description.txt`
- `README.md`

These files accompany the video on the Network Technician channel.
