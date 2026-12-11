# FRR EVPN/VXLAN Fabric Lab

A runnable, two-leaf BGP EVPN/VXLAN Layer-2 fabric lab built with [FRRouting](https://frrouting.org/) (`quay.io/frrouting/frr:10.4.0`) and Alpine Linux (`alpine:3.21`) containers. Two leaf VTEPs peer directly over an underlay Docker bridge using eBGP L2VPN EVPN (RFC 7432 / RFC 8365), exchange type-2 MAC/IP and type-3 inclusive multicast routes for VXLAN VNI `10010` (RFC 7348), and serve a shared distributed anycast gateway (`10.10.10.1` / `00:00:5e:00:01:01`) to two isolated host containers connected strictly via Linux `veth` pairs.

## Architecture

```text
                    Docker Underlay Bridge: evpn-underlay
                     10.255.0.0/24 (gateway 10.255.0.1)
                                     |
             +-----------------------+-----------------------+
             |                                               |
      eth0: 10.255.0.11                               eth0: 10.255.0.12
 +------------------------------+  Direct eBGP   +------------------------------+
 | evpn-leaf1  (FRR 10.4.0)     |  L2VPN EVPN    | evpn-leaf2  (FRR 10.4.0)     |
 | AS 65101 | RID 10.255.0.11   |<==============>| AS 65102 | RID 10.255.0.12   |
 |                              |                |                              |
 | vxlan10010 (VNI 10010, 4789) |<=== VXLAN ====>| vxlan10010 (VNI 10010, 4789) |
 |   nolearning, EVPN FDB       |   UDP / 4789   |   nolearning, EVPN FDB       |
 |            |                 |                |            |                 |
 | bridge: br10010              |                | bridge: br10010              |
 |   MAC 02:42:ac:10:00:01      |                |   MAC 02:42:ac:10:00:02      |
 |   +-- br10010-v0 (macvlan)   |                |   +-- br10010-v0 (macvlan)   |
 |       Anycast GW: 10.10.10.1 |                |       Anycast GW: 10.10.10.1 |
 |       MAC 00:00:5e:00:01:01  |                |       MAC 00:00:5e:00:01:01  |
 |       (pinned local in FDB)  |                |       (pinned local in FDB)  |
 |   +-- veth-evpn-h1           |                |   +-- veth-evpn-h2           |
 +--------------|---------------+                +--------------|---------------+
                | veth pair (no Docker bridge)                  | veth pair (no Docker bridge)
                |                                               |
 +--------------|---------------+                +--------------|---------------+
 | eth0: 10.10.10.11/24         |                | eth0: 10.10.10.12/24         |
 | MAC:  02:42:0a:0a:0a:11      |                | MAC:  02:42:0a:0a:0a:12      |
 | GW:   10.10.10.1             |                | GW:   10.10.10.1             |
 | evpn-host1 (alpine:3.21)     |                | evpn-host2 (alpine:3.21)     |
 | network_mode: none           |                | network_mode: none           |
 +------------------------------+                +------------------------------+
```

### How the Overlay Works

- **Control plane**: `evpn-leaf1` (AS `65101`) and `evpn-leaf2` (AS `65102`) run `zebra` and `bgpd` with `frr defaults datacenter`, `ipv4 unicast` deactivated on the peer, and `address-family l2vpn evpn` active with `advertise-all-vni` and `advertise-default-gw`.
- **Data plane**: Each leaf creates bridge `br10010` (`stp_state 0`) and enslaves VXLAN interface `vxlan10010` (`id 10010 dstport 4789 local <vtep-ip> nolearning`) with bridge data-plane learning disabled (`bridge link set dev vxlan10010 learning off`). Remote host MACs and BUM replication endpoints are programmed exclusively by FRR BGP EVPN.
- **Distributed Anycast Gateway**: Both leaves attach a private `macvlan` interface `br10010-v0` on `br10010` with shared IP `10.10.10.1/24` and shared virtual MAC `00:00:5e:00:01:01`, pinned locally via `bridge fdb replace 00:00:5e:00:01:01 dev br10010 self local`. This lets each leaf answer its local host's default-gateway traffic directly with zero duplicate ICMP replies.
- **Host Isolation**: `evpn-host1` and `evpn-host2` start with `network_mode: none` so Docker never creates a shortcut bridge between them. `scripts/setup-fabric.sh` links each host's `eth0` directly to its leaf's `veth-evpn-h*` port on `br10010`.

## Addressing Plan

### Containers & Underlay (`evpn-underlay`: `10.255.0.0/24`, gw `10.255.0.1`)

| Container | Image | Role | BGP ASN | Router ID / VTEP IP | Underlay Interface | Host Ports |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `evpn-leaf1` | `quay.io/frrouting/frr:10.4.0` | Leaf VTEP 1 | `65101` | `10.255.0.11` | `eth0` (`10.255.0.11/24`) | None |
| `evpn-leaf2` | `quay.io/frrouting/frr:10.4.0` | Leaf VTEP 2 | `65102` | `10.255.0.12` | `eth0` (`10.255.0.12/24`) | None |
| `evpn-host1` | `alpine:3.21` | Overlay Host 1 | — | — | None (`network_mode: none`) | None |
| `evpn-host2` | `alpine:3.21` | Overlay Host 2 | — | — | None (`network_mode: none`) | None |

### Overlay Interfaces (VNI `10010`, Subnet `10.10.10.0/24`)

| Container | Interface | Type | IPv4 Address | MAC Address | Master / Peer |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `evpn-leaf1` | `br10010` | Linux bridge (`stp_state 0`) | — | `02:42:ac:10:00:01` | — |
| `evpn-leaf1` | `vxlan10010` | VXLAN (VNI `10010`, UDP `4789`, `nolearning`) | Local `10.255.0.11` | Kernel-assigned | Master `br10010` |
| `evpn-leaf1` | `br10010-v0` | `macvlan` (`mode private`, Anycast GW) | `10.10.10.1/24` | `00:00:5e:00:01:01` | Link `br10010` (local FDB pin) |
| `evpn-leaf1` | `veth-evpn-h1` | `veth` | — | Kernel-assigned | Master `br10010` <-> `evpn-host1:eth0` |
| `evpn-leaf2` | `br10010` | Linux bridge (`stp_state 0`) | — | `02:42:ac:10:00:02` | — |
| `evpn-leaf2` | `vxlan10010` | VXLAN (VNI `10010`, UDP `4789`, `nolearning`) | Local `10.255.0.12` | Kernel-assigned | Master `br10010` |
| `evpn-leaf2` | `br10010-v0` | `macvlan` (`mode private`, Anycast GW) | `10.10.10.1/24` | `00:00:5e:00:01:01` | Link `br10010` (local FDB pin) |
| `evpn-leaf2` | `veth-evpn-h2` | `veth` | — | Kernel-assigned | Master `br10010` <-> `evpn-host2:eth0` |
| `evpn-host1` | `eth0` | `veth` (default gw `10.10.10.1`) | `10.10.10.11/24` | `02:42:0a:0a:0a:11` | Peer `evpn-leaf1:veth-evpn-h1` |
| `evpn-host2` | `eth0` | `veth` (default gw `10.10.10.1`) | `10.10.10.12/24` | `02:42:0a:0a:0a:12` | Peer `evpn-leaf2:veth-evpn-h2` |

## Prerequisites & Running the Lab

### Prerequisites

- Linux host with kernel VXLAN and bridge support
- Docker Engine with Docker Compose v2 (`docker compose`)
- `ip` (iproute2), `nsenter` (util-linux), and either root or passwordless `sudo` (`sudo -n`) so `scripts/setup-fabric.sh` and `scripts/teardown-fabric.sh` can move `veth` pairs into container network namespaces and disable IPv6 link-local addresses on overlay interfaces via `nsenter`
- Optional: GNU `make` (all targets also have direct command equivalents below; `tests/run-tests.sh` falls back automatically if `make` is not installed)

### Commands

| Action | With `make` | Direct Equivalent (without `make`) |
| :--- | :--- | :--- |
| Bring up fabric | `make up` | `docker compose up -d && ./scripts/setup-fabric.sh` |
| Run full 7-check test suite | `make test` | `./tests/run-tests.sh` |
| Show container & BGP summary | `make status` | `docker compose ps` + `vtysh -c "show bgp l2vpn evpn summary"` |
| Dump full control/data-plane evidence | `make evidence` | Run the `vtysh`, `bridge fdb`, and `ip -s link` commands in `Makefile` |
| Tear down fabric | `make down` | `./scripts/teardown-fabric.sh` |
| Tear down & remove artifacts | `make clean` | `./scripts/teardown-fabric.sh && rm -rf tests/output evidence` |

`scripts/setup-fabric.sh` is idempotent and waits for both BGP L2VPN EVPN sessions to reach `Established` and prime local ARP/type-2 learning before returning.

## Test Evidence Explained

Running `make test` (or `./tests/run-tests.sh`) executes 7 automated checks, including a full clean teardown and rebuild cycle:

```text
=== FRR EVPN/VXLAN Fabric Lab Automated Verification ===
[PASS] Check 1: BGP L2VPN EVPN sessions Established on evpn-leaf1 (AS 65101 <-> 65102) and evpn-leaf2 (AS 65102 <-> 65101)
[PASS] Check 2: VNI 10010 active on vxlan10010 with remote VTEP learned on both leaves
[PASS] Check 3: EVPN route tables contain type-3 inclusive-multicast, remote type-2 MAC/IP, and default-gw routes on both leaves
[PASS] Check 4: Cross-fabric pings succeeded with 0% packet loss (evpn-host1 <-> evpn-host2)
[PASS] Check 5: Both hosts ping anycast gateway 10.10.10.1 with 0% loss, 0 duplicates, and resolve MAC 00:00:5e:00:01:01
[PASS] Check 6: Underlay VXLAN FDB maps remote host MACs + BUM 00:00:00:00:00:00 to remote VTEPs and vxlan10010 counters incremented (leaf1 RX:32->35 TX:30->33, leaf2 RX:30->33 TX:32->35)
[info] Check 7: Running clean teardown -> verify zero leftovers -> clean bring-up -> re-verify...
[PASS] Check 7: Clean down -> zero leftover veth-evpn-* links -> clean up -> EVPN routes, cross-fabric pings, and anycast gateway all verified (0 published ports)
=== Summary: 7 passed, 0 failed ===
```

Below is what each inspection command proves, anchored to observed outputs after a clean rebuild.

### 1. BGP L2VPN EVPN Peering (`show bgp l2vpn evpn summary`)

Proves that direct eBGP L2VPN EVPN sessions between AS `65101` (`10.255.0.11`) and AS `65102` (`10.255.0.12`) are `Established` and actively exchanging EVPN NLRIs (each peer receives 3 remote prefixes and advertises 7 paths total across its table).

```text
# docker exec evpn-leaf1 vtysh -c "show bgp l2vpn evpn summary"
BGP router identifier 10.255.0.11, local AS number 65101 VRF default vrf-id 0
BGP table version 0
RIB entries 3, using 384 bytes of memory
Peers 1, using 17 KiB of memory

Neighbor                V         AS   MsgRcvd   MsgSent   TblVer  InQ OutQ  Up/Down State/PfxRcd   PfxSnt Desc
evpn-leaf2(10.255.0.12) 4      65102        16        16        4    0    0 00:00:19            3        7 evpn-leaf2

Total number of neighbors 1
```

`evpn-leaf2` reports the symmetric session to `evpn-leaf1(10.255.0.11)` in AS `65101` with `State/PfxRcd` = `3` and `PfxSnt` = `7`.

### 2. EVPN Route Table (`show bgp l2vpn evpn route`)

Proves RFC 7432 / RFC 8365 EVPN control-plane learning across VXLAN encapsulation (`ET:8`, per RFC 8365):

- **Type-2 MAC/IP Advertisement routes (`[2]:...`)**:
  - Local and remote host MAC-only and MAC+IP bindings: `02:42:0a:0a:0a:11` / `10.10.10.11` with next hop `10.255.0.11` (RD `10.255.0.11:2`, `RT:65101:10010`) and `02:42:0a:0a:0a:12` / `10.10.10.12` with next hop `10.255.0.12` (RD `10.255.0.12:2`, `RT:65102:10010`).
  - The distributed anycast gateway binding `[2]:[0]:[48]:[00:00:5e:00:01:01]:[32]:[10.10.10.1]` tagged with the `Default Gateway` extended community.
- **Type-3 Inclusive Multicast Ethernet Tag routes (`[3]:...`)**:
  - `[3]:[0]:[32]:[10.255.0.11]` and `[3]:[0]:[32]:[10.255.0.12]`, advertising each VTEP's underlay IP for VNI `10010` ingress (head-end) replication of BUM traffic.

```text
# docker exec evpn-leaf1 vtysh -c "show bgp l2vpn evpn route"
BGP table version is 4, local router ID is 10.255.0.11
...
Route Distinguisher: 10.255.0.11:2
 *>  [2]:[0]:[48]:[00:00:5e:00:01:01]:[32]:[10.10.10.1]
                    10.255.0.11(evpn-leaf1)
                                                       32768 i
                    ET:8 RT:65101:10010 Default Gateway
 *>  [2]:[0]:[48]:[02:42:0a:0a:0a:11]
                    10.255.0.11(evpn-leaf1)
                                                       32768 i
                    ET:8 RT:65101:10010
 *>  [2]:[0]:[48]:[02:42:0a:0a:0a:11]:[32]:[10.10.10.11]
                    10.255.0.11(evpn-leaf1)
                                                       32768 i
                    ET:8 RT:65101:10010
 *>  [3]:[0]:[32]:[10.255.0.11]
                    10.255.0.11(evpn-leaf1)
                                                       32768 i
                    ET:8 RT:65101:10010
Route Distinguisher: 10.255.0.12:2
 *>  [2]:[0]:[48]:[02:42:0a:0a:0a:12]
                    10.255.0.12(evpn-leaf2)
                                                           0 65102 i
                    RT:65102:10010 ET:8
 *>  [2]:[0]:[48]:[02:42:0a:0a:0a:12]:[32]:[10.10.10.12]
                    10.255.0.12(evpn-leaf2)
                                                           0 65102 i
                    RT:65102:10010 ET:8
 *>  [3]:[0]:[32]:[10.255.0.12]
                    10.255.0.12(evpn-leaf2)
                                                           0 65102 i
                    RT:65102:10010 ET:8

Displayed 7 prefixes (7 paths)
```

`evpn-leaf2` displays the symmetric 7 prefixes (7 paths), learning `02:42:0a:0a:0a:11` / `10.10.10.11` and type-3 VTEP `10.255.0.11` from AS `65101`.

### 3. Active VXLAN VNI State (`show evpn vni`)

Proves that FRR's `zebra` daemon recognizes the RFC 7348 Layer-2 VNI `10010` on `vxlan10010`, has populated 3 MAC entries and 3 ARP/neighbor entries, and tracks 1 remote VTEP peer (identical on both leaves):

```text
# docker exec evpn-leaf1 vtysh -c "show evpn vni"
VNI        Type VxLAN IF              # MACs   # ARPs   # Remote VTEPs  Tenant VRF
10010      L2   vxlan10010            3        3        1               default
```

### 4. Kernel VXLAN FDB & Encapsulation Counters (`bridge fdb` and `ip -s link`)

Because data-plane learning is disabled on `vxlan10010`, `bridge fdb show dev vxlan10010` proves FRR programmed the Linux kernel forwarding database directly from BGP EVPN (`extern_learn`):

- Remote host MAC points to the remote VTEP underlay IP (`02:42:0a:0a:0a:12 dst 10.255.0.12` on `evpn-leaf1`; `02:42:0a:0a:0a:11 dst 10.255.0.11` on `evpn-leaf2`).
- The all-zeros BUM entry (`00:00:00:00:00:00`) points to the remote VTEP IP for head-end replication derived from the type-3 route.

```text
# docker exec evpn-leaf1 bridge fdb show dev vxlan10010
02:42:0a:0a:0a:12 vlan 1 extern_learn master br10010
02:42:0a:0a:0a:12 extern_learn master br10010
fe:c6:17:d8:0c:95 vlan 1 master br10010 permanent
fe:c6:17:d8:0c:95 master br10010 permanent
02:42:0a:0a:0a:12 dst 10.255.0.12 self extern_learn
00:00:00:00:00:00 dst 10.255.0.12 self permanent
```

`ip -s link show vxlan10010` proves traffic actually traverses the VXLAN tunnel over the underlay rather than bypassing it:

```text
# docker exec evpn-leaf1 ip -s link show vxlan10010
4: vxlan10010: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 1500 qdisc noqueue master br10010 state UNKNOWN mode DEFAULT group default qlen 1000
    link/ether fe:c6:17:d8:0c:95 brd ff:ff:ff:ff:ff:ff
    RX:  bytes packets errors dropped  missed   mcast
          1384      22      0       0       0       0
    TX:  bytes packets errors dropped carrier collsns
          1280      20      0       2       0       0
```

On `evpn-leaf2`, the matching counters show `RX: 20 packets (1280 bytes)` and `TX: 22 packets (1384 bytes)`. In automated Check 6, sending 3 cross-fabric ICMP echo requests incremented both leaves by 3 packets in each direction (`leaf1 RX:32->35 TX:30->33`, `leaf2 RX:30->33 TX:32->35`).

### 5. End-to-End Host & Anycast Gateway Reachability

Proves Layer-2 forwarding across VXLAN VNI `10010` and local-leaf anycast gateway resolution with zero loss and zero duplicate replies:

- `evpn-host1` -> `10.10.10.12`: `4 packets transmitted, 4 packets received, 0% packet loss` (avg `0.110 ms`)
- `evpn-host2` -> `10.10.10.11`: `4 packets transmitted, 4 packets received, 0% packet loss` (avg `0.129 ms`)
- `evpn-host1` -> `10.10.10.1` (anycast gateway): `4 packets transmitted, 4 packets received, 0% packet loss` (avg `0.077 ms`)
- `evpn-host2` -> `10.10.10.1` (anycast gateway): `4 packets transmitted, 4 packets received, 0% packet loss` (avg `0.076 ms`)

Both hosts resolve `10.10.10.1` to the shared anycast MAC `00:00:5e:00:01:01` and each other's overlay MACs:

```text
# docker exec evpn-host1 ip neigh show
10.10.10.12 dev eth0 lladdr 02:42:0a:0a:0a:12 ref 1 used 0/0/0 probes 4 REACHABLE
10.10.10.1 dev eth0 lladdr 00:00:5e:00:01:01 ref 1 used 0/0/0 probes 1 REACHABLE

# docker exec evpn-host2 ip neigh show
10.10.10.1 dev eth0 lladdr 00:00:5e:00:01:01 ref 1 used 0/0/0 probes 4 REACHABLE
10.10.10.11 dev eth0 lladdr 02:42:0a:0a:0a:11 ref 1 used 0/0/0 probes 1 REACHABLE
```

## Honest Limits

- **Kernel VXLAN in container namespaces, not hardware VTEPs**: This lab uses the Linux kernel VXLAN and bridge dataplane inside container network namespaces to stand in for hardware VTEPs. There is no switch ASIC forwarding, no physical spine tier, and throughput/latency numbers are not representative of production data-center fabrics.
- **Direct leaf-to-leaf BGP (no route reflector)**: `evpn-leaf1` and `evpn-leaf2` peer directly over the `evpn-underlay` bridge via eBGP without a spine or BGP route reflector.
- **Linux bridging anycast gateway, not a vendor SVI**: The shared anycast gateway is implemented with FRR and Linux bridging (`br10010` + `macvlan` `br10010-v0` + local FDB pin for `00:00:5e:00:01:01`), not a vendor-specific SVI/IRB hardware implementation.

## Safety & Fixtures Note

- **Private lab addressing only**: Underlay (`10.255.0.0/24`) and overlay (`10.10.10.0/24`) use RFC 1918 private addresses, locally administered host/bridge MACs, and the standard RFC 5798 virtual router MAC (`00:00:5e:00:01:01`) for the anycast gateway.
- **No credentials required**: Router inspection runs locally through `docker exec evpn-leaf1 vtysh -c ...` with no external authentication secrets or default passwords.
- **Zero published host ports & scoped capabilities**: `docker-compose.yml` publishes zero host ports (verified empty in `docker ps` and enforced by Check 7), and leaf containers request only `NET_ADMIN`, `NET_RAW`, and `SYS_ADMIN` (never `privileged: true`).
- **Coexistence-safe teardown**: All resources are prefixed with `evpn-` or `veth-evpn-`, and `scripts/teardown-fabric.sh` removes only this Compose project and any leftover `veth-evpn-*` links without touching unrelated containers or Docker networks.
