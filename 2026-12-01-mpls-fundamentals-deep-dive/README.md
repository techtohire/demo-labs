# MPLS Fundamentals & L3VPN Hands-On Lab (FRRouting)

This local Docker lab builds a vendor-neutral 4-router MPLS provider core (`pe1` — `p1` — `p2` — `pe2`) using the official pinned FRRouting image (`quay.io/frrouting/frr:10.4.0`), plus two lightweight Alpine Linux customer hosts (`ce-alpha-a` and `ce-alpha-b`) connected into Customer Alpha's Layer 3 VPN (`vrf-alpha`). A second VRF on `pe2` (`vrf-beta`) advertises the exact same IPv4 prefix (`198.51.100.0/24`) with a different Route Distinguisher and Route Target to demonstrate overlapping customer prefixes in MP-BGP VPNv4.

Intended public repository path: `techtohire/demo-labs/2026-12-01-mpls-fundamentals-deep-dive`

## Safety & Addressing Notes
- **Zero published host ports**: `docker-compose.yml` has no `ports:` entries. All router inspection uses `docker exec` and `vtysh`.
- **Private & RFC 5737 addressing only**:
  - Core loopbacks: `10.255.0.1/32` (`pe1`), `10.255.0.2/32` (`p1`), `10.255.0.3/32` (`p2`), `10.255.0.4/32` (`pe2`)
  - Core links: `10.0.12.0/24` (`pe1`–`p1`), `10.0.23.0/24` (`p1`–`p2`), `10.0.34.0/24` (`p2`–`pe2`)
  - Customer Alpha Site A (`vrf-alpha` on `pe1`): `192.0.2.0/24` (`ce-alpha-a` = `192.0.2.10`, `pe1` = `192.0.2.1`)
  - Customer Alpha Site B (`vrf-alpha` on `pe2`): `198.51.100.0/24` (`ce-alpha-b` = `198.51.100.20`, `pe2` = `198.51.100.4`)
  - Customer Beta overlap (`vrf-beta` on `pe2`): `198.51.100.0/24` on `dummy-beta` (`198.51.100.4/24`)
- **No credentials**: No passwords or secrets exist anywhere in this lab.
- **Linux kernel requirement**: MPLS forwarding in Docker relies on the host Linux kernel's `mpls_router` and `mpls_iptunnel` modules. On Linux hosts with those modules available, opening an `AF_MPLS` socket (performed automatically by `scripts/start-frr.sh`) loads `mpls_router` on demand, and `sysctl -w net.mpls.platform_labels=100000` plus per-interface `net.mpls.conf.<if>.input=1` activates kernel MPLS forwarding.

## Topology

```text
[ce-alpha-a]       [pe1]            [p1]             [p2]            [pe2]       [ce-alpha-b]
192.0.2.10  ---- 192.0.2.1      10.0.12.2        10.0.23.3        10.0.34.4 ---- 198.51.100.20
  Site A        (vrf-alpha)    10.0.23.2        10.0.34.3       (vrf-alpha)        Site B
                lo 10.255.0.1  lo 10.255.0.2    lo 10.255.0.3   lo 10.255.0.4
                RD 65000:100                                    RD 65000:100 (vrf-alpha)
                RT 65000:100                                    RD 65000:200 (vrf-beta overlap)
```

## Quick Start

```bash
docker compose up -d
```

Wait about 15–20 seconds for OSPF (Area 0), LDP, and MP-BGP VPNv4 (`AS 65000`) to converge.

---

## Exercise 1: Verify LDP Neighbor Sessions (RFC 5036)

Run `show mpls ldp neighbor` on every core router:

```bash
docker exec mpls-pe1 vtysh -c "show mpls ldp neighbor"
docker exec mpls-p1  vtysh -c "show mpls ldp neighbor"
docker exec mpls-p2  vtysh -c "show mpls ldp neighbor"
docker exec mpls-pe2 vtysh -c "show mpls ldp neighbor"
```

