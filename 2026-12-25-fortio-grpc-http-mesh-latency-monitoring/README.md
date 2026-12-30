# Fortio v1.77.0 Routed eBGP HTTP & gRPC Latency Histogram Monitoring (GNS3 Lab)

- **Upstream Repository:** https://github.com/fortio/fortio (`3,749★`, `v1.77.0`)
- **Category:** Network Monitoring
- **Topology Diagram:** `gns3/topology.png`

## Architecture Overview
A 5-node routed **FRR eBGP (`AS 65311 ↔ AS 65312`)** GNS3 lab running **`fortio/fortio v1.77.0`** on both client (`NetOps-Fortio-Prober`) and server (`Prod-Fortio-Echo` HTTP `:8080` + native gRPC `:8079`) to measure sub-millisecond HTTP and gRPC latency histograms, detect live `tc netem` WAN latency spikes, and validate HTTP `503` fault-injection error budgets:

| Node | Zone / ASN | Interfaces | Role |
|---|---|---|---|
| `NetOps-Fortio-Prober` | Benchmark LAN | `eth0`: `10.112.10.10/24` | Runs `fortio load` HTTP & `-grpc -ping` JSON histogram probes |
| `R1-Edge` | AS `65311` Edge | `eth0`: `10.112.10.1`, `eth1`: `10.112.12.1/30`, `eth2`: `198.51.100.1` | FRR eBGP, `iptables-nft` WAN dropper, `tc netem` WAN delay injector |
| `R2-Core` | AS `65312` Core | `eth0`: `10.112.12.2/30`, `eth1`: `172.16.112.1/24` | FRR eBGP core router advertising `172.16.112.0/24` |
| `Prod-Fortio-Echo` | App Segment | `eth0`: `172.16.112.20/24` (`:8080` HTTP, `:8079` gRPC) | `fortio server` echo & gRPC health/ping responder + `tcpdump` |
| `WAN-Scanner` | Untrusted WAN | `eth0`: `198.51.100.20/24` | Proves untrusted WAN probes are dropped at `R1-Edge` |

## Two Replication Paths
- **Option A (Portable GNS3 Archive):** In GNS3, click **File -> Import portable project** and select `gns3/fortio-grpc-http-mesh-latency-monitoring.gns3project`.
- **Option B (From Scratch via REST API):**
  ```bash
  export GNS3_SERVER=http://127.0.0.1:3080
  python3 scripts/build_gns3_lab.py
  python3 scripts/setup_lab.py
  python3 scripts/verify.py
  ```

## Verification (`scripts/verify.py`)
1. `T1_R1_DROPS_WAN_SCANNER_PROBES`: `WAN-Scanner` probes to `172.16.112.20:8080` are dropped at `R1-Edge`.
2. `T2_FORTIO_HTTP_BASELINE_EBGP_HISTOGRAM`: Baseline HTTP/1.1 load proves `HTTP 200` and low `p99 < 25ms`.
3. `T3_FORTIO_GRPC_PING_BASELINE_HISTOGRAM`: Native gRPC ping load proves `SERVING` and low `p99 < 25ms`.
4. `T4_FORTIO_GRPC_DETECTS_WAN_LATENCY_SPIKE`: Injecting `50ms ± 5ms` WAN delay immediately surfaces `p90 >= 45ms` and `p99 >= 48ms` in gRPC histograms.
5. `T5_RECOVERY_AND_HTTP_503_FAULT_INJECTION_HISTOGRAM`: Removing `tc netem` restores `p99 < 25ms` while `?status=503:25` verifies error-budget distribution.
6. `T6_PCAP_HTTP_AND_GRPC_MESH_ONLY_ZERO_WAN`: Packet capture on `Prod-Fortio-Echo` proves both `:8080` HTTP and `:8079` gRPC traffic from `NetOps-Fortio-Prober` and zero `WAN-Scanner` packets.
