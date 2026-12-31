# cloudflare/gortr v0.15.0 — Live RPKI-to-Router (RFC 8210) & FRR BGP Hijack Defense GNS3 Lab

- **Upstream GitHub Repository:** https://github.com/cloudflare/gortr (317★ at discovery, Cloudflare's production Go RPKI-to-Router server)
- **Category:** Network Security
- **GNS3 Project:** `ag-demo-gortr-rpki-bgp-origin-validation-hijack-defense-lab`

## Overview & Learning Objectives
[cloudflare/gortr](https://github.com/cloudflare/gortr) is Cloudflare's production-grade Go RPKI-to-Router (RFC 8210 RTR) server, paired with `rtrdump` and Prometheus metrics. In this 5-node GNS3 lab, `GoRTR-RPKI-Cache` feeds real ROA tables over TCP `:8282` directly into FRRouting's native `bgpd -M rpki` module on `Edge-FRR-AS65601` to defeat live BGP hijacks:
1. Control-plane isolation blocks `Hijacker-AS65666` from touching `GoRTR-RPKI-Cache` while `Edge-FRR-AS65601` scrapes live RTR Prometheus metrics on `:8080`.
2. `Edge-FRR-AS65601` syncs ROAs via RFC 8210 RTR (`show rpki prefix-table`) and applies `route-map RPKI-IN` (`deny rpki invalid`, `valid -> LP 200`, `notfound -> LP 100`).
3. Both `Hijacker-AS65666`'s origin-AS hijack (`198.51.100.0/24` from AS 65666) AND more-specific `/25` sub-prefix maxLength hijack (`198.51.100.0/25`) are dropped cleanly before entering the RIB.
4. `Corp-Client` pings `198.51.100.1` strictly via `Legit-Peer-AS65602`.
5. Live dynamic ROA publication (`rpki-v2.json` adding `203.0.113.0/24 -> AS65602`) pushes an RTR Serial Notify to FRR, evicting `Hijacker-AS65666` and promoting `Legit-Peer-AS65602` to `LP 200` in real time!

## Topology Diagram
![Topology Diagram](gns3/topology.png)

| Node | GNS3 Template | Interface / IP | ASN / Role |
|---|---|---|---|
| `GoRTR-RPKI-Cache` | `BIRD - LabForge` | `eth0: 10.163.30.10/24` | Runs `gortr v0.15.0` (`:8282` RTR, `:8080` metrics) + `rtrdump` |
| `Edge-FRR-AS65601` | `FRR - LabForge` | `eth0: .30.1`, `eth1: .12.1/30`, `eth2: .13.1/30`, `eth3: .10.1` | AS 65601 FRR `bgpd -M rpki` enforcing `route-map RPKI-IN` |
| `Legit-Peer-AS65602` | `FRR - LabForge` | `eth0: 10.163.12.2/30`, `lo: 198.51.100.1/24, 203.0.113.1/24` | Authorized origin AS 65602 |
| `Hijacker-AS65666` | `FRR - LabForge` | `eth0: 10.163.13.2/30`, `lo: 198.51.100.1/24, /25, 203.0.113.1/24` | Rogue AS 65666 attempting Origin-AS & `/25` hijacks |
| `Corp-Client` | `FRR - LabForge` | `eth0: 10.163.10.10/24` | Data-plane verification host |

## Prerequisites
- GNS3 2.2.x server (`GNS3_SERVER`, default `http://127.0.0.1:3080`) with `FRR - LabForge` and `BIRD - LabForge`.
- `gortr v0.15.0` & `rtrdump` binaries (`GORTR_BIN`, `RTRDUMP_BIN`).

## Replication Paths
### Path A: Import Portable GNS3 Project
1. Import `gns3/gortr-rpki-bgp-origin-validation-hijack-defense-lab.gns3project` in GNS3.
2. Start all 5 nodes and run `python3 scripts/setup_lab.py`.

### Path B: Build from Scratch via REST API
```bash
export GNS3_SERVER=http://127.0.0.1:3080
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
```

## Verification
```bash
python3 scripts/verify.py
```
Passing proof is saved in `captures/verify-output.txt`, `captures/gortr-rpki-summary.json`, and `captures/gortr-rpki-rtr.pcap`.

## Cleanup
Stop all 5 nodes and close `ag-demo-gortr-rpki-bgp-origin-validation-hijack-defense-lab` in GNS3 when finished.
