# osrg/gobgp v4.12.0 — Programmatic BGP RTBH DDoS Mitigation & Self-Healing Lab (GNS3)

- **Upstream Repository:** [osrg/gobgp](https://github.com/osrg/gobgp) (`4,129★` at discovery, `v4.12.0` static Linux binaries)
- **Category:** Network Automation
- **GNS3 Project:** `ag-demo-gobgp-programmatic-rtbh-bgp-automation`

## Overview & Learning Objectives
During volumetric DDoS attacks, manually logging into edge routers via SSH to add null routes is far too slow and error-prone. **GoBGP** (`osrg/gobgp`) provides a programmable, gRPC-driven BGP speaker built in Go that lets security automation inject and withdraw **Remotely Triggered Black Hole (RTBH)** `/32` routes across an entire edge fleet in milliseconds! In this live GNS3 lab, you will:
1. Peer **GoBGP v4.12.0 (`AS 65400`)** live over TCP port 179 eBGP with **FRRouting `Edge-FRR-GW` (`AS 65401`)** in a 100% air-gapped lab (`OOB-NAT eth1=down`).
2. Configure FRR's `GOBGP-RTBH-IN` route-map matching BGP community **`65400:666`** and rewriting next-hop to RFC 5737 blackhole **`192.0.2.1`**.
3. Inject `gobgp global rib add 172.16.34.100/32 community 65400:666` via gRPC and verify live kernel `blackhole` installation dropping 100% of traffic to the victim VIP while sibling host `172.16.34.10` remains completely healthy!
4. Withdraw the route (`gobgp global rib del 172.16.34.100/32`) and prove instant automated service recovery + TCP/179 BGP UPDATE/WITHDRAW wire PCAP!

## Topology
![Topology](gns3/topology.png)

## Two Replication Paths
- **Option A (Portable GNS3 Archive):** `File -> Import portable project` -> `gns3/gobgp-programmatic-rtbh-bgp-automation.gns3project`
- **Option B (Automated REST API Build):**
```bash
export GNS3_SERVER=http://127.0.0.1:3080
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Verification & Cleanup
Run `python3 scripts/verify.py` and confirm `SUMMARY: 6/6 CHECKS PASSED`. Real outputs are written to `captures/verify-output.txt`, `captures/gobgp-rtbh-bgp-updates.pcap`, `captures/frr-rtbh-bgp-prefix.json`, and `captures/gobgp-rtbh-audit.json`. Stop all nodes and close the GNS3 project when finished.
