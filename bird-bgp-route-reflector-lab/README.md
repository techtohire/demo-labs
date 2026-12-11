# BIRD 2 BGP Route Reflector Lab

A self-contained, four-container Docker lab running BIRD 2 that proves RFC 4456 iBGP route reflection, loop-prevention path attributes, BGP community preservation, and selective reflector import policy on a single isolated bridge network.

## What This Lab Proves

1. **Hub-and-spoke iBGP session establishment:** Three route-reflector clients (`c1`, `c2`, `c3`) each maintain exactly one iBGP session to the route reflector (`rr1`), with zero client-to-client peering sessions.
2. **Route exchange through the reflector:** Every client learns the other two clients' allowed prefixes exclusively via `rr1` (`ibgp_rr1`), confirming that `rr1` reflects client routes across the autonomous system.
3. **RFC 4456 reflection attributes:** Reflected routes arrive at peer clients carrying `BGP.originator_id` set to the originating client's Router ID, `BGP.cluster_list` containing `rr1`'s cluster ID (`192.0.2.10`), and an empty `BGP.as_path`.
4. **Community preservation across reflection:** `c1` attaches standard BGP community `65000:100` (shown by BIRD as `(65000,100)`) to `198.51.100.0/26` on export, and that community survives reflection unchanged to `c2` and `c3`.
5. **Selective reflector import policy:** `rr1` applies an explicit import filter (`rr_import_policy`) that rejects `203.0.113.128/26` from `c3` while accepting `203.0.113.0/26` from the same session—proving active reflector filtering rather than a broken peering session.
6. **Clean teardown and reproducibility:** Running `make clean` followed by `make up` tears down all containers and networks and deterministically reproduces session establishment and route reflection from scratch.

## Topology and Addressing Plan

All four routers belong to private AS `65000` (RFC 6996) and share a single Docker bridge transit network (`bgp_transit`) in RFC 5737 documentation address space (`192.0.2.0/24`). Originated client prefixes also use RFC 5737 documentation blocks (`198.51.100.0/24` and `203.0.113.0/24`).

```text
                      +---------------------------------+
                      |       rr1  (bird-rr1)           |
                      |   IP / RID: 192.0.2.10          |
                      |   AS 65000  |  Route Reflector  |
                      |   Cluster ID: 192.0.2.10        |
                      |   Policy: rr_import_policy      |
                      +---+------------+------------+---+
                ibgp_c1   |   ibgp_c2  |   ibgp_c3  |
                          |            |            |
            ============= bgp_transit (192.0.2.0/24) =============
              |                        |                        |
       ibgp_rr1                  ibgp_rr1                 ibgp_rr1
              |                        |                        |
  +-----------+-----------+ +----------+------------+ +---------+---------------+
  |     c1 (bird-c1)      | |    c2 (bird-c2)       | |     c3 (bird-c3)        |
  | IP / RID: 192.0.2.11  | | IP / RID: 192.0.2.12  | | IP / RID: 192.0.2.13    |
  | AS 65000 (RR Client)  | | AS 65000 (RR Client)  | | AS 65000 (RR Client)    |
  | Originates:           | | Originates:           | | Originates:             |
  |  198.51.100.0/26      | |  198.51.100.64/26     | |  203.0.113.0/26 (allow) |
  |  [comm 65000:100]     | |                       | |  203.0.113.128/26 (deny)|
  +-----------------------+ +-----------------------+ +-------------------------+
```

### Router Inventory

