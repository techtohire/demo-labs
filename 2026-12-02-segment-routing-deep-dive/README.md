# Segment Routing Deep Dive — Hands-On FRRouting Docker Lab

This lab implements the exact four-router diamond topology taught in **Segment Routing Deep Dive: SR-MPLS, SRv6, and TI-LFA**, using official pinned Docker images (`quay.io/frrouting/frr:10.4.0` and `alpine:3.21`) running IS-IS Segment Routing (RFC 8667), MPLS forwarding in the Linux kernel, TI-LFA fast reroute, and an SR-TE policy via FRR `pathd`.

## Topology & Lab Addressing Plan (Teaching Allocation)

```
                10.84.12.0/29 (metric 10)          10.84.24.0/29 (metric 10)
              ┌────────────────────────────► R2 ◄────────────────────────────┐
              │       .2             .3   (lo .2)   .2              .3       │
H1 ─────────► R1                                                             R4 ─────────► H4
10.84.1.10   (lo .1)                                                      (lo .4)   10.84.4.10
10.84.1.0/24  │       .2             .3   (lo .3)   .2              .3       │      10.84.4.0/24
              └────────────────────────────► R3 ◄────────────────────────────┘
                10.84.13.0/29 (metric 10)          10.84.34.0/29 (metric 10)
```

### Segment Routing Plan (Lab Teaching Allocation)

| Router | Loopback (`/32`) | IS-IS System ID | SRGB | Prefix-SID Index | Computed Label (`Base + Index`) | SRLB (Local) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `r1` | `10.84.255.1/32` | `0100.8400.0001` | `16000 - 23999` | `1` | `16001` | `15000 - 15999` |
| `r2` | `10.84.255.2/32` | `0100.8400.0002` | `16000 - 23999` | `2` | `16002` | `15000 - 15999` |
| `r3` | `10.84.255.3/32` | `0100.8400.0003` | `16000 - 23999` | `3` | `16003` | `15000 - 15999` |
| `r4` | `10.84.255.4/32` | `0100.8400.0004` | `16000 - 23999` | `4` | `16004` | `15000 - 15999` |

## Safety & Requirements

- **Safe by default**: Zero published host ports (no `ports:` entries). All networks are Docker `internal: true` bridges using RFC 1918 `10.84.0.0/16` addressing. No credentials or passwords are used. All access is via `docker exec`.
- **Why `privileged: true` is required on the router containers**: FRR's `zebra` daemon programs the Linux kernel MPLS forwarding table (`AF_MPLS` netlink) and sets `net.mpls.platform_labels` and `net.mpls.conf.<iface>.input=1`. Containers require `privileged: true` to adjust kernel MPLS sysctls and program MPLS routes.
- **Linux kernel MPLS note**: Linux hosts must have `CONFIG_MPLS_ROUTING` and `CONFIG_MPLS_IPTUNNEL` available in the host kernel (most modern Linux kernels auto-load `mpls_router` and `mpls_iptunnel` on the first `AF_MPLS` netlink call from Zebra; if your host kernel was built without MPLS support, the FRR IS-IS Segment Routing control plane still converges, while kernel MPLS data-plane forwarding will not be active).

## Start the Lab

```bash
docker compose up -d
# Wait ~10 seconds for IS-IS adjacencies and SPF convergence
docker compose ps
```

---

## Exercise 1: Inspect the IGP Segment Routing Database (SRGB, Prefix-SIDs & Adjacency-SIDs)

Run on `sr-r1`:

```bash
docker exec sr-r1 vtysh -c "show isis segment-routing node"
docker exec sr-r1 vtysh -c "show isis database detail"
```

### Expected Output (Observed)

`show isis segment-routing node`:
```text
Area CORE:
 IS-IS L2 SR-Nodes:

 System ID       SRGB           SRLB           Algorithm  MSD
 --------------------------------------------------------------
 0100.8400.0001  16000 - 23999  15000 - 15999  SPF        16
 0100.8400.0002  16000 - 23999  15000 - 15999  SPF        16
 0100.8400.0003  16000 - 23999  15000 - 15999  SPF        16
 0100.8400.0004  16000 - 23999  15000 - 15999  SPF        16
```

Key lines from `show isis database detail` (RFC 8667 sub-TLVs flooded in LSPs):
```text
r2.00-00:
  Router Capability: 10.84.255.2 , D:0, S:0
    Segment Routing: I:1 V:1, Global Block Base: 16000 Range: 8000
    SR Local Block Base: 15000 Range: 1000
  Extended Reachability: 0100.8400.0001.00 (Metric: 10)
    Adjacency-SID: 15000, Weight: 0, Flags: F:0 B:0, V:1, L:1, S:0, P:0
  Extended Reachability: 0100.8400.0004.00 (Metric: 10)
    Adjacency-SID: 15001, Weight: 0, Flags: F:0 B:0, V:1, L:1, S:0, P:0
  Extended IP Reachability: 10.84.255.2/32 (Metric: 10)
      SR Prefix-SID Index: 2, Algorithm: 0, Flags: NODE PHP
```

