# Kea DHCPv6 Prefix Delegation Lab

A self-contained, reproducible Docker Compose lab demonstrating **ISC Kea DHCPv6** (`kea-dhcp6`) serving both **IA_NA** (single host addresses) and **IA_PD** (delegated prefixes) over an isolated IPv6 bridge network, with dynamic allocation, DUID-based static reservations, downstream interface configuration, lease persistence across restarts/renewals, and automated end-to-end verification.

---

## What This Lab Proves

1. **Standards-compliant Kea DHCPv6 operation**: Official ISC Kea (`2.6.2`) validates its configuration (`kea-dhcp6 -t`), binds to the isolated IPv6 link, and serves DHCPv6 requests with zero published host ports and no privileged containers.
2. **Dynamic IA_NA + IA_PD in a single exchange**: A dynamic client (`client1`) completes the DHCPv6 four-message exchange (**Solicit -> Advertise -> Request -> Reply**) using `dhclient -6 -N -P`, obtaining both a dynamic IA_NA host address on `eth0` and a dynamic `/56` delegated prefix.
3. **Real downstream delegation and reachability**: `client1` carves a `/64` out of its delegated `/56` prefix, configures `<prefix>1/64` on a downstream dummy interface (`lan0`), and answers `ping6` from `client2` routed via `client1`'s IA_NA address.
4. **Deterministic DUID-based reservations outside dynamic pools**: A second client (`client2`) presents a fixed throwaway DUID-LL and receives an exact reserved IA_NA address and an exact reserved `/56` IA_PD prefix, both strictly outside the dynamic pools (`reservations-out-of-pool: true`).
5. **Lease persistence across server restart and renewal**: Both IA_NA and IA_PD leases are stored in `/var/lib/kea/kea-leases6.csv` on the `kea_leases` Docker volume and survive a Kea server container restart and client lease renewal without address or prefix drift.
6. **Clean teardown and reproducibility**: Wiping containers and volumes (`make clean`) and bringing the stack back up (`make up`) reproduces dynamic allocation, downstream reachability, and reserved delegation cleanly from scratch.

---

## Topology

All three containers attach solely to a single isolated IPv6-enabled Docker bridge network (`dhcpv6_lab`, `2001:db8:1:1::/64`). No host ports are published (`ports:` is omitted everywhere); all inspection and testing run through `docker exec`.

```text
               Isolated Docker IPv6 Bridge: dhcpv6_lab
                  Subnet: 2001:db8:1:1::/64
                  Gateway: 2001:db8:1:1::1
    +-----------------------+-----------------------+
    |                       |                       |
   eth0                    eth0                    eth0
2001:db8:1:1::10/64    dynamic IA_NA           reserved IA_NA
(static)               2001:db8:1:1::100-1ff   2001:db8:1:1::50
+------------------+   +------------------+    +------------------+
|  kea-pd-server   |   |  kea-pd-client1  |    |  kea-pd-client2  |
|  (service: kea)  |   |  (dynamic CPE)   |    |  (reserved CPE)  |
|  ISC Kea 2.6.2   |   |  dhclient -6     |    |  dhclient -6     |
|                  |   |  -N -P           |    |  -N -P (DUID)    |
|  Volume:         |   +--------+---------+    +--------+---------+
|  kea_leases ->   |            |                       |
|  /var/lib/kea    |          lan0                    lan0
+------------------+       (dummy)                 (dummy)
                       <dyn-/56>::1/64       2001:db8:10:8000::1/64
                     (from 2001:db8:10::/49) (from 2001:db8:10:8000::/56)
```

| Service | Container Name | Role | Network | Extra Capabilities | Published Ports |
| --- | --- | --- | --- | --- | --- |
| `kea` | `kea-pd-server` | ISC Kea DHCPv6 server | `dhcpv6_lab` | None | None |
| `client1` | `kea-pd-client1` | Dynamic IA_NA + IA_PD client | `dhcpv6_lab` | `NET_ADMIN` | None |
| `client2` | `kea-pd-client2` | DUID-reserved IA_NA + IA_PD client | `dhcpv6_lab` | `NET_ADMIN` | None |

