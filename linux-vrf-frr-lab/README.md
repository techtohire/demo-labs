# Linux VRF + FRR Tenant Isolation Lab

A reproducible, self-contained five-container Docker lab that proves Layer 3 tenant isolation with deliberately overlapping RFC 5737 subnets (`198.51.100.0/24`) on a single **FRR 10.4.0** + **Linux kernel `l3mdev` VRF** router, plus one explicit, controlled inter-VRF route leak.

## What This Lab Proves

1. **Per-VRF routing isolation on a single router**: One router container (`vrf-router`) runs two Linux kernel `l3mdev` VRF instances — `vrf-red` (routing table `100`) and `vrf-blue` (routing table `200`) — managed by FRR 10.4.0 (`zebra` + `staticd` connected and static routing; no dynamic routing protocols).
2. **Deliberately overlapping tenant addressing**: Both `RED` and `BLUE` use `198.51.100.0/24`, and `vrf-router` holds the **identical gateway IP `198.51.100.1/24`** simultaneously on `eth-red` (in `vrf-red`) and `eth-blue` (in `vrf-blue`) without collision.
3. **Hard cross-tenant isolation**: `red-host` and `blue-host` cannot reach each other (`198.51.100.10` vs. `198.51.100.20`), and `red-host` cannot reach `blue-svc` (`192.0.2.20`). `vrf-red`'s routing table contains zero BLUE prefixes or BLUE interfaces.
4. **Controlled single-prefix route leak**: Exactly one RED service subnet (`203.0.113.0/24`) is leaked into `vrf-blue` via an FRR static inter-VRF route paired with a tightly scoped Linux return-path policy rule, allowing `blue-host` to reach `red-svc` (`203.0.113.10`) while preserving isolation everywhere else.
5. **Zero host port exposure & clean reproducibility**: All four Docker networks are `internal: true`, every container runs with `Privileged=false` and zero published host ports, and `make clean && make up` rebuilds and re-verifies the entire lab from scratch.

---

## Topology

```text
                       +---------------------------------------------------+
                       |                vrf-router                         |
                       |          (quay.io/frrouting/frr:10.4.0)           |
                       |          daemons: zebra, staticd (+ mgmtd)        |
                       |                                                   |
                       |  +---------------------+  +--------------------+  |
                       |  |   vrf-red (tbl 100) |  |  vrf-blue (tbl 200)|  |
                       |  |                     |  |                    |  |
                       |  | eth-red             |  | eth-blue           |  |
                       |  |   198.51.100.1/24   |  |   198.51.100.1/24  |  |
                       |  |                     |  |                    |  |
                       |  | eth-red-svc         |  | eth-blue-svc       |  |
                       |  |   203.0.113.1/24    |  |   192.0.2.1/24     |  |
                       |  +---+-------------+---+  +---+------------+---+  |
                       |      |             |          |            |      |
                       |      |     [1] FRR static leak in vrf-blue:       |
                       |      |         203.0.113.0/24 -> eth-red-svc      |
                       |      |         (nexthop-vrf vrf-red, onlink)      |
                       |      |     [2] Scoped return ip rule (pref 500):  |
                       |      |         iif eth-red-svc 203.0.113.0/24 ->  |
                       |      |         198.51.100.20/32 lookup 200        |
                       +------+-------------+----------+------------+------+
                              |             |          |            |
                 net-red      |  net-red-svc|  net-blue| net-blue-svc
              (internal br)   | (internal br) (internal br) (internal br)
             172.30.10.0/24*  | 172.30.11.0/24* 172.30.20.0/24* 172.30.21.0/24*
                              |             |          |            |
                              v             v          v            v
                      +---------------+ +---------------+ +----------------+ +---------------+
                      |   red-host    | |    red-svc    | |   blue-host    | |   blue-svc    |
                      |   (eth0)      | |    (eth0)     | |   (eth0)       | |   (eth0)      |
                      |198.51.100.10  | | 203.0.113.10  | | 198.51.100.20  | |  192.0.2.20   |
                      |gw .100.1      | | gw .113.1     | | gw .100.1      | |  gw .2.1      |
                      +---------------+ +---------------+ +----------------+ +---------------+

  * Throwaway Docker bridge bootstrap subnets — flushed by container entrypoints at startup.
```

