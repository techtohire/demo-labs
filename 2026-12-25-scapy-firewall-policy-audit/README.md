# Scapy Packet-Level Firewall Policy, Stateful Filter & Strict uRPF Audit Lab

Watch the demo: https://www.youtube.com/watch?v=8P-9qhDhP8Y

## Overview

Hands-on live GNS3 security auditing lab powered by Scapy. Instead of assuming firewall configs work just by reading text files, this lab crafts real raw TCP SYN, FPU XMAS, unsolicited ACK, spoofed-IP uRPF, and TTL packets in Python and verifies exact kernel nftables drop counters live.

What you will learn and replicate:
- 7-node GNS3 topology with WAN, DMZ-App (deliberate open 8443 listener), Corp-R1 (FRR OSPF Area 0), and protected Corp-DB
- 8 automated Scapy 2.8 wire-level compliance tests (ACL-01..03, SEG-01, STATE-01..02, URPF-01, PATH-01) + JSON scorecard
- Real Linux kernel security trap solved: why `nf_conntrack_tcp_loose=1` allows unsolicited TCP ACK bypasses unless you enforce `ct state new tcp flags & (fin|syn|rst|ack) != syn counter drop`
- Strict RFC 3704 uRPF anti-spoofing using native nftables `fib saddr . iif oif 0 counter drop` backed by live OSPF FIB
- Dual-side verification proving non-zero kernel drop counters on every single attack category + `tshark` PCAP forensics

Upstream open-source project: Scapy on GitHub: https://github.com/secdev/scapy

## Contents

- README.md — this file
- demo-walkthrough.md
- scripts/ — build_gns3_lab.py, deploy_lab.py, scapy_firewall_audit.py, verify.py
- configs/ — Corp-R1-frr.conf, Perimeter-FW-frr.conf, Perimeter-FW-nftables.sh
- gns3/ — scapy-firewall-policy-audit.gns3, scapy-firewall-policy-audit.gns3project, topology.json, topology.png, topology.svg, startup-configs/Corp-R1.cfg, startup-configs/Perimeter-FW.cfg

These files accompany the video on the Network Technician channel.
