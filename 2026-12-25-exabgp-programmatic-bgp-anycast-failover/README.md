# ExaBGP Programmatic BGP Anycast Health-Watchdog Failover Lab (GNS3)

- **Category:** Network Automation
- **Upstream GitHub Project:** [Exa-Networks/exabgp](https://github.com/Exa-Networks/exabgp) (**2,326★** at discovery, Python, `5.0.15`)
- **GNS3 Project Name:** `ag-demo-exabgp-programmatic-bgp-anycast-failover`
- **Verification Status:** Automated 6/6 live air-gapped verification (`captures/verify-output.txt`)

## Overview & Learning Objectives

[ExaBGP](https://github.com/Exa-Networks/exabgp) is the "BGP Swiss Army Knife of Networking", allowing applications and health-check scripts to programmatically inject and withdraw BGP prefixes over simple text/JSON API pipes without touching router CLIs.

In this hands-on air-gapped GNS3 lab, you will build and verify a live **Anycast Service Failover** architecture:
1. Establish dual air-gapped eBGP sessions between `Core-FRR-Router` (`AS 65420`) and two ExaBGP Anycast edge nodes (`Anycast-Edge-A` `AS 65421` and `Anycast-Edge-B` `AS 65422`) sharing loopback Anycast VIP **`198.51.100.42/32`**.
2. Use AS-path prepending (`as-path [ 65422 65422 ]`) on `Anycast-Edge-B` so `Core-FRR-Router` deterministically prefers `Anycast-Edge-A` (`172.16.42.10`) in steady state.
3. Run `configs/anycast_watchdog.py` inside ExaBGP on `Anycast-Edge-A` polling `http://127.0.0.1:8080/health` every 1 second.
4. Inject a live HTTP `503` service failure (`rm -f /tmp/edge_healthy`) and watch ExaBGP programmatically issue `withdraw route 198.51.100.42/32` — flipping `Core-FRR-Router`'s kernel FIB straight to `Anycast-Edge-B` (`172.16.42.20`) with zero client config changes!
5. Restore health (`touch /tmp/edge_healthy`) and watch ExaBGP automatically re-announce `198.51.100.42/32`, reclaiming primary traffic cleanly.
6. Audit the live TCP/179 BGP UPDATE & WITHDRAW capture (`captures/exabgp-anycast.pcap`).

## Network Topology

![ExaBGP BGP Anycast Failover Topology](gns3/topology.png)

## Replication Paths

### Option A — Import Portable GNS3 Project
1. GNS3 -> **File -> Import portable project** -> `gns3/exabgp-programmatic-bgp-anycast-failover.gns3project`
2. Run `python3 scripts/setup_lab.py && python3 scripts/verify.py`

### Option B — Build from Scratch via GNS3 REST API
```bash
export GNS3_SERVER=http://127.0.0.1:3080
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Cleanup
Stop all nodes and close `ag-demo-exabgp-programmatic-bgp-anycast-failover` in GNS3 when finished.