| Service | Container | Transit IP | Router ID | AS | Role | iBGP Peers | Originated Prefixes |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `rr1` | `bird-rr1` | `192.0.2.10/24` | `192.0.2.10` | `65000` | Route Reflector (`rr cluster id 192.0.2.10`) | `ibgp_c1`, `ibgp_c2`, `ibgp_c3` (all `rr client`) | None |
| `c1` | `bird-c1` | `192.0.2.11/24` | `192.0.2.11` | `65000` | RR Client | `ibgp_rr1` only | `198.51.100.0/26` (tagged `65000:100`) |
| `c2` | `bird-c2` | `192.0.2.12/24` | `192.0.2.12` | `65000` | RR Client | `ibgp_rr1` only | `198.51.100.64/26` |
| `c3` | `bird-c3` | `192.0.2.13/24` | `192.0.2.13` | `65000` | RR Client | `ibgp_rr1` only | `203.0.113.0/26` (allowed), `203.0.113.128/26` (blocked by `rr1`) |

### Container Image, Network, and Least-Privilege Posture

- **Pinned image:** A thin `Dockerfile` builds from `ubuntu:24.04` and installs the distro's `bird2` package (`BIRD version 2.14`, `birdc` banner `BIRD 2.14 ready.`), producing the pinned local image tag `bird-bgp-rr-lab:ubuntu-24.04` (no floating `:latest` tag).
- **Zero published host ports:** No `ports:` entries exist anywhere in `docker-compose.yml` (`Ports=map[]`). All BGP traffic stays on the internal `bgp_transit` Docker bridge (`192.0.2.0/24`), and all inspection runs via `docker exec` and `birdc`.
- **Minimal capabilities only:** Containers never use `privileged: true` (`Privileged=false`). Every service drops all Linux capabilities (`cap_drop: [ALL]`) and adds back **only** `NET_BIND_SERVICE` (`cap_add: [NET_BIND_SERVICE]`, `CapEff: 0000000000000400`) so BIRD 2 can bind TCP port 179 portably across runtimes. The `Dockerfile` sets `chmod 0755 /etc/bird`, avoiding the need for `DAC_OVERRIDE`.
- **Read-only configs:** Each router's BIRD configuration (`configs/<router>/bird.conf`) is bind-mounted read-only (`:ro`) into `/etc/bird/bird.conf`.

## Reflector Design

### Why Route Reflectors Exist

Inside a single autonomous system, iBGP speakers do not prepend their own AS number to `AS_PATH`. Because `AS_PATH` cannot detect loops inside an AS, standard iBGP enforces the **iBGP split-horizon rule**: a router must never advertise a route learned from one iBGP peer to another iBGP peer.

To achieve full routing visibility under split-horizon, every iBGP router must peer directly with every other iBGP router in a full mesh. For $n$ routers, a full mesh requires:

$$\frac{n(n - 1)}{2} \text{ iBGP sessions}$$

That quadratic growth ($O(n^2)$) becomes unwieldy as networks grow (10 routers need 45 sessions; 100 routers need 4,950 sessions).

### How This Lab Applies RFC 4456

**Route reflection (RFC 4456)** replaces the full mesh with a hub-and-spoke hierarchy:

