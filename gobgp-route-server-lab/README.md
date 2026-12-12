# GoBGP Route Server Lab (RFC 7947)

A reproducible Docker Compose control-plane lab demonstrating a [GoBGP](https://osrg.github.io/gobgp/) Internet Exchange (IX) route server peering with two [FRRouting (FRR)](https://frrouting.org/) route-server clients over a private exchange LAN.

The lab proves three core RFC 7947 behaviors using live BGP inspection:

1. **AS path transparency** — the route server (`AS 65000`) redistributes client routes without prepending its own ASN to the `AS_PATH`.
2. **Next-hop unchanged** — each client receives the originating peer's exchange-LAN IP address as the BGP next hop, rather than the route server's IP address.
3. **Route-server policy enforcement** — the route server filters a blocked prefix (`10.199.0.0/24`) using its own prefix-set and import policy while allowing legitimate client prefixes (`10.101.0.0/24` and `10.102.0.0/24`) to propagate.

---

## Architecture

All three containers attach to a single private Docker bridge network (`ix-lan`, `172.30.10.0/24`, gateway `172.30.10.1`) that models an Internet Exchange peering LAN. Both FRR clients maintain a single eBGP session to the GoBGP route server and have **no direct BGP session with each other**.

```text
                   Private Exchange LAN: ix-lan (172.30.10.0/24)
  ================================================================================
          |                             |                             |
    172.30.10.11                  172.30.10.10                  172.30.10.12
  +------------------+          +------------------+          +------------------+
  |   frr-client1    |   eBGP   |     gobgp-rs     |   eBGP   |   frr-client2    |
  |    AS 65001      |<-------->|     AS 65000     |<-------->|    AS 65002      |
  |                  |          |  Route Server    |          |                  |
  | Originates (lo): |          |  RFC 7947 mode   |          | Originates (lo): |
  | - 10.101.0.0/24  |          |  Import policy:  |          | - 10.102.0.0/24  |
  | - 10.199.0.0/24  |          |  rejects         |          |                  |
  |                  |          |  10.199.0.0/24   |          |                  |
  +------------------+          +------------------+          +------------------+
         |                                                             |
         |  Learns 10.102.0.0/24                                       |  Learns 10.101.0.0/24
         |   AS_PATH:  65002 (no 65000)                                |   AS_PATH:  65001 (no 65000)
         |   NEXT_HOP: 172.30.10.12                                    |   NEXT_HOP: 172.30.10.11
         |                                                             |  Does NOT receive:
         |                                                             |   10.199.0.0/24 (filtered)
         +-------------------- NO direct BGP session ------------------+
```

In a standard eBGP hub-and-spoke topology, a transit router in `AS 65000` would prepend `65000` to every redistributed `AS_PATH` and rewrite `NEXT_HOP` to `172.30.10.10`, pulling inter-client traffic through itself. By configuring both neighbors as RFC 7947 route-server clients (`route-server-client = true`), `gobgp-rs` acts purely as a multilateral control-plane broker while keeping the exchange LAN's direct peer next hops intact.

---

## Exchange Addressing, ASN, and Prefix Plan

All IP addresses are RFC 1918 private space and all Autonomous System Numbers (ASNs) are RFC 6996 private 16-bit ASNs.

| Service | Container | Role | ASN | Exchange LAN IP (`ix-lan`) | Originated Prefixes (Loopback `lo`) | BGP Neighbors |
| --- | --- | --- | --- | --- | --- | --- |
| `rs` | `gobgp-rs` | GoBGP Route Server (2.11.0) | `65000` | `172.30.10.10/24` | None | `172.30.10.11`, `172.30.10.12` |
| `client1` | `frr-client1` | FRR Route-Server Client (10.4.0) | `65001` | `172.30.10.11/24` | `10.101.0.0/24` (`10.101.0.1/24`)<br>`10.199.0.0/24` (`10.199.0.1/24`) | `172.30.10.10` only |
| `client2` | `frr-client2` | FRR Route-Server Client (10.4.0) | `65002` | `172.30.10.12/24` | `10.102.0.0/24` (`10.102.0.1/24`) | `172.30.10.10` only |

- **Exchange LAN subnet:** `172.30.10.0/24` (Docker bridge network `ix-lan`, gateway `172.30.10.1`).
- **Allowed client prefixes:** `10.101.0.0/24` (originated by `client1`) and `10.102.0.0/24` (originated by `client2`).
- **Filtered test prefix:** `10.199.0.0/24` (originated by `client1`, completely unfiltered on `client1` and `client2`, and rejected strictly by `gobgp-rs` import policy).

---

## How `route-server-client` Works in GoBGP (RFC 7947)

Setting `route-server-client = true` in a GoBGP neighbor's `[neighbors.route-server.config]` block switches that peering from standard eBGP to RFC 7947 route-server behavior:

- **AS path transparency (RFC 7947 §2.2.1):** GoBGP does **not** prepend its own ASN (`65000`) when re-advertising a route learned from one route-server client to another. As a result, `client2` receives `10.101.0.0/24` with `AS_PATH` `65001`, and `client1` receives `10.102.0.0/24` with `AS_PATH` `65002`.
- **Next-hop unchanged (RFC 7947 §2.2.2):** Because all peers share the same exchange LAN (`172.30.10.0/24`), GoBGP preserves the originating client's `NEXT_HOP` attribute (`172.30.10.11` for `client1`'s prefix, `172.30.10.12` for `client2`'s prefix) instead of rewriting it to `172.30.10.10`.
- **Per-client RIB and policy evaluation (RFC 7947 §2.3):** GoBGP maintains separate route-server RIB views per client (`adj-in`, per-client `local` RIB, and `adj-out`) rather than collapsing all peers into a single transit Loc-RIB. Each client's `local` RIB holds only the routes eligible for that client after route-server policy evaluation and best-path selection.
- **Why FRR clients disable `bgp enforce-first-as`:** By default, FRR rejects eBGP `UPDATE` messages whose leftmost `AS_PATH` entry does not match the peer's configured `remote-as` (RFC 4271 / RFC 7947 §2.2.1). Because `gobgp-rs` (`remote-as 65000`) intentionally omits `65000` from the `AS_PATH`, both `client1/frr.conf` and `client2/frr.conf` configure `no bgp enforce-first-as` so FRR accepts routes from `172.30.10.10` whose first AS is `65001` or `65002`. Both clients also configure `no bgp ebgp-requires-policy` so RFC 8212 default-deny eBGP policy enforcement does not block announcements in the lab.

---

## Route-Server Policy (Import vs. Export)

Route filtering lives exclusively in `rs/gobgp.toml`; neither `client1/frr.conf` nor `client2/frr.conf` filters `10.199.0.0/24`.

`rs/gobgp.toml` defines:

1. A prefix-set named `blocked-prefixes` containing an exact `/24` match for `10.199.0.0/24`.
2. A policy definition named `reject-blocked-prefixes` with statement `reject-10-199`, matching `prefix-set = "blocked-prefixes"` with action `route-disposition = "reject-route"`.
3. Neighbor policy attachment on both route-server clients (`172.30.10.11` and `172.30.10.12`):
   - `import-policy-list = ["reject-blocked-prefixes"]`
   - `default-import-policy = "accept-route"`
   - No export policy (`Export policy: Default: NONE`).

### How GoBGP 2.11.0 Evaluates Route-Server Import vs. Export Policy

- **Import policy (`import-policy-list`):** Evaluated inbound on the route server against routes received from a route-server client (`adj-in` → route-server policy evaluation → other clients' per-client `local` RIB and `adj-out`). In GoBGP 2.11.0, `gobgp neighbor 172.30.10.11 adj-in` retains the raw routes received from `client1` (including `10.199.0.0/24`), proving `client1` advertised the prefix without any client-side filter. The inbound `reject-blocked-prefixes` import policy then rejects `10.199.0.0/24` before it can enter `172.30.10.12`'s per-client `local` RIB or `adj-out`, while `10.101.0.0/24` matches `default-import-policy = "accept-route"` and propagates cleanly.
- **Export policy (`export-policy-list`):** Would filter routes outbound from a client's per-client `local` RIB into that client's `adj-out`. Here export policy is left at `Default: NONE` because the symmetric import policy already stops `10.199.0.0/24` at route-server ingress for both clients.

---

## Operations

No host ports are published anywhere in `docker-compose.yml`. All management and inspection commands run directly against the containers via `docker exec`.

### Lifecycle Commands

Using the `Makefile`:

```bash
make up      # docker compose up -d
make status  # docker compose ps + GoBGP neighbor & FRR BGP summaries
make test    # ./tests/run-tests.sh (6-check automated verification suite)
make down    # docker compose down --remove-orphans
make clean   # docker compose down -v --remove-orphans
```

If GNU `make` is not installed on the host, run the underlying commands directly:

```bash
docker compose up -d
./tests/run-tests.sh
docker compose down --remove-orphans
```

### Direct CLI Inspection via `docker exec`

```bash
# Route-server neighbor states
docker exec gobgp-rs gobgp neighbor

# Route-server prefix-sets, policy definitions, and per-neighbor policy attachment
docker exec gobgp-rs gobgp policy prefix
docker exec gobgp-rs gobgp policy
docker exec gobgp-rs gobgp neighbor 172.30.10.11 policy
docker exec gobgp-rs gobgp neighbor 172.30.10.12 policy

# Route-server per-client RIB views (proving import-policy filtering of 10.199.0.0/24)
docker exec gobgp-rs gobgp neighbor 172.30.10.11 adj-in
docker exec gobgp-rs gobgp neighbor 172.30.10.12 local
docker exec gobgp-rs gobgp neighbor 172.30.10.12 adj-out
docker exec gobgp-rs gobgp neighbor 172.30.10.11 adj-out

# FRR client BGP summaries and IPv4 unicast tables
docker exec frr-client1 vtysh -c "show bgp summary"
docker exec frr-client1 vtysh -c "show bgp ipv4 unicast"

docker exec frr-client2 vtysh -c "show bgp summary"
docker exec frr-client2 vtysh -c "show bgp ipv4 unicast"
```

---

## Test Evidence

All evidence below is taken directly from live execution against the running containers and `./tests/run-tests.sh`.

### 1. Live GoBGP Route-Server Outputs

Neighbor sessions established (`docker exec gobgp-rs gobgp neighbor`):

```text
Peer            AS  Up/Down State       |#Received  Accepted
172.30.10.11 65001 00:00:02 Establ      |        3         3
172.30.10.12 65002 00:00:08 Establ      |        2         2
```

Configured prefix-set and policy (`docker exec gobgp-rs gobgp policy prefix` and `gobgp policy`):

```text
NAME              PREFIX
blocked-prefixes  10.199.0.0/24 24..24

Name reject-blocked-prefixes:
    StatementName reject-10-199:
      Conditions:
        PrefixSet: any blocked-prefixes 
      Actions:
         reject
```

Per-neighbor policy attachment (`docker exec gobgp-rs gobgp neighbor 172.30.10.11 policy`, identical on `172.30.10.12`):

```text
Import policy:
    Default: ACCEPT
    Name reject-blocked-prefixes:
        StatementName reject-10-199:
          Conditions:
            PrefixSet: any blocked-prefixes 
          Actions:
             reject
Export policy:
    Default: NONE
```

Route-server RIB proof — `10.199.0.0/24` is received in `172.30.10.11 adj-in`, but suppressed by the import policy from `172.30.10.12 local` and `172.30.10.12 adj-out`, while `10.101.0.0/24` flows through with `AS_PATH` `65001` and `Next Hop` `172.30.10.11`:

```text
# docker exec gobgp-rs gobgp neighbor 172.30.10.11 adj-in
   ID  Network              Next Hop             AS_PATH              Age        Attrs
   0   10.101.0.0/24        172.30.10.11         65001                00:00:01   [{Origin: i} {Med: 0}]
   0   10.102.0.0/24        172.30.10.11         65001 65002          00:00:01   [{Origin: i}]
   0   10.199.0.0/24        172.30.10.11         65001                00:00:01   [{Origin: i} {Med: 0}]

# docker exec gobgp-rs gobgp neighbor 172.30.10.12 local
   Network              Next Hop             AS_PATH              Age        Attrs
*> 10.101.0.0/24        172.30.10.11         65001                00:00:02   [{Origin: i} {Med: 0}]

# docker exec gobgp-rs gobgp neighbor 172.30.10.12 adj-out
   ID  Network              Next Hop             AS_PATH              Attrs
   1   10.101.0.0/24        172.30.10.11         65001                [{Origin: i} {Med: 0}]

# docker exec gobgp-rs gobgp neighbor 172.30.10.11 adj-out
   ID  Network              Next Hop             AS_PATH              Attrs
   1   10.102.0.0/24        172.30.10.12         65002                [{Origin: i} {Med: 0}]
```

### 2. Live FRR Client Outputs

`frr-client1` (`show bgp summary` and `show bgp ipv4 unicast`) — peers only with `172.30.10.10`, originates `10.101.0.0/24` and `10.199.0.0/24`, and learns `10.102.0.0/24` with `AS_PATH` `65002` (no `65000`) and `Next Hop` `172.30.10.12`:

```text
Neighbor        V         AS   MsgRcvd   MsgSent   TblVer  InQ OutQ  Up/Down State/PfxRcd   PfxSnt Desc
172.30.10.10    4      65000         3         5        3    0    0 00:00:03            1        3 N/A
Total number of neighbors 1

     Network          Next Hop            Metric LocPrf Weight Path
 *>  10.101.0.0/24    0.0.0.0                  0         32768 i
 *>  10.102.0.0/24    172.30.10.12             0             0 65002 i
 *>  10.199.0.0/24    0.0.0.0                  0         32768 i
Displayed 3 routes and 3 total paths
```

`frr-client2` (`show bgp summary` and `show bgp ipv4 unicast`) — peers only with `172.30.10.10`, originates `10.102.0.0/24`, learns `10.101.0.0/24` with `AS_PATH` `65001` (no `65000`) and `Next Hop` `172.30.10.11`, and does **not** receive `10.199.0.0/24`:

```text
Neighbor        V         AS   MsgRcvd   MsgSent   TblVer  InQ OutQ  Up/Down State/PfxRcd   PfxSnt Desc
172.30.10.10    4      65000         3         5        2    0    0 00:00:10            1        2 N/A
Total number of neighbors 1

     Network          Next Hop            Metric LocPrf Weight Path
 *>  10.101.0.0/24    172.30.10.11             0             0 65001 i
 *>  10.102.0.0/24    0.0.0.0                  0         32768 i
Displayed 2 routes and 2 total paths
```

### 3. Automated Test Suite (`./tests/run-tests.sh`)

`./tests/run-tests.sh` verifies all six requirements automatically (parsing JSON output from `vtysh` and CLI output from `gobgp` via `docker exec`), including a full `docker compose down --remove-orphans` followed by `docker compose up -d` reproducibility cycle in Check 6:

- **Check 1:** Both route-server sessions (`172.30.10.11` AS `65001` and `172.30.10.12` AS `65002`) are `Establ` on `gobgp-rs`.
- **Check 2:** `frr-client2` has a valid route for `10.101.0.0/24` learned from `172.30.10.10` with `aspath='65001'` (no `65000`) and `nexthop=172.30.10.11`.
- **Check 3:** `frr-client1` has a valid route for `10.102.0.0/24` learned from `172.30.10.10` with `aspath='65002'` (no `65000`) and `nexthop=172.30.10.12`.
- **Check 4:** `10.199.0.0/24` is absent from `frr-client2`'s BGP table, while `gobgp-rs` proves the policy effect (`blocked-prefixes` and `reject-blocked-prefixes` configured, `10.199.0.0/24` present in `172.30.10.11 adj-in`, absent from `172.30.10.12 local` and `172.30.10.12 adj-out`, while `10.101.0.0/24` is present in both).
- **Check 5:** Neither client has a direct BGP session to the other — both `frr-client1` and `frr-client2` list only `172.30.10.10 (Established)`.
- **Check 6:** Clean teardown (`docker compose down --remove-orphans`) and fresh bring-up (`docker compose up -d`), waiting for BGP convergence and re-passing Checks 1–4 (`Checks 6.1–6.4`).

Observed test run output (exit code `0`):

```text
=== GoBGP Route Server Lab Test Suite ===
Waiting up to 60s for BGP sessions and routes to converge...
[PASS] Check 1: RS sessions Established — 172.30.10.11 (AS 65001) and 172.30.10.12 (AS 65002) both Establ on gobgp-rs
[PASS] Check 2: client2 receives 10.101.0.0/24 transparently — prefix=10.101.0.0/24 valid=true aspath='65001' (no 65000) nexthop=172.30.10.11 via_peer=172.30.10.10
[PASS] Check 3: client1 receives 10.102.0.0/24 transparently — prefix=10.102.0.0/24 valid=true aspath='65002' (no 65000) nexthop=172.30.10.12 via_peer=172.30.10.10
[PASS] Check 4: RS policy filters 10.199.0.0/24 — 10.199.0.0/24 absent from client2 BGP table; RS received 10.199.0.0/24 in 172.30.10.11 adj-in, rejected via import policy reject-blocked-prefixes, absent from 172.30.10.12 local & adj-out (while 10.101.0.0/24 is present)
[PASS] Check 5: no direct client-to-client BGP session — client1 peers=[172.30.10.10 (Established)], client2 peers=[172.30.10.10 (Established)]

--- Check 6: Clean bring-up reproducibility (down --remove-orphans -> up -d) ---
...
Waiting up to 60s for BGP sessions and routes to converge...
[PASS] Check 6.1: RS sessions Established — 172.30.10.11 (AS 65001) and 172.30.10.12 (AS 65002) both Establ on gobgp-rs
[PASS] Check 6.2: client2 receives 10.101.0.0/24 transparently — prefix=10.101.0.0/24 valid=true aspath='65001' (no 65000) nexthop=172.30.10.11 via_peer=172.30.10.10
[PASS] Check 6.3: client1 receives 10.102.0.0/24 transparently — prefix=10.102.0.0/24 valid=true aspath='65002' (no 65000) nexthop=172.30.10.12 via_peer=172.30.10.10
[PASS] Check 6.4: RS policy filters 10.199.0.0/24 — 10.199.0.0/24 absent from client2 BGP table; RS received 10.199.0.0/24 in 172.30.10.11 adj-in, rejected via import policy reject-blocked-prefixes, absent from 172.30.10.12 local & adj-out (while 10.101.0.0/24 is present)
[PASS] Check 6: clean bring-up reproducibility — All post-restart checks (6.1-6.4) passed after clean down+up

=== Summary: 10 passed, 0 failed ===
```

---

## Honest Limits

This lab is intentionally scoped to demonstrate RFC 7947 route-server control-plane mechanics and has several clear boundaries compared to a production Internet Exchange Point (IXP):

- **Control plane only:** The automated tests and CLI checks verify BGP session establishment, `AS_PATH` transparency, `NEXT_HOP` preservation, and route-server policy filtering in the BGP RIB. They do **not** prove end-to-end data-plane traffic forwarding across the advertised `10.101.0.0/24` and `10.102.0.0/24` prefixes.
- **No RPKI/ROA origin validation:** Filtering here uses a static prefix-set in `rs/gobgp.toml`. A production IXP route server adds **RPKI/ROA** (Resource Public Key Infrastructure / Route Origin Authorization) validation via RTR against a validator cache (along with IRR prefix-list filtering, bogon filtering, and max-prefix limits) to drop RPKI-invalid announcements automatically.
- **No route-server redundancy:** The lab runs a single GoBGP instance (`gobgp-rs`). Production IXPs operate at least two redundant route servers (often across diverse BGP implementations) so a single route-server restart or failure does not disrupt peering.
- **Single Docker bridge exchange LAN:** Connectivity uses a local Docker bridge (`ix-lan`) rather than a physical multi-switch IX switching fabric with port security, ARP/ND suppression, or MAC-address filtering.

---

## Safety and Fixtures

- **Private addressing and ASNs only:** Uses RFC 1918 IPv4 space (`172.30.10.0/24`, `10.101.0.0/24`, `10.102.0.0/24`, `10.199.0.0/24`) and RFC 6996 private ASNs (`65000`, `65001`, `65002`).
- **No published host ports:** `docker-compose.yml` defines zero `ports:` mappings; BGP (`TCP/179`) and GoBGP gRPC stay strictly inside the isolated Docker bridge network.
- **No credentials or secrets:** All configuration files contain purely synthetic lab topology data and no real network credentials, API keys, or external endpoints.
- **Pinned container images:** Container images in `docker-compose.yml` are immutably pinned (`osrg/gobgp@sha256:681d60ac508e05c60b84930b8ba5fd692128674a92a86bf6089e95838b86a097` and `quay.io/frrouting/frr:10.4.0`) rather than floating `:latest` tags.

## Installation

**Prerequisites:** Linux or Windows with WSL 2 Ubuntu; Docker Engine with the Compose v2 plugin; `make` (optional); about 1 GB of RAM.

```bash
# Ubuntu 24.04 (or Debian 12); WSL 2 Ubuntu works too
sudo apt-get update && sudo apt-get install -y ca-certificates curl git
curl -fsSL https://get.docker.com | sudo sh        # Docker Engine + Compose v2 plugin
sudo usermod -aG docker "$USER"                     # log out and back in once
docker compose version
```
```bash
sudo apt-get install -y make
```

Images pinned in `docker-compose.yml`: GoBGP `osrg/gobgp@sha256:681d60ac...` (GoBGP 2.11.0 per the README) and FRRouting `quay.io/frrouting/frr:10.4.0` for the two clients. No other software is installed on the host.

```bash
git clone https://github.com/techtohire/demo-labs.git
cd demo-labs/gobgp-route-server-lab
```

```bash
make up          # same as: docker compose up -d
make status      # neighbor states and BGP summaries
make test        # runs tests/run-tests.sh
make down        # stop (use "make clean" to also remove volumes)
```
