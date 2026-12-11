# FRR OSPFv3 Multi-Area Stub Lab

A self-contained, four-router [FRRouting](https://frrouting.org/) (`ospf6d`) OSPFv3 lab running natively over IPv6 in Docker Compose. It demonstrates multi-area OSPFv3 operation across Backbone Area `0.0.0.0` and Totally Stubby Area `0.0.0.1`, proving full adjacency formation, cross-area loopback routing, non-vacuous stub-area LSA filtering, live running-config consistency, and clean teardown reproducibility.

## What This Lab Proves

1. **Multi-area OSPFv3 adjacencies (`Full`)**: Four routers (`r1`–`r4`) form exact expected point-to-point OSPFv3 adjacencies across Backbone Area `0.0.0.0` and Stub Area `0.0.0.1`.
2. **Link-State Database (LSDB) accuracy**: Backbone router `r1` holds Area `0.0.0.0` Router LSAs (`Rtr`), Type-3 Inter-Area Prefix LSAs (`IAP`) originated by ABR `r2` for stub-area prefixes, and a real Type-5 AS-External LSA (`ASE`) for `2001:db8:ee::/48` originated by `r1`.
3. **End-to-end IPv6 route exchange**: Backbone routers learn all four `/128` loopbacks; stub routers learn intra-area `/128` loopbacks plus the ABR-originated default route (`::/0`), and loopback-sourced `ping6` succeeds bidirectionally across the entire four-router chain (`r1` <-> `r4`).
4. **Non-vacuous stub-area filtering (centerpiece)**: Because `r1` genuinely injects `2001:db8:ee::/48` as an AS-External route and `r2` configures `area 0.0.0.1 stub no-summary`, stub-internal routers `r3` and `r4` prove they receive:
   - **Zero** Type-5 AS-External LSAs (`2001:db8:ee::/48` is completely absent).
   - **Exactly one** Type-3 Inter-Area Prefix LSA: `::/0` originated by ABR `192.0.2.2` (backbone prefixes `2001:db8:0:1::1/128` and `2001:db8:0:2::1/128` are absent).
   - **Full reachability preserved**: `::/0` is installed in the RIB via `ospf6` with a link-local next hop toward `r2`, and `r1` reaches both `r3` and `r4` loopbacks with 0% packet loss.
5. **Live configuration consistency & clean reproducibility**: `vtysh -c "show running-config"` verifies area stub flags on live daemons, and `make clean && make up` rebuilds the topology deterministically and re-passes core proofs.

## Topology

```text
+-----------------------------------------------+     +-----------------------------------------------+
|              Backbone Area 0.0.0.0            |     |      Totally Stubby Area 0.0.0.1              |
|                                               |     |   (r2: stub no-summary | r3, r4: stub)        |
|                                               |     |                                               |
|  +-----------------+       +-----------------+------+-----------------+       +-----------------+   |
|  |       r1        |       |       r2        |  ABR |       r3        |       |       r4        |   |
|  |  frr-ospfv3-r1  |       |  frr-ospfv3-r2  |      |  frr-ospfv3-r3  |       |  frr-ospfv3-r4  |   |
|  |  RID 192.0.2.1  |       |  RID 192.0.2.2  |      |  RID 192.0.2.3  |       |  RID 192.0.2.4  |   |
|  |  lo: ...:1::1   |       |  lo: ...:2::1   |      |  lo: ...:3::1   |       |  lo: ...:4::1   |   |
|  |                 |       |                 |      |                 |       |                 |   |
|  | ext (static):   | eth0  | eth0       eth1 |      | eth0       eth1 | eth0  |                 |   |
|  | 2001:db8:ee::/48+-------+                 +------+                 +-------+                 |   |
|  | (blackhole,ASE) |net_12 |                 |net_23|                 |net_34 |                 |   |
|  +-----------------+::1 ::2+-----------------+::1::2+-----------------+::1 ::2+-----------------+   |
|                  2001:db8:12::/64        2001:db8:23::/64        2001:db8:34::/64                   |
+-----------------------------------------------+     +-----------------------------------------------+
```

## IPv6 Addressing Plan & Runtime Specification

All routed prefixes use the RFC 3849 IPv6 documentation range (`2001:db8::/32`). Router IDs use the RFC 5737 TEST-NET-1 block (`192.0.2.0/24`); **router IDs are 32-bit OSPFv3 identifiers only and are not configured or routed as IPv4 addresses**.

### Routers & Interfaces

| Router | Container Name | Role | Router ID (ID only) | Interface | Network | IPv6 Address | OSPFv3 Area | Network Type |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `r1` | `frr-ospfv3-r1` | Backbone / ASBR | `192.0.2.1` | `lo` | — | `2001:db8:0:1::1/128` | `0.0.0.0` | Loopback |
| `r1` | `frr-ospfv3-r1` | Backbone / ASBR | `192.0.2.1` | `eth0` | `net_12` | `2001:db8:12::1/64` | `0.0.0.0` | `point-to-point` |
| `r2` | `frr-ospfv3-r2` | ABR (`0.0.0.0` <-> `0.0.0.1`) | `192.0.2.2` | `lo` | — | `2001:db8:0:2::1/128` | `0.0.0.0` | Loopback |
| `r2` | `frr-ospfv3-r2` | ABR (`0.0.0.0` <-> `0.0.0.1`) | `192.0.2.2` | `eth0` | `net_12` | `2001:db8:12::2/64` | `0.0.0.0` | `point-to-point` |
| `r2` | `frr-ospfv3-r2` | ABR (`0.0.0.0` <-> `0.0.0.1`) | `192.0.2.2` | `eth1` | `net_23` | `2001:db8:23::1/64` | `0.0.0.1` | `point-to-point` |
| `r3` | `frr-ospfv3-r3` | Stub-internal | `192.0.2.3` | `lo` | — | `2001:db8:0:3::1/128` | `0.0.0.1` | Loopback |
| `r3` | `frr-ospfv3-r3` | Stub-internal | `192.0.2.3` | `eth0` | `net_23` | `2001:db8:23::2/64` | `0.0.0.1` | `point-to-point` |
| `r3` | `frr-ospfv3-r3` | Stub-internal | `192.0.2.3` | `eth1` | `net_34` | `2001:db8:34::1/64` | `0.0.0.1` | `point-to-point` |
| `r4` | `frr-ospfv3-r4` | Stub-internal | `192.0.2.4` | `lo` | — | `2001:db8:0:4::1/128` | `0.0.0.1` | Loopback |
| `r4` | `frr-ospfv3-r4` | Stub-internal | `192.0.2.4` | `eth0` | `net_34` | `2001:db8:34::2/64` | `0.0.0.1` | `point-to-point` |

### Redistributed External Prefix

| Originating Router | Static Route | OSPFv3 Redistribution | Resulting LSA |
| --- | --- | --- | --- |
| `r1` (`192.0.2.1`) | `ipv6 route 2001:db8:ee::/48 blackhole` | `redistribute static` under `router ospf6` | Type-5 AS-External (`ASE`, metric 20, Type E2) |

### Container & Network Hardening

- **Pinned FRR image**: `frrouting/frr:v8.4.1` (`FRRouting 8.4.1_git`), with only `ospf6d=yes` enabled in `config/r*/daemons` (alongside FRR core `zebra` and `staticd`).
- **Zero published host ports**: No `ports:` entries exist anywhere in `docker-compose.yml`.
- **Non-privileged containers**: `privileged: true` is never used; containers run with minimal capabilities (`NET_ADMIN`, `NET_RAW`, `SYS_ADMIN`, where `SYS_ADMIN` is required by FRR's `privs_init`) and read-only config mounts (`:ro`).
- **IPv6-only internal bridges**: `net_12`, `net_23`, and `net_34` use `driver: bridge`, `internal: true`, `enable_ipv4: false`, `enable_ipv6: true`, and IPAM gateways at `::fe` so Docker does not inject an external default route that would shadow the OSPFv3-learned `::/0`.
- **IPv6 forwarding sysctls**: Each container sets `net.ipv6.conf.all.disable_ipv6=0`, `net.ipv6.conf.all.forwarding=1`, and `net.ipv6.conf.default.forwarding=1`.
- **Deterministic interface mapping**: Multi-homed routers (`r2`, `r3`) pin `interface_name: eth0` (`priority: 200`) and `interface_name: eth1` (`priority: 100`) in `docker-compose.yml` so interface-to-area bindings remain identical across `make clean && make up`.

## Area Design

- **Backbone Area (`0.0.0.0`)**: Contains `r1` (pure backbone router and ASBR) and the backbone side of `r2` (`lo` and `eth0`). Neither router configures `area 0.0.0.0 stub`. Area `0.0.0.0` carries Router LSAs (`Rtr`), Intra-Area Prefix LSAs (`INP`), Inter-Area Prefix LSAs (`IAP`) advertised from Area `0.0.0.1` by `r2`, and the AS-External LSA (`ASE`) for `2001:db8:ee::/48` originated by `r1`.
- **Area Border Router (`r2`)**: Connects Area `0.0.0.0` (`eth0`, `lo`) to Area `0.0.0.1` (`eth1`). Configured with `area 0.0.0.1 stub no-summary`:
  - Toward Area `0.0.0.1`, `r2` suppresses all Type-5 AS-External LSAs and all non-default Type-3 Inter-Area Prefix LSAs, originating a single Inter-Area Prefix LSA for `::/0` (metric `1`).
  - Toward Area `0.0.0.0`, `r2` advertises Area `0.0.0.1` prefixes (`2001:db8:23::/64`, `2001:db8:34::/64`, `2001:db8:0:3::1/128`, `2001:db8:0:4::1/128`) as Type-3 Inter-Area Prefix LSAs so backbone routers have specific routes to stub destinations.
- **Stub-Internal Routers (`r3`, `r4`)**: All interfaces belong to Area `0.0.0.1`, configured with `area 0.0.0.1 stub`. Because all routers in Area `0.0.0.1` agree on the stub flag in Hello packets, adjacencies establish cleanly, while `r3` and `r4` keep compact LSDBs containing only intra-area topology/prefixes and the single `::/0` Inter-Area Prefix LSA from `192.0.2.2`.
- **Why use a stub / totally stubby area in OSPFv3**: Edge or branch areas that exit toward the backbone through one ABR (or symmetric ABRs) do not need full external or remote-area prefix tables. Replacing external and inter-area LSAs with a single `::/0` summary shrinks memory usage, reduces LSDB flooding churn when remote prefixes flap, and cuts SPF calculation work without sacrificing reachability.

## Credentials

There are **no credentials, authentication keys, or password-shaped values** anywhere in this lab (`docker-compose.yml`, `config/r{1..4}/*`, `Makefile`, or `tests/`). All administrative access is local via `docker exec ... vtysh`.

## How to Run

### Make Targets

```bash
make up      # Start all four FRR router containers in the background
make status  # Show container state and OSPFv3 neighbors on r1..r4
make test    # Run the full automated verification suite (./tests/run-tests.sh)
make down    # Stop and remove containers and networks
make clean   # Tear down containers, networks, orphans, and volumes
```

A complete, unedited passing test run (72/72 assertions) is saved in [`tests/transcript.txt`](tests/transcript.txt).

### Sample Inspection Commands

```bash
# Check OSPFv3 neighbors on every router
docker exec frr-ospfv3-r2 vtysh -c "show ipv6 ospf6 neighbor"

# Inspect backbone LSDB and AS-External LSA on r1
docker exec frr-ospfv3-r1 vtysh -c "show ipv6 ospf6 database"
docker exec frr-ospfv3-r1 vtysh -c "show ipv6 ospf6 database as-external detail"

# Verify stub-area isolation on r3 and r4
docker exec frr-ospfv3-r3 vtysh -c "show ipv6 ospf6 database as-external"
docker exec frr-ospfv3-r3 vtysh -c "show ipv6 ospf6 database inter-prefix detail"
docker exec frr-ospfv3-r4 vtysh -c "show ipv6 route ::/0"

# Inspect OSPFv3 routing tables and live running-config
docker exec frr-ospfv3-r1 vtysh -c "show ipv6 ospf6 route"
docker exec frr-ospfv3-r2 vtysh -c "show running-config"

# End-to-end loopback-to-loopback IPv6 ping across all four routers
docker exec frr-ospfv3-r1 ping6 -c 3 -I 2001:db8:0:1::1 2001:db8:0:4::1
docker exec frr-ospfv3-r4 ping6 -c 3 -I 2001:db8:0:4::1 2001:db8:0:1::1
```

## Expected Test Results

Running `make test` executes [`tests/run-tests.sh`](tests/run-tests.sh), which performs six check groups (72 assertions total in [`tests/transcript.txt`](tests/transcript.txt)) and exits non-zero if any assertion fails:

| Check | What Is Verified | Expected Passing Outcome |
| --- | --- | --- |
| **Check 1: Adjacencies** | `show ipv6 ospf6 neighbor` on `r1`–`r4` after bounded convergence wait | Exact neighbor counts and router IDs in `Full/PointToPoint` state: `r1` -> `[192.0.2.2]` (1), `r2` -> `[192.0.2.1, 192.0.2.3]` (2), `r3` -> `[192.0.2.2, 192.0.2.4]` (2), `r4` -> `[192.0.2.3]` (1). |
| **Check 2: Backbone LSDB (`r1`)** | `show ipv6 ospf6 database`, `inter-prefix`, and `as-external detail` on `r1` | Area `0.0.0.0` `Rtr` LSAs for `192.0.2.1` and `192.0.2.2`; `IAP` LSAs from ABR `192.0.2.2` for `2001:db8:0:3::1/128` and `2001:db8:0:4::1/128`; `ASE` LSA from `192.0.2.1` for `2001:db8:ee::/48`. |
| **Check 3: Route Exchange & `ping6`** | `show ipv6 ospf6 route` on all four routers + bidirectional loopback `ping6` | `r1` has `*N IA` (`r1`, `r2`) and `*N IE` (`r3`, `r4`) loopbacks; `r2` has `*N IA` for all four loopbacks (plus `*N E2 2001:db8:ee::/48`); `r3` and `r4` have `*N IA` (`r3`, `r4`) loopbacks and `*N IE ::/0`; `ping6` `2001:db8:0:1::1` <-> `2001:db8:0:4::1` returns 0% packet loss (`ttl=62`). |
| **Check 4: Stub-Area Proof (`r3`, `r4`)** | LSDB (`as-external`, `inter-prefix`, full DB), `show ipv6 ospf6 route`, `show ipv6 route ::/0`, and backbone-to-stub `ping6` | On both `r3` and `r4`: `ASE` count == `0` (`2001:db8:ee::/48` absent); exact `IAP` count == `1` (`AdvRouter == 192.0.2.2`, `Prefix == ::/0`); backbone loopbacks `2001:db8:0:1::1/128` and `2001:db8:0:2::1/128` absent from LSDB; `::/0` installed via `ospf6` (`*N IE` / RIB `Known via "ospf6", distance 110, ... best`, metric `11` on `r3`, `21` on `r4`) with `fe80::` next hop via `eth0`; `ping6` from `r1` loopback to `r3` (`ttl=63`) and `r4` (`ttl=62`) loopbacks succeeds with 0% loss. |
| **Check 5: Area Config Consistency** | Live `vtysh -c "show running-config"` on `r1`–`r4` | `r1` has no `area 0.0.0.0 stub`; `r2` has `area 0.0.0.1 stub no-summary` and no `area 0.0.0.0 stub`; `r3` and `r4` have `area 0.0.0.1 stub` and no `area 0.0.0.0 stub`. |
| **Check 6: Clean Teardown & Reproducibility** | `make clean` -> verify 0 containers -> `make up` -> convergence wait -> re-run Checks 1, 2, and 3 | Clean teardown and recreate succeed; OSPFv3 converges within the 90s bound (observed 37s in `tests/transcript.txt`); all re-run adjacency, LSDB, route, and `ping6` assertions pass. |

## Honest Limits

- **Not a production OSPFv3 design**: Four containers on a single host are a functional control-plane lab, not a production topology. There is no ABR redundancy (single ABR `r2`), no BFD fast failure detection, no flooding reduction, and all OSPFv3 timers remain at FRR defaults.
- **Point-to-point Docker bridges, not multi-access broadcast media**: All inter-router links run over Docker internal bridge networks using link-local (`fe80::`) next hops and explicit `ipv6 ospf6 network point-to-point` configuration. Designated Router (DR) / Backup Designated Router (BDR) election on multi-access broadcast segments is therefore out of scope by design.
- **RFC 5838 OSPFv3 IPv4 address family (exact observed result)**: Tested against the pinned `frrouting/frr:v8.4.1` image (and checked against `quay.io/frrouting/frr:10.4.0`) with:
  ```bash
  docker exec frr-ospfv3-r1 vtysh -c "configure terminal" -c "router ospf6" -c "address-family ipv4"
  ```
  Both builds returned:
  ```text
  % Unknown command: address-family ipv4
  ```
  FRR `ospf6d` does not implement the RFC 5838 IPv4 address family. Accordingly, no IPv4 address-family configuration is included in this lab, and the IPv6 address-family proofs stand on their own.
