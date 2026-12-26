# Trippy 0.13.0 — Multi-Hop eBGP Path Monitoring, `tc netem` Fault Isolation & Segmented Probe Control Plane in GNS3

- **Featured Open-Source Project:** [fujiapple852/trippy](https://github.com/fujiapple852/trippy) (`v0.13.0`, **8,299★** at discovery)
- **Category:** Network Monitoring
- **Why It's Trending:** Written in Rust, Trippy combines `traceroute` and `ping` into a modern multi-protocol (`ICMP`, `UDP`, `TCP`) diagnostic probe with JSON/CSV/TUI reporting, per-hop jitter/loss analytics, and zero runtime dependencies via static `musl` builds.

## Learning Objectives
1. Build a 5-node, 4-subnet live **FRR eBGP (`AS 65101 <-> AS 65102`)** routed fabric inside GNS3.
2. Lock down perimeter probing with `iptables-nft` on `R1-Access-FRR` so untrusted `WAN-Scanner` (`192.0.2.50`) cannot probe internal transit or application subnets.
3. Run automated **Trippy 0.13.0 `--mode json`** ICMP and TCP (`:8080`) multi-hop traces to baseline healthy 3-hop routing (`10.91.10.1 -> 10.91.12.2 -> 10.91.20.20`).
4. Inject live transit link degradation (`tc qdisc replace dev eth0 root netem delay 55ms 5ms loss 25%`) on `R2-Core-FRR` and watch Trippy pinpoint the exact hop where latency and packet loss begin.
5. Remediate the link impairment, verify SLO recovery, and confirm real wire traffic via `captures/trippy-bgp-path.pcap`.

## Topology Diagram
![Trippy Multi-Hop eBGP Topology](gns3/topology.png)

| Node | Template | Interfaces | Role |
|---|---|---|---|
| `NetMon-Trippy-Probe` | `FRR - LabForge` | `eth0: 10.91.10.10/24` | Trippy 0.13.0 Probe & SLO Evaluator |
| `R1-Access-FRR` | `FRR - LabForge` | `eth0: 10.91.10.1/24`, `eth1: 10.91.12.1/30`, `eth2: 192.0.2.1/24` | AS 65101 eBGP Router & `iptables-nft` Firewall |
| `R2-Core-FRR` | `FRR - LabForge` | `eth0: 10.91.12.2/30`, `eth1: 10.91.20.1/24` | AS 65102 eBGP Router & `tc netem` Fault Point |
| `App-Target-Server` | `FRR - LabForge` | `eth0: 10.91.20.20/24` | Target HTTP `:8080` & ICMP Endpoint |
| `WAN-Scanner` | `FRR - LabForge` | `eth0: 192.0.2.50/24` | Untrusted External Scanner (Blocked) |

## Prerequisites
- Local GNS3 server (`GNS3_SERVER`, default `http://127.0.0.1:3080`) with `FRR - LabForge` (`frrouting/frr:latest`), `Ethernet switch`, and `NAT` templates
- Python 3.10+ and Docker CLI access

## Two Ways to Replicate
- **Option A (Portable Archive):** Open GNS3 -> `File -> Import portable project` -> select `gns3/trippy-multi-hop-bgp-path-diagnostics.gns3project`.
- **Option B (From Scratch via API):**
  ```bash
  export GNS3_SERVER="http://127.0.0.1:3080"
  python3 scripts/build_gns3_lab.py
  python3 scripts/setup_lab.py
  python3 scripts/verify.py
  ```

## Verification & Cleanup
Run `python3 scripts/verify.py` to execute all 6 automated checks (`T1`–`T6`) and populate `captures/verify-output.txt`, `captures/trippy-*.json`, and `captures/trippy-bgp-path.pcap`. Stop all nodes and close the `ag-demo-trippy-multi-hop-bgp-path-diagnostics` project in GNS3 when finished.