- **Route reflector (`rr1`):** Configured with `rr cluster id 192.0.2.10` and three `rr client` neighbors (`ibgp_c1`, `ibgp_c2`, `ibgp_c3`). `rr1` relaxes the split-horizon rule for its clients, reflecting routes learned from any client to the other clients.
- **Clients (`c1`, `c2`, `c3`):** Standard iBGP speakers unaware that they are clients. Each maintains only a single session (`ibgp_rr1`) to `rr1` (`192.0.2.10`), reducing sessions from $4 \times 3 / 2 = 6$ to $3$ here and scaling linearly as $O(n)$ in larger networks.
- **Loop prevention attributes:** When `rr1` reflects a route from one client to another, it adds two non-transitive RFC 4456 attributes:
  - `BGP.originator_id`: Set to the BGP Router ID of the originating client (for example, `192.0.2.11` for `c1`'s prefix). If a router receives a route whose `ORIGINATOR_ID` matches its own Router ID, it discards the route.
  - `BGP.cluster_list`: `rr1` prepends its cluster ID (`192.0.2.10`). If a route reflector receives a route whose `CLUSTER_LIST` already contains its own cluster ID, it discards the route.
  - `BGP.as_path`: Remains empty because all routes are originated and reflected within AS `65000`.
- **Next-hop handling and local protocols:** Each router imports the shared `192.0.2.0/24` transit subnet via `direct1`, and each client originates its prefixes via `static_routes`. Clients advertise their locally originated prefixes over `ibgp_rr1` with `next hop self`, and `rr1` preserves the originating client's next hop on reflection so peer clients resolve routes directly across `192.0.2.0/24`.

## Communities and Reflector Policy

### Community Tagging (`c1` -> `rr1` -> `c2`, `c3`)

- `c1` originates `198.51.100.0/26` via `protocol static static_routes` and attaches standard BGP community `65000:100` (`bgp_community.add((65000, 100))` in `export_to_rr`) on export to `rr1`.
- `rr1` reflects `198.51.100.0/26` to `c2` and `c3` without stripping or modifying standard communities.
- On `c2` and `c3`, `birdc show route all 198.51.100.0/26` displays `BGP.community: (65000,100)`, confirming end-to-end community survival through the reflector.

### Reflector Import Policy (`rr1` filtering `c3`)

- `c3` originates two static prefixes and exports both to `rr1`:
  - `203.0.113.0/26` — allowed prefix.
  - `203.0.113.128/26` — blocked prefix.
- `rr1` applies an explicit import filter (`rr_import_policy`) that rejects `203.0.113.128/26` while accepting `203.0.113.0/26` and all other client routes.
- Because `rr1` enables `import keep filtered;`:
  - `203.0.113.128/26` is present in `c3`'s table and exported toward `ibgp_rr1`.
  - `203.0.113.128/26` is **absent** from `rr1`'s accepted routing table (`birdc show route`), **present** in `rr1`'s filtered view (`birdc show route filtered`), and **absent** from `c1` and `c2`.
  - `203.0.113.0/26` from the exact same `ibgp_c3` session is accepted by `rr1` and reflected to both `c1` and `c2`.

## How to Run

### Prerequisites

- Docker Engine with Docker Compose v2 (`docker compose`)
- `make` and `bash`

### Make Targets

| Command | Description |
| :--- | :--- |
| `make up` | Build the pinned `bird-bgp-rr-lab:ubuntu-24.04` image (if needed) and start `bird-rr1`, `bird-c1`, `bird-c2`, and `bird-c3` in the background. |
| `make status` | Show container status and run `birdc show protocols` on all four routers. |
| `make test` | Run the six automated checks in `tests/run-tests.sh` (prints PASS/FAIL output to stdout; nonzero exit on failure). |
| `make down` | Stop and remove the lab containers and bridge network. |
| `make clean` | Cleanly tear down containers, networks, and lab runtime state for a fresh start. |

### Quick Inspection Commands

```bash
# Check BGP sessions on the route reflector and a client
docker exec bird-rr1 birdc show protocols
docker exec bird-c1 birdc show protocols

# Inspect reflected attributes and community on c2 for c1's prefix
docker exec bird-c2 birdc show route all 198.51.100.0/26

# Confirm rr1 filtered c3's blocked prefix while accepting c3's allowed prefix
docker exec bird-rr1 birdc show route
docker exec bird-rr1 birdc show route filtered
docker exec bird-c3 birdc show route export ibgp_rr1
```

## Automated Checks and Expected Results

Running `make test` executes `tests/run-tests.sh` and prints the full check output and pass/fail summary to stdout. A captured passing run is saved in [`tests/transcript.txt`](tests/transcript.txt) for review.

| Check | What It Verifies | Expected Result |
| :--- | :--- | :--- |
| **1. Sessions Established** | `birdc show protocols` on all four routers. | `rr1` has exactly 3 Established BGP sessions (`ibgp_c1`, `ibgp_c2`, `ibgp_c3`); `c1`, `c2`, and `c3` each have exactly 1 Established BGP session (`ibgp_rr1`) and no client-to-client sessions. |
| **2. Route Exchange Through Reflector** | `birdc show route` on `c1`, `c2`, and `c3`. | `c1` learns `198.51.100.64/26` and `203.0.113.0/26` via `ibgp_rr1`; `c2` learns `198.51.100.0/26` and `203.0.113.0/26` via `ibgp_rr1`; `c3` learns `198.51.100.0/26` and `198.51.100.64/26` via `ibgp_rr1`. |
| **3. Reflection Attributes** | `birdc show route all` on reflected prefixes across clients. | Each reflected route shows `BGP.originator_id` equal to the originating client's Router ID (`192.0.2.11`, `192.0.2.12`, or `192.0.2.13`), `BGP.cluster_list` containing `192.0.2.10`, and an empty `BGP.as_path`. |
| **4. Community Preservation** | `birdc show route all 198.51.100.0/26` on `c2` and `c3`. | Both `c2` and `c3` show `BGP.community: (65000,100)` (`65000:100`) preserved unchanged on `198.51.100.0/26`. |
| **5. Reflector Policy** | Route tables on `c3`, `rr1` (accepted and filtered), `c1`, and `c2`. | `203.0.113.128/26` is present on `c3` and exported to `rr1`, absent from `rr1`'s accepted table (present in `birdc show route filtered`), and absent from `c1` and `c2`; meanwhile `203.0.113.0/26` reaches both `c1` and `c2`. |
| **6. Clean Teardown & Reproducibility** | `make clean` followed by `make up`, then re-running checks 1 and 2. | Containers and networks tear down cleanly, rebuild/restart cleanly, and re-establish all sessions and reflected routes identically. |

## Repository Layout

```text
.
├── Dockerfile                 # Thin pinned ubuntu:24.04 + bird2 (BIRD 2.14) image
├── docker-compose.yml         # 4 containers on bgp_transit (192.0.2.0/24), zero host ports
├── Makefile                   # up, down, status, test, clean targets
├── configs/
│   ├── rr1/bird.conf          # Route reflector (AS 65000, cluster ID 192.0.2.10, rr_import_policy)
│   ├── c1/bird.conf           # Client 1 (originates 198.51.100.0/26 + community 65000:100)
│   ├── c2/bird.conf           # Client 2 (originates 198.51.100.64/26)
│   └── c3/bird.conf           # Client 3 (originates 203.0.113.0/26 + blocked 203.0.113.128/26)
├── tests/
│   ├── run-tests.sh           # Automated 6-check verification suite
│   └── transcript.txt         # Captured output from make test
├── narration.txt              # Plain-spoken technical walkthrough of the lab proofs
└── README.md                  # This documentation
```

## Honest Limits

- **Not a production iBGP design:** Four containers on a single host are a focused learning and verification environment, not a production routing architecture.
- **Single point of failure:** A single route reflector (`rr1`) means losing `rr1` severs route reflection for all clients. Production networks deploy redundant route-reflector pairs (and often hierarchical clusters) with dual-homed client sessions.
- **Simplified routing scope:** There is no redundant reflector pair, no BGP confederations, no eBGP peering, and no IGP underlay (OSPF or IS-IS)—all four routers sit directly on one Docker bridge. Default BIRD BGP timers and hold times are left unchanged.
- **Control-plane proof only (no forwarding-plane proof):** BIRD containers on Docker share a single host Linux kernel, and the client prefixes are static control-plane advertisements rather than active routed subnets with end hosts. Data-plane packet forwarding is explicitly out of scope; this lab proves control-plane route reflection, RFC 4456 path attributes, community preservation, and reflector import policy, asserting reachability at the BIRD routing-table level.

## Credentials and Security Note

There are **no credentials, BGP passwords (MD5 or TCP-AO), secrets, or password-shaped values** anywhere in this repository or its container configurations. All iBGP sessions are plain unauthenticated local-lab sessions isolated on a private Docker bridge with zero published host ports.