> **Security posture**: `privileged: true` is never used. Clients receive only `cap_add: [NET_ADMIN]` (plus `net.ipv6.conf.all.forwarding=1` so `client1` can forward traffic from `eth0` to `lan0`) so `ip` and `dhclient6-script.sh` can manage interface addresses, the downstream `lan0` dummy interface, and the test route. `kea` runs with zero extra capabilities (`CapAdd=[]`).

---

## Image and Client Choices

- **DHCPv6 server — Official ISC Kea image (`docker.cloudsmith.io/isc/docker/kea-dhcp6:2.6.2`)**: Pinned to an explicit release tag (`2.6.2`, never `:latest`) so configuration syntax, hook behavior, and lease CSV format remain reproducible over time.
- **DHCPv6 clients — Pinned Ubuntu 24.04 image (`kea-dhcpv6-pd-lab-client:ubuntu-24.04`)**: Built from `FROM ubuntu:24.04` in `client/Dockerfile` with `isc-dhcp-client`, `iproute2`, and `iputils-ping`.
- **Why ISC `dhclient -6`?** `dhclient -6 -N -P` requests both an IA_NA address (`-N`) and an IA_PD delegated prefix (`-P`) in one standard Solicit/Advertise/Request/Reply transaction, supports deterministic DUID overrides via `send dhcp6.client-id ...;`, and invokes a clean shell hook (`client/dhclient6-script.sh`) on `BOUND6`, `RENEW6`, `REBIND6`, `EXPIRE6`, and `RELEASE6` to configure `eth0` and derive `<prefix>1/64` on `lan0`.

---

## Addressing Plan

All addresses and prefixes use RFC 3849 IPv6 documentation space (`2001:db8::/32`).

| Purpose | Prefix / Range | Details |
| --- | --- | --- |
| Lab link subnet (`dhcpv6_lab`) | `2001:db8:1:1::/64` | Isolated IPv6 bridge; Docker gateway `2001:db8:1:1::1` |
| Kea server (`kea-pd-server`) | `2001:db8:1:1::10/64` | Static address on `eth0` |
| Dynamic IA_NA pool | `2001:db8:1:1::100` – `2001:db8:1:1::1ff` | 256 host addresses for dynamic clients (`client1`) |
| Reserved IA_NA address (`client2`) | `2001:db8:1:1::50` | Fixed host address outside the dynamic IA_NA pool |
| Documented IA_PD supernet | `2001:db8:10::/48` | Split at `/49` into dynamic and reserved halves; delegates `/56` prefixes |
| Dynamic IA_PD pool | `2001:db8:10::/49` (`delegated-len: 56`) | Yields `2001:db8:10::/56` through `2001:db8:10:7f00::/56` (128 `/56` prefixes) |
| Reserved IA_PD range | `2001:db8:10:8000::/49` | Reserved half (`2001:db8:10:8000::/56` through `2001:db8:10:ff00::/56`) |
| Reserved IA_PD prefix (`client2`) | `2001:db8:10:8000::/56` | Assigned to `client2`; configures `2001:db8:10:8000::1/64` on `lan0` |

### Client Assignments

- **`client1` (`kea-pd-client1`, dynamic)**:
  - Uses an auto-generated DUID persisted in `/var/lib/dhcp/dhclient6.leases`.
  - Receives a dynamic IA_NA address from `2001:db8:1:1::100`–`2001:db8:1:1::1ff` configured as `/128` on `eth0` (e.g., `2001:db8:1:1::100/128`, with the on-link `2001:db8:1:1::/64 dev eth0` route preserved).
  - Receives a dynamic `/56` IA_PD prefix from `2001:db8:10::/49` (e.g., `2001:db8:10::/56`) and configures `<prefix>1/64` (e.g., `2001:db8:10::1/64`) on `lan0`.
- **`client2` (`kea-pd-client2`, reserved by DUID)**:
  - Sends fixed throwaway DUID-LL: `00:03:00:01:02:00:00:00:00:02`.
  - Receives reserved IA_NA address `2001:db8:1:1::50` configured as `/128` on `eth0`.
  - Receives reserved IA_PD prefix `2001:db8:10:8000::/56` and configures `2001:db8:10:8000::1/64` on `lan0`.