### Why the Internal Docker Bridges Use Throwaway Bootstrap Subnets

Docker's bridge IPAM refuses to create two bridge networks with the same subnet (`198.51.100.0/24`), and Docker does not guarantee `eth0`–`eth3` interface ordering when attaching a container to four networks simultaneously.

To solve both deterministically:

1. `docker-compose.yml` defines four `internal: true` bridge networks with non-overlapping throwaway RFC 1918 bootstrap subnets (`172.30.10.0/24`, `172.30.11.0/24`, `172.30.20.0/24`, `172.30.21.0/24`) and static bootstrap IPv4 addresses.
2. On `vrf-router`, `router/entrypoint.sh` creates `vrf-red` (table `100`) and `vrf-blue` (table `200`), locates each interface by its known bootstrap IP (`172.30.10.2`, `172.30.11.2`, `172.30.20.2`, `172.30.21.2`), flushes that bootstrap IP, renames the interface (`eth-red`, `eth-red-svc`, `eth-blue`, `eth-blue-svc`), enslaves it to its VRF master, and assigns the real RFC 5737 tenant gateway CIDR.
3. On each host (`red-host`, `red-svc`, `blue-host`, `blue-svc`, built from `alpine:3.21` as `linux-vrf-frr-lab-host:alpine-3.21`), `host/entrypoint.sh` flushes the bootstrap IPv4 address from `eth0`, assigns `HOST_IP`, replaces the default route via `HOST_GW`, and sends an unsolicited gratuitous ARP (`arping -U`) so `vrf-router`'s neighbor cache refreshes immediately on restarts.

---

## Addressing Plan

### Tenant Addressing (Active Runtime — RFC 5737 Test Subnets)

| Tenant / VRF | Table ID | Container | Interface | Active IPv4 Address | Default Gateway | Role |
| --- | --- | --- | --- | --- | --- | --- |
| RED (`vrf-red`) | `100` | `vrf-router` | `eth-red` | `198.51.100.1/24` | — | RED tenant gateway **(deliberate overlap)** |
| RED (`vrf-red`) | `100` | `red-host` | `eth0` | `198.51.100.10/24` | `198.51.100.1` | RED workload host **(deliberate overlap)** |
| RED (`vrf-red`) | `100` | `vrf-router` | `eth-red-svc` | `203.0.113.1/24` | — | RED service gateway |
| RED (`vrf-red`) | `100` | `red-svc` | `eth0` | `203.0.113.10/24` | `203.0.113.1` | RED service **(leaked to `vrf-blue`)** |
| BLUE (`vrf-blue`) | `200` | `vrf-router` | `eth-blue` | `198.51.100.1/24` | — | BLUE tenant gateway **(identical to RED)** |
| BLUE (`vrf-blue`) | `200` | `blue-host` | `eth0` | `198.51.100.20/24` | `198.51.100.1` | BLUE workload host **(deliberate overlap)** |
| BLUE (`vrf-blue`) | `200` | `vrf-router` | `eth-blue-svc` | `192.0.2.1/24` | — | BLUE-only service gateway |
| BLUE (`vrf-blue`) | `200` | `blue-svc` | `eth0` | `192.0.2.20/24` | `192.0.2.1` | BLUE-only service **(never leaked)** |

### Throwaway Docker Bootstrap Bridge Fixtures (Flushed at Startup)

| Docker Bridge (`internal: true`) | Throwaway Bootstrap Subnet | Router Bootstrap IP | Host Bootstrap IP | Renamed Router NIC |
| --- | --- | --- | --- | --- |
| `net-red` | `172.30.10.0/24` | `172.30.10.2` | `172.30.10.10` (`red-host`) | `eth-red` |
| `net-red-svc` | `172.30.11.0/24` | `172.30.11.2` | `172.30.11.10` (`red-svc`) | `eth-red-svc` |
| `net-blue` | `172.30.20.0/24` | `172.30.20.2` | `172.30.20.20` (`blue-host`) | `eth-blue` |
| `net-blue-svc` | `172.30.21.0/24` | `172.30.21.2` | `172.30.21.20` (`blue-svc`) | `eth-blue-svc` |