Notice that `r1`, `r2`, `r3`, and `r4` all advertise the exact same SRGB (`16000 - 23999`) and Prefix-SID indexes `1`, `2`, `3`, and `4`, so every router computes labels `16001`, `16002`, `16003`, and `16004` without LDP or RSVP-TE. Notice also that `Adjacency-SID: 15001` is reused locally on multiple routers for different links (`Flags: V:1, L:1`).

---

## Exercise 2: Inspect the MPLS Forwarding Table on a Transit Router (`r2`)

Run on `sr-r2` (and compare against the Linux kernel MPLS table):

```bash
docker exec sr-r2 vtysh -c "show mpls table"
docker exec sr-r2 ip -M route show
```

### Expected Output (Observed)

```text
 Inbound Label  Type        Nexthop     Outbound Label
 -------------------------------------------------------
 15000          SR (IS-IS)  10.84.12.2  implicit-null
 15001          SR (IS-IS)  10.84.24.3  implicit-null
 15002          SR (IS-IS)  10.84.12.2  implicit-null
 15003          SR (IS-IS)  10.84.24.3  implicit-null
 16001          SR (IS-IS)  10.84.12.2  implicit-null
 16003          SR (IS-IS)  10.84.24.3  16003
 16003          SR (IS-IS)  10.84.12.2  16003
 16004          SR (IS-IS)  10.84.24.3  implicit-null
```

### Label Operations on `r2` (RFC 8402 / RFC 8660 Terms)

- **Label `16004` (`10.84.255.4/32`, R4)**: Outbound label is `implicit-null` -> **`NEXT` (Penultimate-Hop Popping / POP)**. Because `r2` is one hop from `r4` and `r4` advertised the `PHP` flag, `r2` pops `16004` and forwards the unlabeled IP packet to `10.84.24.3`.
- **Label `16003` (`10.84.255.3/32`, R3)**: Outbound label is `16003` over two equal-cost next-hops -> **`CONTINUE` (SWAP)** with ECMP, because `r3` is two hops away from `r2`.
- **Label `15001` (Adjacency-SID for `r2 -> r4`)**: Outbound label is `implicit-null` toward `10.84.24.3` -> **`NEXT` (POP)** and cross-connect strictly over the `r2 -> r4` link.

Also inspect the headend `r1` route for `10.84.255.4/32` to see **`PUSH 16004`** with ECMP:

```bash
docker exec sr-r1 vtysh -c "show ip route 10.84.255.4/32"
docker exec sr-r1 ip route show 10.84.255.4/32
```

Observed output:
```text
Routing entry for 10.84.255.4/32
  Known via "isis", distance 115, metric 30, best
  * 10.84.12.3, via eth1, label 16004, weight 1
  * 10.84.13.3, via eth2, label 16004, weight 1
```
```text
10.84.255.4 nhid 36 proto isis metric 20
        nexthop  encap mpls  16004 via 10.84.13.3 dev eth2 weight 1
        nexthop  encap mpls  16004 via 10.84.12.3 dev eth1 weight 1
```

---

## Exercise 3: End-to-End Ping & Path Trace from `h1` to `h4` (and `r1` to `r4` Loopback)

Run from `sr-h1` and `sr-r1`:

```bash
docker exec sr-h1 ping -c 3 10.84.4.10
docker exec sr-h1 traceroute -n -w 1 10.84.4.10
docker exec sr-r1 ping -c 2 10.84.255.4
```

### Expected Output (Observed)

```text
PING 10.84.4.10 (10.84.4.10): 56 data bytes
64 bytes from 10.84.4.10: seq=0 ttl=61 time=0.355 ms
64 bytes from 10.84.4.10: seq=1 ttl=61 time=0.192 ms
64 bytes from 10.84.4.10: seq=2 ttl=61 time=0.155 ms
--- 10.84.4.10 ping statistics ---
3 packets transmitted, 3 packets received, 0% packet loss

traceroute to 10.84.4.10 (10.84.4.10), 30 hops max, 46 byte packets
 1  10.84.1.2   0.008 ms  0.006 ms  0.005 ms
 2  10.84.13.3  0.005 ms  0.008 ms  0.006 ms
 3  10.84.34.3  0.006 ms  0.007 ms  0.006 ms
 4  10.84.4.10  0.005 ms  0.009 ms  0.010 ms
```

