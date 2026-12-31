# EVPN-VXLAN 2×2 Leaf-Spine Clos Fabric & Timed Silent-Failure Failover (FRR 10.x + BFD)

## Featured Open-Source Projects
- **FRRouting (FRR):** [FRRouting/frr](https://github.com/FRRouting/frr) (GPLv2) — eBGP Underlay, BGP EVPN (`l2vpn evpn`), and BFD (`bfdd`)
- **Containerlab:** [srl-labs/containerlab](https://github.com/srl-labs/containerlab) (BSD-3-Clause) — Containerized Clos topology orchestration
- **Category:** Core Networking (Data Center Fabric)

## Recorded Observable Proofs (`captures/convergence-results.json`)
- **2-Way ECMP & EVPN Control Plane:** `leaf-1` installs 2 equal-cost paths (`spine-1` + `spine-2`) to `leaf-2`'s VTEP loopback (`10.255.0.12/32`), learns EVPN Type-2 MAC/IP and Type-3 IMET routes with untouched next-hop (`set ip next-hop unchanged`), and forwards real VXLAN VNI `10010` UDP `:4789` encapsulated frames (`0%` loss, `0.160 ms` avg RTT).
- **Experiment 1 (No BFD, BGP `3/9` timers, TRUE Silent Failure on `spine-1:eth1` with `leaf-1:eth1` carrier staying `UP`):**
  - **Measured outage:** **`6,709.1 ms` (`6.71 s`)**, **`66` contiguous lost pings** (`seq 20 -> 87`) at 10 Hz (`0.1s` interval).
- **Experiment 2 (With BFD `FAST-CLOS` `300ms × 3`, IDENTICAL Silent Failure on `spine-1:eth1`):**
  - **Measured outage:** **`1,101.4 ms` (`1.10 s`)**, **`10` contiguous lost pings** (`seq 20 -> 31`) — **`6.1×` faster convergence!**
- **Hitless Failback:** Flushing `iptables-nft` on `spine-1` restores both BFD peers to `up`, restores 2-way ECMP on `leaf-1`, and maintains `0%` tenant packet loss.

## Quick Replication
```bash
sudo containerlab deploy -t configs/topology.clab.yml
python3 scripts/measure_failover.py --mode no-bfd --spine clab-ag-evpn-vxlan-clos-spine-1 --json-out captures/exp1_nobfd.json
# Enable BFD FAST-CLOS on all 4 routers, then repeat:
python3 scripts/measure_failover.py --mode with-bfd --spine clab-ag-evpn-vxlan-clos-spine-1 --json-out captures/exp2_withbfd.json
sudo containerlab destroy -t configs/topology.clab.yml --cleanup
```

## Learn More & Consulting
- Website: https://www.techtohire.com
- Consulting & About: https://www.techtohire.com/about
- Practice Quizzes: https://quiz.techtohire.com
- Udemy Hands-On Classes: https://www.udemy.com/user/ccai/
