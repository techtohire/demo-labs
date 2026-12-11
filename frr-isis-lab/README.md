# FRR IS-IS Multi-Level Routing Fabric Lab

A self-contained, four-router [FRRouting](https://frrouting.org/) (`frrouting/frr:v8.4.1`) IS-IS lab running on Docker. It demonstrates a multi-level (Level-1 and Level-2) IS-IS routing fabric with two disjoint paths, automated adjacency and Link-State PDU (LSP) verification, remote link-failure reconvergence via LSP flooding and SPF recalculation, and clean cold-start reproducibility.

## What This Lab Proves

1. **Multi-level IS-IS adjacencies**: Four routers form stable point-to-point IS-IS adjacencies across a Level-2 backbone (Area `0000`) and a Level-1-2 edge area (Area `0001`).
2. **LSDB synchronization**: Every Level-2 router converges on a complete Level-2 Link-State Database containing LSPs for all four routers (`r1`–`r4`), while Area `0001` routers (`r3`, `r4`) maintain a synchronized Level-1 LSDB for their area.
3. **Loopback route exchange and reachability**: Every router advertises a passive `/32` loopback (`isis metric 0`, `isis passive`) into IS-IS and learns all peer `/32` loopbacks without static routes, achieving end-to-end IPv4 reachability between the farthest loopbacks (`r3` `10.255.0.3/32` and `r2` `10.255.0.2/32`).
4. **Deterministic metric-based path selection**: Wide metrics (`metric-style wide`) direct traffic from `r3` to `r2` across the lower-metric primary path `r3 -> r1 -> r2` (total metric `20`, next-hop `10.10.13.11`) while keeping `r3 -> r4 -> r2` (total metric `30`, next-hop `10.10.34.14`) as a disjoint backup path.
5. **Remote failure reconvergence and restore**: Taking down the remote backbone link `link_r1_r2` (`10.10.12.0/28`) on `r1:eth0` and `r2:eth0` forces `r3`—which experiences no local interface failure—to learn of the outage through IS-IS LSP flooding, rerun SPF, fail over to `10.10.34.14` (`r4`), and revert cleanly to `10.10.13.11` (`r1`) once `link_r1_r2` is restored.
6. **Reproducibility from scratch**: A full teardown (`make clean`) and rebuild (`make up`) reproduces adjacencies, LSDB state, routes, and loopback reachability cleanly.

## Topology

```text
                       Area 0000 (Level-2-only Backbone)
     +-------------------------+               +-------------------------+
     |           r1            |  link_r1_r2   |           r2            |
     |  Level-2-only           | 10.10.12.0/28 |  Level-2-only           |
     |  lo: 10.255.0.1/32      |.11---------12.|  lo: 10.255.0.2/32      |
     |  NET: 49.0000...0001.00 |eth0       eth0|  NET: 49.0000...0002.00 |
     |                         | L2, metric 10 |                         |
     +------------+------------+               +------------+------------+
             eth1 | .11                                eth1 | .12
     link_r1_r3   | 10.10.13.0/28              link_r2_r4   | 10.10.24.0/28
     L2, metric 10|                            L2, metric 20|
             eth0 | .13                                eth0 | .14
     +------------+------------+               +------------+------------+
     |           r3            |  link_r3_r4   |           r4            |
     |  Level-1-2              | 10.10.34.0/28 |  Level-1-2              |
     |  lo: 10.255.0.3/32      |.13---------14.|  lo: 10.255.0.4/32      |
     |  NET: 49.0001...0003.00 |eth1       eth1|  NET: 49.0001...0004.00 |
     |                         |L1/L2, met 10  |                         |
     +-------------------------+               +-------------------------+
                        Area 0001 (Level-1-2 Edge Area)
```

### Disjoint Paths (`r3` `10.255.0.3/32` -> `r2` `10.255.0.2/32`)

- **Primary path**: `r3 -> r1 -> r2` (total metric `10 + 10 = 20`, next-hop on `r3`: `10.10.13.11` via `eth0`)
- **Backup path**: `r3 -> r4 -> r2` (total metric `10 + 20 = 30`, next-hop on `r3`: `10.10.34.14` via `eth1`)

## Addressing Plan

### NET Addressing Plan (IS-IS Domain `LAB`)

Every router uses a private ISO Network Entity Title (NET) with AFI `49`, a 2-byte Area ID, a unique 6-byte System ID, and NSEL `00`. Loopbacks (`lo`) are advertised into IS-IS with `isis passive` and `isis metric 0`.

| Router | IS-IS Level | AFI | Area ID | System ID | NSEL | Full NET Address | Loopback (`lo`) |
| ------ | ----------- | --- | ------- | --------- | ---- | ---------------- | --------------- |
| `r1` | `level-2-only` | `49` | `0000` | `0000.0000.0001` | `00` | `49.0000.0000.0000.0001.00` | `10.255.0.1/32` |
| `r2` | `level-2-only` | `49` | `0000` | `0000.0000.0002` | `00` | `49.0000.0000.0000.0002.00` | `10.255.0.2/32` |
| `r3` | `level-1-2` | `49` | `0001` | `0000.0000.0003` | `00` | `49.0001.0000.0000.0003.00` | `10.255.0.3/32` |
| `r4` | `level-1-2` | `49` | `0001` | `0000.0000.0004` | `00` | `49.0001.0000.0000.0004.00` | `10.255.0.4/32` |

### Link Addressing and Metrics

All inter-router links run over dedicated internal RFC 1918 Docker bridges with `isis network point-to-point`, `metric-style wide`, and default FRR IS-IS timers. Compose assigns deterministic `eth0`/`eth1` interface names (with network priorities `200`/`100`) and waits for both interfaces before starting FRR.

| Link Network | Subnet | Endpoint A | Endpoint B | Circuit Type | Wide Metric | Network Type |
| ------------ | ------ | ---------- | ---------- | ------------ | ----------- | ------------ |
| `link_r1_r2` | `10.10.12.0/28` | `r1:eth0` (`10.10.12.11`) | `r2:eth0` (`10.10.12.12`) | `level-2-only` | `10` | `point-to-point` |
| `link_r1_r3` | `10.10.13.0/28` | `r1:eth1` (`10.10.13.11`) | `r3:eth0` (`10.10.13.13`) | `level-2-only` | `10` | `point-to-point` |
| `link_r2_r4` | `10.10.24.0/28` | `r2:eth1` (`10.10.24.12`) | `r4:eth0` (`10.10.24.14`) | `level-2-only` | `20` | `point-to-point` |
| `link_r3_r4` | `10.10.34.0/28` | `r3:eth1` (`10.10.34.13`) | `r4:eth1` (`10.10.34.14`) | `level-1-2` | `10` | `point-to-point` |

## Level-1 and Level-2 Design

- **Level-2-only backbone (`r1`, `r2` in Area `0000`)**: `r1` and `r2` are configured with `is-type level-2-only`. They maintain only a Level-2 LSDB and provide backbone transit across the ring.
- **Level-1-2 routers (`r3`, `r4` in Area `0001`)**: `r3` and `r4` are configured with `is-type level-1-2`. Because they share Area `0001`, they build a Level-1 LSDB for intra-area routing while also participating in the Level-2 backbone.
- **Cross-area links (`link_r1_r3`, `link_r2_r4`)**: Because Area `0000` and Area `0001` have different Area IDs, Level-1 adjacencies cannot form across them; both links are configured as `level-2-only`.
- **Why `link_r3_r4` runs `level-1-2`**:
  1. **Intra-area Level-1 routing**: Running Level-1 on `link_r3_r4` forms a Level-1 adjacency between `r3` and `r4` (shown by FRR as combined `L=3`, i.e., L1+L2, on the point-to-point link) and populates their Level-1 LSDB with Area `0001` LSPs (`r3.00-00` and `r4.00-00`) and `/32` loopback routes (`metric 10`).
  2. **Contiguous Level-2 backbone without route leaking**: Running Level-2 on `link_r3_r4` keeps all four routers connected in a single Level-2 ring (`r1–r2–r4–r3–r1`). Every router learns specific `/32` loopbacks for all other routers directly via IS-IS without needing L2-to-L1 route leaking or relying on default-route injection, and the Level-2 backbone remains contiguous via `r1 <-> r3 <-> r4 <-> r2` when `link_r1_r2` goes down.

## Container Isolation and Credentials Note

- **Image**: Pinned official image `frrouting/frr:v8.4.1`.
- **Network isolation**: All Docker bridge networks are marked `internal: true` using RFC 1918 address space (`10.10.x.0/28` and `10.255.0.x/32`). There are **zero published host ports** (`ports:` is omitted everywhere in `docker-compose.yml`).
- **Least privilege**: No container uses `privileged: true`. Each router receives only the Linux capabilities required for routing and netlink/interface management (`NET_ADMIN`, `NET_RAW`, `SYS_ADMIN`) along with `net.ipv4.ip_forward=1`.
- **No credentials**: There are **no passwords, secrets, or authentication credentials** in any configuration file in this lab (`routers/r1..r4/`, `docker-compose.yml`, `Makefile`, or `tests/`).

## How to Run

### Prerequisites

- Docker Engine with Docker Compose v2 (`docker compose`)
- `bash` (and `make` to invoke the `Makefile` targets directly; if `make` is not installed, `tests/run-tests.sh` automatically falls back to the equivalent `docker compose` commands)

### Commands

```bash
# Start all 4 FRR routers and internal bridge networks
make up

# Inspect container status, interface mappings, IS-IS neighbors, and IS-IS routes
make status

# Run the full automated verification suite (Checks 1 through 7)
make test

# Stop the containers
make down

# Stop containers and remove lab networks/volumes for a clean slate
make clean
```

*(Without `make`, run `docker compose up -d`, `./tests/run-tests.sh`, and `docker compose down --remove-orphans --volumes`.)*

### Saved Transcript

A full passing execution of the test suite (`ALL CHECKS PASSED (10 passed, 0 failed)`) is saved in [`tests/transcript.txt`](tests/transcript.txt).

### Useful Manual Inspection Commands

```bash
docker exec r1 vtysh -c "show isis neighbor"
docker exec r1 vtysh -c "show isis database"
docker exec r3 vtysh -c "show isis database"
docker exec r3 vtysh -c "show ip route isis"
docker exec r3 vtysh -c "show isis route"
```

## Expected Results (Checks 1 through 7)

`make test` invokes `tests/run-tests.sh`, which enforces hard assertions and exits nonzero if any check fails. Observed results from the saved run in [`tests/transcript.txt`](tests/transcript.txt):

| Check | Name | What Is Verified | Expected & Observed Outcome |
| ----- | ---- | ---------------- | --------------------------- |
| **1** | Adjacencies | Runtime `eth0`/`eth1` subnet mapping + `show isis neighbor` on `r1`–`r4` | All expected adjacencies are `Up`: `r1` (`r2` on `eth0` L2, `r3` on `eth1` L2), `r2` (`r1` on `eth0` L2, `r4` on `eth1` L2), `r3` (`r1` on `eth0` L2, `r4` on `eth1` L1+L2/`L=3`), and `r4` (`r2` on `eth0` L2, `r3` on `eth1` L1+L2/`L=3`). |
| **2** | Link-State Database | `show isis database` on `r1` (L2) and `r3` (L1/L2) | Backbone router `r1` holds 4 Level-2 LSPs (`r1.00-00`, `r2.00-00`, `r3.00-00`, `r4.00-00`). Router `r3` holds 2 Level-1 LSPs (`r3.00-00`, `r4.00-00`, `ATT=1`) and all 4 Level-2 LSPs. |
| **3** | Route Exchange & Reachability | `show ip route isis` / `show isis route` on all 4 routers + loopback ping | Every router installs selected IS-IS (`I>*`) `/32` routes for the other 3 loopbacks (`r3`/`r4` carry each other in L1 with metric `10` and backbone loopbacks in L2). Farthest loopback ping succeeds both ways with 0% loss (`r3` -> `r2`: 3/3, `0.209 ms` avg; `r2` -> `r3`: 3/3, `0.165 ms` avg). |
| **4** | Baseline Path Evidence | `show ip route 10.255.0.2/32`, kernel FIB, and `traceroute` on `r3` | Active next-hop is `10.10.13.11` (`r1`, `eth0`), metric `20`; traceroute confirms 2 hops (`10.10.13.11` -> `10.255.0.2`, path `r3 -> r1 -> r2`). |
| **5** | Remote Link-Down Reconvergence | Dynamically resolve `link_r1_r2` (`r1:eth0`, `r2:eth0`) and set both links `down` | `r1`–`r2` adjacency drops; via LSP flooding and SPF (no local link-down on `r3`), `r3` switches `10.255.0.2/32` to next-hop `10.10.34.14` (`r4`, `eth1`, metric `30`), traceroute confirms `10.10.34.14` -> `10.255.0.2` (`r3 -> r4 -> r2`), and ping succeeds 3/3 (`0.136 ms` avg). **Observed reconvergence time: `2.984s`** (within the 30-second bound). |
| **6** | Link Restore | Set `r1:eth0` and `r2:eth0` back `up` | `r1`–`r2` Level-2 adjacency returns to `Up`, `r3` reverts `10.255.0.2/32` to `10.10.13.11` (`r1`, `eth0`, metric `20`), traceroute returns to `10.10.13.11` -> `10.255.0.2`, and ping succeeds 3/3 (`0.183 ms` avg). **Observed restore time: `26.404s`** (dominated by FRR's default 30-second `lsp-gen-interval` after the prior link-down LSP origination). |
| **7** | Clean Teardown & Reproducibility | Clean teardown (`clean`), fresh startup (`up`), and re-run of Checks 1–3 | Fresh fabric converged in `35s` and reproduced all adjacency, LSDB, route, and ping assertions cleanly (`r3` -> `r2`: 3/3, `0.163 ms` avg; `r2` -> `r3`: 3/3, `0.172 ms` avg). |

## Honest Limits

1. **Not a production IS-IS design**: Four containers running on a single host cannot substitute for production IS-IS engineering. This lab uses FRR's default IS-IS timers (for example, the default 30-second LSP regeneration throttle seen during restore) and leaves out production features such as overload-bit maintenance procedures, LSP flooding and pacing tuning, BFD, cryptographic authentication, and L2-to-L1 route-leaking policies.
2. **Lab timings, not hardware forwarding**: Measured reconvergence (`2.984s`) and restore (`26.404s`) times reflect default software timers and Linux kernel container networking on a single host, not carrier-grade router ASICs, line-card link-down signaling, or fast-reroute mechanisms (such as LFA or TI-LFA).
3. **Docker bridges, not real broadcast media (DIS out of scope)**: Although Docker networks are Linux bridges under the hood, every inter-router interface is explicitly configured as `isis network point-to-point`. Designated Intermediate System (DIS) election and pseudonode LSP behavior on multi-access broadcast LAN segments are intentionally out of scope.