Expected observed output:

```text
# pe1
AF   ID              State       Remote Address    Uptime
ipv4 10.255.0.2      OPERATIONAL 10.255.0.2      00:00:33

# p1
AF   ID              State       Remote Address    Uptime
ipv4 10.255.0.1      OPERATIONAL 10.255.0.1      00:00:33
ipv4 10.255.0.3      OPERATIONAL 10.255.0.3      00:00:31

# p2
AF   ID              State       Remote Address    Uptime
ipv4 10.255.0.2      OPERATIONAL 10.255.0.2      00:00:31
ipv4 10.255.0.4      OPERATIONAL 10.255.0.4      00:00:31

# pe2
AF   ID              State       Remote Address    Uptime
ipv4 10.255.0.3      OPERATIONAL 10.255.0.3      00:00:32
```

Every adjacent core link reaches `OPERATIONAL` over TCP port 646 after UDP port 646 Hello discovery.

---

## Exercise 2: Inspect LDP Label Bindings for One FEC (`10.255.0.4/32`)

Check the Label Information Base (LIB) for PE2's loopback FEC (`10.255.0.4/32`) on all four routers:

```bash
docker exec mpls-pe2 vtysh -c "show mpls ldp ipv4 binding 10.255.0.4/32"
docker exec mpls-p2  vtysh -c "show mpls ldp ipv4 binding 10.255.0.4/32"
docker exec mpls-p1  vtysh -c "show mpls ldp ipv4 binding 10.255.0.4/32"
docker exec mpls-pe1 vtysh -c "show mpls ldp ipv4 binding 10.255.0.4/32"
```

Expected observed output (exact label numbers are dynamically allocated by `ldpd` from the local pool starting at 16; one verified run produced the chain below):

```text
# pe2 (egress for 10.255.0.4/32 -> allocates imp-null for PHP)
AF   Destination          Nexthop         Local Label Remote Label  In Use
ipv4 10.255.0.4/32        10.255.0.3      imp-null    16                no

# p2 (penultimate hop -> allocates 16 locally, uses imp-null toward pe2)
AF   Destination          Nexthop         Local Label Remote Label  In Use
ipv4 10.255.0.4/32        10.255.0.2      16          19                no
ipv4 10.255.0.4/32        10.255.0.4      16          imp-null         yes

# p1 (transit -> allocates 19 locally, swaps to 16 toward p2)
AF   Destination          Nexthop         Local Label Remote Label  In Use
ipv4 10.255.0.4/32        10.255.0.1      19          20                no
ipv4 10.255.0.4/32        10.255.0.3      19          16               yes

# pe1 (ingress -> pushes 19 learned from p1)
AF   Destination          Nexthop         Local Label Remote Label  In Use
ipv4 10.255.0.4/32        10.255.0.2      20          19               yes
```

Notice two RFC 5036 behaviors directly visible in this output:
1. **Downstream Unsolicited allocation**: Label bindings propagate right-to-left (`pe2` allocates `imp-null` -> `p2` allocates `16` -> `p1` allocates `19` -> `pe1` pushes `19`).
2. **Liberal Label Retention**: `p1` retains `pe1`'s label `20` (`In Use = no`) and `p2` retains `p1`'s label `19` (`In Use = no`), keeping non-best-path bindings cached in the LIB.

---

## Exercise 3: Trace Push, Swap, PHP Pop, and VPN Pop Across the Label Tables

Inspect the ingress push on `pe1`, the transit swap on `p1`, the penultimate hop pop on `p2`, and the VPN pop on `pe2`:

```bash
docker exec mpls-pe1 vtysh -c "show ip route 10.255.0.4/32"
docker exec mpls-pe1 ip route show vrf vrf-alpha
docker exec mpls-p1  vtysh -c "show mpls table"
docker exec mpls-p2  vtysh -c "show mpls table"
docker exec mpls-pe2 vtysh -c "show mpls table"
```

