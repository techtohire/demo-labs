# ZMap Single-Packet Subnet Perimeter Audit & Firewall Hardening Lab

- **Featured Open-Source Project:** [zmap/zmap](https://github.com/zmap/zmap) (**6,551 stars**)
- **Category:** Open-Source Security Tools
- **Lab Architecture:** 4-node, 3-zone air-gapped GNS3 topology (`Recon-ZMap` → `Edge-FRR-FW` → `DMZ-Subnet-Fleet [.10, .11, .12]` & `Internal-Core`)

## Overview & Learning Objectives

[ZMap](https://github.com/zmap/zmap) (6,551+ stars on GitHub) is the University of Michigan's stateless, single-packet network scanner engineered to sweep entire IPv4 subnets for a single target port using cyclic multiplicative groups and zero per-connection state. Security engineers run ZMap horizontally across corporate CIDRs to rapidly verify whether a critical port (such as Redis `:6379`) has accidentally been exposed on any host in a DMZ subnet.

In this hands-on GNS3 lab you will:
1. Confirm `Edge-FRR-FW` drops ZMap `:6379` sweeps targeting `Internal-Core` (`10.56.20.0/24`, `0` hits).
2. Run Phase-1 ZMap sweeps (`-p 6379` and `-p 8080`) across `172.16.56.8/29` with an explicit empty lab blocklist (`-b /tmp/empty-blocklist.conf` so RFC 1918 lab space is scanned cleanly!) to catch all 3 exposed shadow Redis IPs (`172.16.56.10`, `.11`, `.12`).
3. Harden `Edge-FRR-FW` to drop `:6379` across the entire DMZ subnet while keeping public `:8080` open, re-run ZMap to prove Redis exposure drops `3 → 0` while all 3 `:8080` hosts remain reachable (`HTTP 200 OK`), and verify live wire SYNs in `captures/zmap-audit.pcap`.

## Topology Diagram

![ZMap Single-Packet Subnet Perimeter Audit Topology](gns3/topology.png)

## Replication Paths

### Option A — Import Portable GNS3 Project
Import `gns3/zmap-single-packet-perimeter-audit.gns3project` in GNS3, then run:
```bash
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

### Option B — Build From Scratch via GNS3 REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py | tee captures/verify-output.txt
```

## Cleanup
Stop all nodes and close `ag-demo-zmap-single-packet-perimeter-audit` in GNS3 when finished.
