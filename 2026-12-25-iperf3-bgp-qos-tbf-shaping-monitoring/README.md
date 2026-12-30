# iperf3 Routed eBGP QoS TBF Shaping & UDP Jitter Monitoring (GNS3 Lab)

- **Upstream Repository:** https://github.com/esnet/iperf (`8,967★`, `iperf3 3.11`)
- **Category:** Network Monitoring
- **Topology Diagram:** `gns3/topology.png`

## Architecture Overview
A 5-node routed **FRR eBGP (`AS 65321 ↔ AS 65322`)** GNS3 lab using **`esnet/iperf` (`iperf3`)** JSON telemetry to verify unshaped TCP throughput, enforce live `tc tbf` 20 Mbps QoS bandwidth shaping, measure `tc netem` UDP jitter, and block unauthorized WAN `:5201` bandwidth floods:

| Node | Zone / ASN | Interfaces | Role |
|---|---|---|---|
| `NetOps-Iperf-Client` | Benchmark LAN | `eth0`: `10.115.10.10/24` | Runs `iperf3 -J` TCP & UDP tests |
| `R1-Edge` | AS `65321` Edge | `eth0`: `10.115.10.1`, `eth1`: `10.115.12.1/30`, `eth2`: `198.51.100.1` | FRR eBGP, `iptables-nft` WAN dropper, `tc tbf` 20 Mbps shaper + `tc netem` jitter |
| `R2-Core` | AS `65322` Core | `eth0`: `10.115.12.2/30`, `eth1`: `172.16.115.1/24` | FRR eBGP peer advertising `172.16.115.0/24` |
| `Prod-Iperf-Server` | App Segment | `eth0`: `172.16.115.20/24` (`:5201`) | `iperf3 -s` receiver + `tcpdump` proof |
| `WAN-Flood` | Untrusted WAN | `eth0`: `198.51.100.20/24` | Proves untrusted WAN flood is dropped at `R1-Edge` |

## Two Replication Paths
- **Option A (Portable GNS3 Archive):** In GNS3, click **File -> Import portable project** and select `gns3/iperf3-bgp-qos-tbf-shaping-monitoring.gns3project`.
- **Option B (From Scratch via REST API):**
  ```bash
  export GNS3_SERVER=http://127.0.0.1:3080
  python3 scripts/build_gns3_lab.py
  python3 scripts/setup_lab.py
  python3 scripts/verify.py
  ```

## Verification (`scripts/verify.py`)
1. `T1_R1_DROPS_WAN_IPERF_FLOOD`: `WAN-Flood` TCP `:5201` traffic is dropped at `R1-Edge`.
2. `T2_BASELINE_UNSHAPED_TCP_THROUGHPUT`: Unshaped routed TCP throughput exceeds `200 Mbps`.
3. `T3_TC_TBF_20MBPS_QOS_SHAPER_ENFORCED`: Applying `tc tbf rate 20mbit` caps `iperf3` TCP throughput accurately to `~20 Mbps`.
4. `T4_IPERF3_UDP_DETECTS_WAN_JITTER`: Applying `tc netem delay 15ms 4ms` surfaces elevated UDP jitter in `iperf3 -u -J`.
5. `T5_QOS_REMOVAL_RESTORES_LINE_RATE_THROUGHPUT`: Removing `tc qdisc` restores throughput above `200 Mbps`.
6. `T6_PCAP_ROUTED_IPERF3_ONLY_ZERO_WAN`: Compact packet capture proves routed `iperf3` traffic only and zero `WAN-Flood` packets.
