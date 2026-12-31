# EVPN-VXLAN 2×2 Leaf-Spine Clos Fabric & Timed Silent-Failure Failover — Recording Walkthrough

## Opening Hook & Call to Action
- Welcome viewers to this hands-on EVPN-VXLAN 2×2 Leaf-Spine Clos data-center fabric lab built with **FRRouting (FRR 10.x)** and **Containerlab**.
- Remind viewers right at the start:
  - Explore full hands-on networking and security courses on Udemy at **https://www.udemy.com/user/ccai/**.
  - At **https://www.techtohire.com** we offer network engineering and security consulting services — submit a request anytime and we will get back to you as soon as possible (details at **https://www.techtohire.com/about**).

---

## Step 1 — Core Concepts & Architecture
- **Topology:** 2×2 Clos fabric (`spine-1` AS 65100, `spine-2` AS 65100, `leaf-1` AS 65101 VTEP `10.255.0.11`, `leaf-2` AS 65102 VTEP `10.255.0.12`) bridging Tenant VLAN `10` (`10.10.10.0/24`) across VXLAN VNI `10010` (UDP `:4789`) between `host-a` (`10.10.10.11`) and `host-b` (`10.10.10.22`).
- **Control Plane:** eBGP IPv4 Unicast underlay advertises VTEP loopbacks across 2 equal-cost paths (ECMP); eBGP `l2vpn evpn` overlay advertises Type-2 MAC/IP and Type-3 IMET routes with `set ip next-hop unchanged` on both spines so VTEPs encapsulate directly to each other's loopback.
- **Why Silent Failures Matter:** A local cable pull triggers immediate carrier loss, masking control-plane convergence time. A real optical transceiver or spine-forwarding silent failure keeps the leaf interface `UP`, exposing the true gap between BGP Hold Timer expiry and BFD (`300 ms × 3`).

---

## Step 2 — Baseline Fabric, ECMP & VXLAN Encapsulation Proof
1. Deploy the fabric:
   ```bash
   sudo containerlab deploy -t configs/topology.clab.yml
   ```
2. Verify 2-way ECMP on `leaf-1` (`vtysh -c "show ip route 10.255.0.12/32"`), eBGP EVPN peering (`show bgp l2vpn evpn summary`), and learned Type-2 / Type-3 EVPN routes (`show bgp l2vpn evpn`).
3. Verify tenant reachability (`host-a -> host-b`, `10.10.10.22`) and inspect live VXLAN UDP `:4789` encapsulated frames with `tcpdump` (`0%` loss, `0.160 ms` avg RTT).

---

## Step 3 — Experiment 1: True Silent Failure WITHOUT BFD
1. Run the deterministic 10 Hz (`0.1 s` interval) silent-failure harness while `spine-1` drops forwarding on `eth1` via `iptables-nft` (keeping `leaf-1:eth1` carrier `UP`):
   ```bash
   python3 scripts/measure_failover.py --mode no-bfd --spine clab-ag-evpn-vxlan-clos-spine-1 --json-out captures/exp1_nobfd.json
   ```
2. **Measured Result (`captures/convergence-results.json`):**
   - **Outage duration:** **`6,709.1 ms` (`6.71 s`)**
   - **Lost pings:** **`66` contiguous lost packets** (`seq 20 -> 87`) until BGP `3/9` Hold Timer expires and withdraws the `spine-1` ECMP path.
3. Restore `spine-1` forwarding and confirm 2-way ECMP returns cleanly.

---

## Step 4 — Experiment 2: Identical Silent Failure WITH BFD (`FAST-CLOS` `300 ms × 3`)
1. Enable FRR `bfdd` profile `FAST-CLOS` (`transmit-interval 300`, `receive-interval 300`, `detect-multiplier 3`) on all four Clos nodes and attach `neighbor ... bfd profile FAST-CLOS`.
2. Re-run the exact same silent failure:
   ```bash
   python3 scripts/measure_failover.py --mode with-bfd --spine clab-ag-evpn-vxlan-clos-spine-1 --json-out captures/exp2_withbfd.json
   ```
3. **Measured Result (`captures/convergence-results.json`):**
   - **Outage duration:** **`1,101.4 ms` (`1.10 s`)**
   - **Lost pings:** **`10` contiguous lost packets** (`seq 20 -> 31`) — **`6.1×` faster convergence** under identical silent-failure conditions.

---

## Step 5 — Live Troubleshooting & Hitless Failback
1. Show live verification of EVPN VNI `10010` (`show evpn vni 10010`), BFD peer state (`show bfd peers`), and Linux bridge/FDB forwarding (`bridge fdb show dev vxlan10010`).
2. Flush the silent-failure drop rule on `spine-1`, verify both BFD peers return to `up`, 2-way ECMP returns on `leaf-1`, and continuous tenant pings record `0%` packet loss across failback.

---

## Step 6 — Knowledge Check & Closing CTA
- Review all 5 multiple-choice Knowledge Check questions covering `set ip next-hop unchanged`, EVPN Type-2 vs Type-3 routes, silent failure vs carrier loss, BFD detection math (`300 ms × 3`), and VXLAN MTU overhead (`50 bytes`).
- Closing reminder:
  - Check out full hands-on Udemy classes at **https://www.udemy.com/user/ccai/**.
  - Visit **https://www.techtohire.com** (and **https://www.techtohire.com/about**) for network engineering and security consulting services — send us a request and we will get back to you as soon as possible.
  - Practice quizzes at **https://quiz.techtohire.com** and free learning guides at **https://learn.techtohire.com**.