### Why Reserved Values Sit Outside the Dynamic Pools

Both `client2`'s reserved IA_NA address (`2001:db8:1:1::50`) and reserved IA_PD prefix (`2001:db8:10:8000::/56`) sit strictly outside the dynamic pools (`2001:db8:1:1::100`–`::1ff` and `2001:db8:10::/49`):

- **Zero collision risk**: Dynamic allocations can never accidentally hand out a reserved customer address or prefix before the reserved client comes online.
- **No dynamic pool exhaustion**: Static assignments do not carve holes out of the dynamic range.
- **Kea `reservations-in-subnet: true` + `reservations-out-of-pool: true`**: Enabling `reservations-out-of-pool: true` tells Kea that host reservations never overlap with dynamic pools, allowing Kea to skip per-allocation reservation scans when leasing from dynamic pools and keeping subnet accounting clean.

### Lease Database and Shortened Lab Timers

Kea uses the `memfile` backend writing to `/var/lib/kea/kea-leases6.csv` (`persist: true`), backed by the named Docker volume `kea_leases`, and exposes a local Unix control socket at `/run/kea/control_socket_6`. In `kea-leases6.csv`, `lease_type=0` records IA_NA (`/128`) host leases and `lease_type=2` records IA_PD (`/56`) delegated-prefix leases. Lifetimes are intentionally shortened for fast lab testing:

- `renew-timer`: `60` seconds
- `rebind-timer`: `120` seconds
- `preferred-lifetime`: `300` seconds
- `valid-lifetime`: `600` seconds

---

## Repository Layout

```text
.
├── docker-compose.yml              # Isolated IPv6 network, Kea server, client1, client2, kea_leases volume
├── Makefile                        # Lifecycle & test targets (up, down, test, status, clean)
├── kea/
│   └── kea-dhcp6.conf              # ISC Kea DHCPv6 config (pools, IA_PD, DUID reservation, memfile)
├── client/
│   ├── Dockerfile                  # Pinned ubuntu:24.04 client image with isc-dhcp-client & iproute2
│   ├── dhclient6-dynamic.conf      # Dynamic client1 dhclient6 config
│   ├── dhclient6-reserved.conf     # Reserved client2 dhclient6 config with fixed DUID-LL
│   ├── dhclient6-script.sh         # Lease hook configuring eth0 IA_NA and lan0 <prefix>1/64
│   ├── entrypoint.sh               # Flushes Docker auto-assigned IPv6, creates lan0 dummy, runs dhclient -6
│   └── renew-dhcp6.sh              # Triggers non-releasing DHCPv6 Rebind preserving client lease state
├── tests/
│   └── run-tests.sh                # Automated 6-check end-to-end verification suite
├── docs/
│   └── test-transcript.txt         # Captured full passing transcript of `make test`
├── README.md                       # Lab documentation
└── narration.txt                   # Plain-spoken walkthrough for narrated demo
```

---

## How to Run

### Prerequisites

- Docker Engine with Docker Compose v2 (`docker compose`) and IPv6 bridge support enabled
- `make` and `bash`

### Commands

| Command | Description |
| --- | --- |
| `make up` | Builds the pinned client image if needed and starts `kea`, `client1`, and `client2`. |
| `make test` | Runs the full 6-check automated verification suite (`tests/run-tests.sh`). Safe to run repeatedly. |
| `make status` | Displays container status, `eth0`/`lan0` IPv6 addresses on both clients, and `/var/lib/kea/kea-leases6.csv`. |
| `make down` | Stops and removes containers while preserving the `kea_leases` volume. |
| `make clean` | Tears down containers, networks, and volumes (`docker compose down -v --remove-orphans`) and removes local temporary artifacts. |

### Quick Start

```bash
make up
make status
make test
make clean
```

---

## Expected Test Results (`make test`)

Running `make test` executes `tests/run-tests.sh` with hard assertions and exits non-zero on any failure. A full captured run is saved in [`docs/test-transcript.txt`](docs/test-transcript.txt).