Expected observed output (matching the label run above):

```text
# pe1 (Ingress PUSH: outer LDP label 19 + inner BGP VPN label 80)
198.51.100.0/24 nhid 20  encap mpls  19/80 via 10.0.12.2 dev eth0 proto bgp metric 20

# p1 (Transit SWAP: 19 -> 16 toward 10.0.23.3)
 Inbound Label  Type  Nexthop    Outbound Label
 ------------------------------------------------
 19             LDP   10.0.23.3  16

# p2 (Penultimate Hop POP: 16 -> implicit-null toward 10.0.34.4)
 Inbound Label  Type  Nexthop    Outbound Label
 ------------------------------------------------
 16             LDP   10.0.34.4  implicit-null

# pe2 (Egress VPN POP: inner label 80 -> vrf-alpha)
 Inbound Label  Type  Nexthop    Outbound Label
 ------------------------------------------------
 80             BGP   vrf-alpha  -
 81             BGP   vrf-beta   -
```

---

## Exercise 4: Verify L3VPN VRF Routes, Overlapping Prefix Disambiguation, and End-to-End Forwarding

Inspect MP-BGP VPNv4 routes, VRF routing tables, and test real data-plane connectivity from Site A (`192.0.2.10`) to Site B (`198.51.100.20`):

```bash
docker exec mpls-pe1 vtysh -c "show bgp ipv4 vpn"
docker exec mpls-pe1 vtysh -c "show ip route vrf vrf-alpha"
docker exec mpls-pe2 vtysh -c "show ip route vrf vrf-beta"
docker exec mpls-ce-alpha-a ping -c 3 198.51.100.20
```

Expected observed output:

```text
# pe1: show bgp ipv4 vpn (same 198.51.100.0/24 prefix disambiguated by RD)
Route Distinguisher: 65000:100
 *>  192.0.2.0/24     0.0.0.0@4<               0         32768 ?
    UN=0.0.0.0 EC{65000:100} label=80 type=bgp, subtype=5
 *>i 198.51.100.0/24  10.255.0.4               0    100      0 ?
    UN=10.255.0.4 EC{65000:100} label=80 type=bgp, subtype=0
Route Distinguisher: 65000:200
 *>i 198.51.100.0/24  10.255.0.4               0    100      0 ?
    UN=10.255.0.4 EC{65000:200} label=81 type=bgp, subtype=0

# pe1: show ip route vrf vrf-alpha (imports ONLY RT 65000:100, pushes label stack 19/80)
IPv4 unicast VRF vrf-alpha:
C>* 192.0.2.0/24 is directly connected, eth1, weight 1, 00:00:55
L>* 192.0.2.1/32 is directly connected, eth1, weight 1, 00:00:55
B>  198.51.100.0/24 [200/0] via 10.255.0.4 (vrf default) (recursive), label 80, weight 1, 00:00:30
  *                           via 10.0.12.2, eth0 (vrf default), label 19/80, weight 1, 00:00:30

# ce-alpha-a -> ce-alpha-b end-to-end L3VPN ping
PING 198.51.100.20 (198.51.100.20): 56 data bytes
64 bytes from 198.51.100.20: seq=0 ttl=62 time=0.173 ms
64 bytes from 198.51.100.20: seq=1 ttl=62 time=0.221 ms
64 bytes from 198.51.100.20: seq=2 ttl=62 time=0.120 ms
3 packets transmitted, 3 packets received, 0% packet loss
```

Notice how `pe1` receives both `65000:100:198.51.100.0/24` (label `80`, RT `65000:100`) and `65000:200:198.51.100.0/24` (label `81`, RT `65000:200`) in MP-BGP without collision, and installs only the `RT 65000:100` route into `vrf-alpha`.

## Cleanup

```bash
docker compose down
```
