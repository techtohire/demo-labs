# NLnet Labs Unbound DNS Threat Sinkhole & mTLS `unbound-control` Automation Lab

- **Featured Open-Source Project:** [NLnetLabs/unbound](https://github.com/NLnetLabs/unbound) (**5,194 stars**)
- **Category:** Network Automation
- **Lab Architecture:** 4-node, 3-zone air-gapped GNS3 topology (`NetAuto-Controller` → `Edge-FRR-FW` → `DMZ-Unbound` & `Corp-Client`)

## Overview & Learning Objectives

[Unbound](https://github.com/NLnetLabs/unbound) (5,194+ stars on GitHub) is NLnet Labs' high-performance validating, recursive, and caching DNS resolver widely deployed across ISPs, enterprises, and security appliances. With its built-in mutual-TLS remote-control protocol (`unbound-control` on TCP `:8953`), network automation and SecOps teams dynamically push new internal records (`local_data`), instantly sinkhole newly discovered zero-day C2 domains (`local_zone ... always_nxdomain`) without restarting Unbound or dropping cache, and pull live telemetry (`stats_noreset`).

In this hands-on GNS3 lab you will:
1. Shield Unbound's mTLS control port `:8953` from `Corp-Client` at `Edge-FRR-FW` while allowing `NetAuto-Controller` (`10.59.10.10`).
2. Verify baseline internal resolution (`portal.corp.lab → 172.16.59.100`) and threat sinkholing (`c2.malware.lab → NXDOMAIN`).
3. Authenticate over mTLS `:8953` (`unbound-control status`), push live zero-reload `canary.corp.lab → 172.16.59.201` plus live threat sinkhole `zero-day.evil.lab → NXDOMAIN`, pull `stats_noreset`, and inspect wire PCAP (`captures/unbound-control.pcap`).

## Topology Diagram

![Unbound Threat Sinkhole & mTLS Control Automation Topology](gns3/topology.png)

## Replication Paths

### Option A — Import Portable GNS3 Project
Import `gns3/unbound-rpz-sinkhole-control-automation.gns3project` in GNS3, then run:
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
Stop all nodes and close `ag-demo-unbound-rpz-sinkhole-control-automation` in GNS3 when finished.