Because `r1` has equal-cost paths across `r2` (`10.84.12.3`) and `r3` (`10.84.13.3`), standard IGP ECMP picks one branch per flow (above: `r1 -> r3 -> r4 -> h4`). Meanwhile, `ping 10.84.255.4` from `r1` traverses the Linux kernel `encap mpls 16004` route with 0% packet loss.

---

## Exercise 4: Steer via Adjacency-SID & Inspect SR-TE Policy + TI-LFA Repair List

### Part A — Define an RFC 9256 SR Policy Using `[16002, 15001]` in FRR `pathd`

First confirm `r2`'s Adjacency-SID toward `r4` (`15001`) from Exercise 1, then configure an explicit SR Policy on `sr-r1`:

```bash
docker exec sr-r1 vtysh \
  -c "configure terminal" \
  -c "segment-routing" \
  -c "traffic-eng" \
  -c "segment-list STEER-VIA-R2-R4" \
  -c "index 10 mpls label 16002" \
  -c "index 20 mpls label 15001" \
  -c "exit" \
  -c "policy color 100 endpoint 10.84.255.4" \
  -c "name TO-R4-VIA-R2" \
  -c "binding-sid 24100" \
  -c "candidate-path preference 100 name EXPLICIT-R2-R4 explicit segment-list STEER-VIA-R2-R4" \
  -c "end"
docker exec sr-r1 vtysh -c "show sr-te policy detail"
docker exec sr-r1 vtysh -c "show mpls table"
```

Observed output:
```text
Endpoint: 10.84.255.4  Color: 100  Name: TO-R4-VIA-R2  BSID: 24100  Status: Active
  * Preference: 100  Name: EXPLICIT-R2-R4  Type: explicit  Segment-List: STEER-VIA-R2-R4  Protocol-Origin: Local
```
```text
 Inbound Label  Type        Nexthop     Outbound Label
 -------------------------------------------------------
 ...
 24100          SR-TE       10.84.12.3  15001
```

Because `r1` is directly adjacent to `r2` and `r2` advertised PHP (`Flags: NODE PHP`), FRR resolves the top segment `16002` to next-hop `10.84.12.3` with `implicit-null` and puts `r2`'s Adjacency-SID `15001` on the wire.

### Part B — Steer `h1 -> h4` Traffic Explicitly Through `r2`'s Adjacency-SID `15001`

Install a steered static MPLS route on `sr-r1` pushing `15001` toward `r2` (`10.84.12.3`), and verify `r2`'s interface counters increase for every ping packet:

```bash
docker exec sr-r1 vtysh -c "configure terminal" -c "ip route 10.84.4.10/32 10.84.12.3 label 15001" -c "end"
docker exec sr-r1 ip route show 10.84.4.10/32
docker exec sr-r2 ip -s link show eth0 | grep -A1 "RX:"
docker exec sr-h1 ping -c 10 -i 0.1 10.84.4.10
docker exec sr-r2 ip -s link show eth0 | grep -A1 "RX:"
```

Observed output:
- Kernel route on `sr-r1`: `10.84.4.10 nhid 38 encap mpls 15001 via 10.84.12.3 dev eth1 proto 196 metric 20`
- `h1 -> h4` ping: `10 packets transmitted, 10 packets received, 0% packet loss`
- `r2` `eth0` RX packets increment by exactly 10 packets as `r2` pops `15001` (`NEXT`) and forwards straight out `r2 -> r4`.

### Bonus — Inspect Live TI-LFA Protection Computed by FRR

```bash
docker exec sr-r1 vtysh -c "show isis fast-reroute summary"
docker exec sr-r1 vtysh -c "show ip route 10.84.255.2/32"
```

Observed output:
```text
 Protection \ Priority     Critical  High      Medium    Low       Total
 ---------------------------------------------------------------------------
 Classic LFA               0         0         0         0         0
 Remote LFA                0         0         0         0         0
 Topology Independent LFA  0         0         2         4         6
 ECMP                      0         0         1         1         2
 Unprotected               0         0         0         0         0
 Protection coverage       0.00%     0.00%     100.00%   100.00%   100.00%
```
And for `10.84.255.2/32` (`r2`), `show ip route` on `r1` shows the primary path via `eth1` (`10.84.12.3`) and the pre-computed TI-LFA backup path via `eth2` (`10.84.13.3`, `r3`) pushing repair label stack **`16004/16002`** (`r4` as PQ node, then `r2`).

## Clean Up

```bash
docker compose down
```