### Controlled Route Leak Mechanism (`203.0.113.0/24`)

Only **one** prefix — `203.0.113.0/24` (the RED service subnet) — is leaked, and only into `vrf-blue`:

1. **Forward path (`vrf-blue` -> `vrf-red`) in `router/frr.conf`**:
   ```text
   vrf vrf-blue
    ip route 203.0.113.0/24 203.0.113.10 eth-red-svc nexthop-vrf vrf-red onlink
   exit-vrf
   ```
   - **Why `onlink` is required in FRR 10.4.0**: Without `onlink`, FRR 10.4.0 leaves this cross-VRF static route `inactive` (uninstalled from the FIB) because nexthop `203.0.113.10` does not belong to a subnet local to `vrf-blue`. Adding `onlink` tells FRR/zebra that `203.0.113.10` is directly reachable on `eth-red-svc` in `vrf-red`, activating the route as `S>*` and programming it into Linux routing table `200`.

2. **Return path (`eth-red-svc` -> `vrf-blue`) in `router/entrypoint.sh`**:
   ```bash
   ip rule add pref 500 iif eth-red-svc from 203.0.113.0/24 to 198.51.100.20/32 lookup 200
   ```
   - **Why overlapping addressing requires a scoped `ip rule`**: When `red-svc` (`203.0.113.10`) replies to `blue-host` (`198.51.100.20`), the packet arrives on `eth-red-svc` (enslaved to `vrf-red`, table `100`). Because `198.51.100.0/24` is a directly connected subnet in `vrf-red`, a normal `l3mdev` lookup (at `pref 1000`) would consult table `100` and try to deliver the reply out `eth-red` toward RED's `198.51.100.0/24` segment instead of BLUE's.
   - Conversely, leaking `198.51.100.20/32` into `vrf-red` would pollute `vrf-red`'s routing table with BLUE state and allow `red-host` to reach `blue-host`.
   - Placing the narrow policy rule at `pref 500` (evaluated before the kernel's `pref 1000` `l3mdev` rule) matches **only** packets arriving on `eth-red-svc` from `203.0.113.0/24` destined to `198.51.100.20/32` and looks them up in table `200` (`vrf-blue`). `vrf-red`'s routing table remains completely free of BLUE routes, and `red-host` still cannot reach `blue-host`.
   - `rp_filter=0` is set via Compose `sysctls` and per-interface `/proc/sys/net/ipv4/conf/*/rp_filter` in `router/entrypoint.sh` so the kernel does not drop asymmetric inter-VRF return traffic.

---

## How to Run

### Prerequisites

- Docker Engine with Docker Compose v2 (`docker compose`)
- GNU `make`
- Local container images (`quay.io/frrouting/frr:10.4.0` and `alpine:3.21`) available or pullable

### Commands

| Command | Description |
| --- | --- |
| `make up` | Builds `linux-vrf-frr-lab-host:alpine-3.21` once, starts all 5 containers, and waits until VRF devices, interfaces, FRR `zebra`/`staticd`, and the active leaked route in `vrf-blue` are ready. |
| `make test` | Runs `./tests/run-tests.sh` (Checks 1 through 6, including full clean teardown and rebuild). |
| `make status` | Displays `docker compose ps`, VRF devices, router interface addresses, policy rules (`ip rule show`), and FRR per-VRF route tables. |
| `make down` | Stops and removes containers and networks (`docker compose down`). |
| `make clean` | Full teardown removing containers, networks, volumes, and orphans (`docker compose down --volumes --remove-orphans`). |

### Accessing the Lab (Zero Published Host Ports)

None of the containers publish or expose host ports. All inspection and testing happens inside containers via `docker compose exec` (or `docker exec`):

```bash
# Inspect Linux VRF devices and routing tables
docker compose exec -T vrf-router ip -d link show type vrf
docker compose exec -T vrf-router ip rule show

# Inspect FRR per-VRF RIBs
docker compose exec -T vrf-router vtysh -c "show ip route vrf vrf-red"
docker compose exec -T vrf-router vtysh -c "show ip route vrf vrf-blue"

# Run ad-hoc connectivity checks from tenant hosts
docker compose exec -T red-host ping -c 3 203.0.113.10
docker compose exec -T blue-host ping -c 3 203.0.113.10
```

A complete captured passing run of `make up` and `make test` is stored in [`tests/sample-run-transcript.txt`](tests/sample-run-transcript.txt).

---

## Expected Results per Check

Running `make test` executes [`tests/run-tests.sh`](tests/run-tests.sh) and ends with:

```text
ALL 6 CHECKS PASSED (78 assertions passed, 0 failed).
```

### Check 1: Router and VRF Health

- All 5 containers (`vrf-router`, `red-host`, `red-svc`, `blue-host`, `blue-svc`) are `running`.
- Every container publishes zero host ports (`PortBindings={}`, `Ports={}`) and runs non-privileged (`Privileged=false`).
- `vrf-red` (table `100`) and `vrf-blue` (table `200`) exist and are `state UP` on `vrf-router`.
- `eth-red` and `eth-red-svc` are enslaved to `vrf-red`; `eth-blue` and `eth-blue-svc` are enslaved to `vrf-blue`.
- FRR `zebra` and `staticd` are running (`vtysh -c "show daemons"` reports `mgmtd zebra watchfrr staticd`).

### Check 2: Per-VRF Routing Tables

Asserts directly on FRR's per-VRF RIB output (`show ip route vrf vrf-red` and `show ip route vrf vrf-blue`). Expected FRR outputs (matching [`tests/sample-run-transcript.txt`](tests/sample-run-transcript.txt)):

```text
IPv4 unicast VRF vrf-red:
C>* 198.51.100.0/24 is directly connected, eth-red, weight 1, 00:00:05
L>* 198.51.100.1/32 is directly connected, eth-red, weight 1, 00:00:05
C>* 203.0.113.0/24 is directly connected, eth-red-svc, weight 1, 00:00:05
L>* 203.0.113.1/32 is directly connected, eth-red-svc, weight 1, 00:00:05
```

```text
IPv4 unicast VRF vrf-blue:
C>* 192.0.2.0/24 is directly connected, eth-blue-svc, weight 1, 00:00:05
L>* 192.0.2.1/32 is directly connected, eth-blue-svc, weight 1, 00:00:05
C>* 198.51.100.0/24 is directly connected, eth-blue, weight 1, 00:00:05
L>* 198.51.100.1/32 is directly connected, eth-blue, weight 1, 00:00:05
S>* 203.0.113.0/24 [1/0] via 203.0.113.10, eth-red-svc (vrf vrf-red) onlink, weight 1, 00:00:04
```

- `vrf-red` contains connected `198.51.100.0/24` (`eth-red`) and `203.0.113.0/24` (`eth-red-svc`), **no** `192.0.2.0/24`, **no** `eth-blue` or `eth-blue-svc`, and **zero** static/leaked routes.
- `vrf-blue` contains connected `198.51.100.0/24` (`eth-blue`), `192.0.2.0/24` (`eth-blue-svc`), and **only** the single active leaked static route (`S>* 203.0.113.0/24` via `203.0.113.10, eth-red-svc (vrf vrf-red) onlink`), with **no** reference to `eth-red` or `198.51.100.10/32` (`static=1, cross-vrf=1`).

### Check 3: Intra-Tenant Reachability

- `red-host` -> `198.51.100.1` (RED gateway): **PASS** (`0% loss`, 3 packets)
- `red-host` -> `203.0.113.10` (`red-svc`): **PASS** (`0% loss`, 3 packets)
- `blue-host` -> `198.51.100.1` (BLUE gateway): **PASS** (`0% loss`, 3 packets)
- `blue-host` -> `192.0.2.20` (`blue-svc`): **PASS** (`0% loss`, 3 packets)

### Check 4: Tenant Isolation and Overlapping IPs

- `red-host` -> `192.0.2.20` (`blue-svc`): **BLOCKED / PASS** (`100% loss, exit=1`)
- `blue-host` -> `198.51.100.10` (`red-host`): **BLOCKED / PASS** (`100% loss, exit=1`)
- `red-host` -> `198.51.100.20` (`blue-host`): **BLOCKED / PASS** (`100% loss, exit=1`)
- Kernel state assertions on `vrf-router` confirm `eth-red` and `eth-blue` both hold `inet 198.51.100.1/24`, table `100` owns `198.51.100.0/24 dev eth-red`, and table `200` owns `198.51.100.0/24 dev eth-blue`.

### Check 5: Controlled Inter-VRF Route Leak

- `blue-host` -> `203.0.113.10` (leaked `red-svc`): **PASS** (`0% loss`, 3 packets)
- Isolation re-verified in the same check:
  - `red-host` -> `192.0.2.20` (`blue-svc`): **BLOCKED / PASS** (`100% loss, exit=1`)
  - `blue-host` -> `198.51.100.10` (`red-host`): **BLOCKED / PASS** (`100% loss, exit=1`)

### Check 6: Clean Teardown and Reproducibility

- Runs `make clean` followed by `make up` to tear down and recreate all containers and networks from scratch.
- Re-runs Checks 2, 3, 4, and 5 (prefixed `[Repro]`) and verifies all assertions pass identically.

---

## Honest Limits

- **Container VRFs are not a production multi-tenancy design**: This lab uses plain Linux kernel `l3mdev` VRFs with static routes inside a single Docker host. Production multi-tenant isolation requires a real control and transport plane (such as MPLS L3VPN or BGP EVPN/VXLAN), dedicated tenant firewalling/ACL enforcement, and hardware or kernel-hardened data-plane boundaries.
- **A single router container is not redundant**: `vrf-router` is a single point of failure. There is no second router, no VRRP/anycast gateway redundancy, and no dynamic failover.
- **Container capabilities are broader than a normal application workload's**:
  - Every container runs non-privileged (`Privileged=false`), with zero host ports published.
  - However, `vrf-router` is granted `cap_add: [NET_ADMIN, NET_RAW, SYS_ADMIN]`. `NET_ADMIN` and `NET_RAW` are required for Linux VRF/interface/routing configuration and raw sockets, and **`SYS_ADMIN` is specifically required by FRR 10.4.0's `zebra` and `mgmtd` daemons**, whose `privs_init` startup path requests `cap_sys_admin` (for netns/VRF operations) and aborts with `privs_init: initial cap_set_proc failed: Operation not permitted` if `SYS_ADMIN` is absent.
  - The four tenant host containers (`red-host`, `red-svc`, `blue-host`, `blue-svc`) are granted `cap_add: [NET_ADMIN]` only, solely so `host/entrypoint.sh` can flush the Docker bootstrap IP and configure the overlapping tenant IP and default route.
  - Neither capability profile should be copied onto ordinary unprivileged application workloads.
- **Overlapping addressing only works because every tenant touchpoint is VRF-aware**: Both tenants can safely share `198.51.100.0/24` only because their Layer 2 bridges, router slave interfaces, kernel routing tables, and FRR VRF contexts are all kept strictly VRF-aware. Any shared non-VRF-aware host socket, monitoring daemon bound to the default VRF, or naive symmetric route leak breaks isolation or causes collisions — which is why cross-VRF return traffic for the overlapping `blue-host` address (`198.51.100.20`) requires the tightly scoped `ip rule` (`pref 500 iif eth-red-svc from 203.0.113.0/24 to 198.51.100.20/32 lookup 200`) and `rp_filter=0`, rather than leaking a BLUE prefix into `vrf-red`.

---

## Credentials Note

There are **no credentials** anywhere in this lab (no passwords, API keys, certificates, or tokens). FRR daemon VTY interfaces bind only to `127.0.0.1` inside `vrf-router` and are queried locally via `docker compose exec ... vtysh` with `service integrated-vtysh-config`. All IP prefixes in this repository are either RFC 5737 documentation test ranges (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) or throwaway RFC 1918 Docker bootstrap fixtures (`172.30.10.0/24`–`172.30.21.0/24`).