| Check | What Is Verified | Expected Result |
| --- | --- | --- |
| **Check 1: Server health and configuration** | `kea-pd-server` is running; `kea-dhcp6 -t /etc/kea/kea-dhcp6.conf` succeeds; Kea is actively listening for DHCPv6; `docker inspect` confirms zero published host ports and `Privileged=false` across all containers. | `PASS` |
| **Check 2: Dynamic client IA_NA** | `client1` completes Solicit/Advertise/Request/Reply and configures a global IPv6 address on `eth0` strictly within `2001:db8:1:1::100`–`2001:db8:1:1::1ff`. | `PASS` |
| **Check 3: Dynamic client IA_PD (centerpiece)** | `client1` receives a `/56` prefix from `2001:db8:10::/49`; the exact prefix appears as a PD lease in `/var/lib/kea/kea-leases6.csv`; `<prefix>1/64` is configured on `client1`'s `lan0`; `ping6` from `client2` (routed via `client1`'s IA_NA address) to `client1`'s `lan0` address succeeds. | `PASS` |
| **Check 4: Reserved client (DUID)** | `client2` (`00:03:00:01:02:00:00:00:00:02`) receives verbatim `2001:db8:1:1::50` on `eth0` and verbatim `2001:db8:10:8000::/56` in Kea leases and on `lan0` (`2001:db8:10:8000::1/64`); asserts neither value falls inside the dynamic pools. | `PASS` |
| **Check 5: Lease persistence and renewal** | `/var/lib/kea/kea-leases6.csv` holds IA_NA (`lease_type=0`) and IA_PD (`lease_type=2`) entries for both clients; restarting `kea-pd-server` (preserving `kea_leases` and server-id) and triggering a non-releasing renewal/rebind on `client1` (`renew-dhcp6.sh`) advances the lease `expire` timestamp while keeping the exact same IA_NA address and delegated prefix on `client1` and the reserved values on `client2`. | `PASS` |
| **Check 6: Clean teardown and reproducibility** | `make clean && make up` wipes containers, network, and the `kea_leases` volume, then recreates the stack cleanly from scratch and re-verifies Checks 2, 3, and 4 (`Check 6a`, `6b`, `6c`) end-to-end (`9 passed, 0 failed`). | `PASS` |

---

## Honest Limits

This repository is a focused protocol and configuration lab, not a production ISP deployment:

- **Single Kea server in containers**: Runs one `kea-dhcp6` container rather than a production Kea High Availability (HA) active/standby or load-balancing pair.
- **No DHCPv6 relay agents or real CPE router**: Clients sit directly on the same Layer 2 bridge as Kea without a DHCPv6 relay (`ff02::1:2` -> unicast relay-forward/relay-reply), and each client container stands in for a CPE router by configuring a `/64` on a dummy `lan0` interface rather than running Router Advertisements (`radvd`) to physical LAN hosts.
- **No dynamic routing protocol for delegated prefixes**: In production, a BNG/PE router or Kea lease hook injects routes for delegated prefixes into OSPF/BGP/RIB automatically. In this lab, Check 3 installs the route to `client1`'s delegated `/56` explicitly during testing to verify end-to-end forwarding.
- **Memfile CSV lease storage**: Uses Kea's built-in `memfile` CSV database (`/var/lib/kea/kea-leases6.csv`) rather than a production SQL lease backend (PostgreSQL or MySQL).
- **Shortened lab lifetimes**: Timers (`60s` renew / `120s` rebind / `300s` preferred / `600s` valid) are intentionally brief so renewals and expirations can be exercised quickly, whereas production deployments typically use hours or days.

---

## Credentials and Test Identifiers

There are **no real credentials, secrets, API keys, or production identifiers** anywhere in this repository. All static identifiers are throwaway, documented lab fixtures stated verbatim:

- **Client 2 fixed DUID-LL**: `00:03:00:01:02:00:00:00:00:02`
- **Documentation-only IPv6 space (RFC 3849)**: `2001:db8::/32` (`2001:db8:1:1::/64` link subnet and `2001:db8:10::/48` prefix-delegation space)
