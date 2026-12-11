# Kea 3.0.0 DHCPv4 High Availability (`hot-standby`) Lab

A self-contained, reproducible Docker Compose lab demonstrating two ISC Kea 3.0.0 DHCPv4 servers (`kea-primary` and `kea-standby`) running in `hot-standby` High Availability (HA) mode with real `isc-dhcp-client` (`dhclient`) clients on an isolated Layer 2 bridge network.

## What This Lab Proves

1. **Healthy HA pairing**: Both `kea-primary` and `kea-standby` start cleanly, exchange heartbeats over Kea's built-in HTTP HA channel, and converge to `hot-standby` (`in-touch: true`), with `kea-primary` serving scope `["kea-primary"]` and `kea-standby` holding `[]`.
2. **Real-time lease synchronization**: When `client1` acquires a DHCPv4 lease via a full DORA exchange from `kea-primary`, the exact same active lease entry is replicated synchronously to `kea-standby` even though `kea-standby` never answers the client.
3. **Automatic failover without double-issuing**: When `kea-primary` is abruptly killed (`docker compose kill kea-primary`), `kea-standby` detects the outage, enters `partner-down`, assumes scope `["kea-primary"]`, issues a distinct pool address to `client2` (no collision with `client1`), and honors/renews `client1`'s existing lease.
4. **Recovery and bulk lease re-synchronization**: When `kea-primary` is restarted (`docker compose start kea-primary`), both partners return to `hot-standby` and `kea-primary` pulls back the outage-issued `client2` lease so both servers hold identical lease databases.
5. **Clean teardown and reproducibility**: Running a full reset (`make clean && make up`) wipes the lease volumes to `0` leases and cleanly reproduces healthy pairing, fresh lease allocation, and lease sync from scratch.

## Topology Summary

```text
                +----------------------------------------------------------+
                |  Shared L2 Bridge: dhcp_lab_net (172.28.10.0/24)         |
                |  Gateway: 172.28.10.1 | Docker IPAM: 172.28.10.224/27    |
                |  DHCPv4 Pool: 172.28.10.100 - 172.28.10.120              |
                |  Zero published host ports                               |
                +----+-----------+-----------+-----------+------------+----+
                     |           |           |           |            |
           .11       |   .12     |   .20     |  DHCP     |   DHCP     |
      +--------------+   +-------+   +-------+   +-------+    +-------+
      | kea-primary  |   | kea-  |   | lab-  |   |client1|    |client2|
      | (primary)    |   |standby|   | ctl   |   |(real  |    |(real  |
      | :67/udp DHCP |   |:67/udp|   |(curl, |   |dhclient)   |dhclient)
      | :8000 API    |   |:8000  |   | jq)   |   +-------+    +-------+
      | :8001 HA     |   |:8001  |   +-------+
      +--------------+   +-------+
```

### Pinned Images & Components

| Service | Image | Fixed IP / Address Source | Capabilities | Purpose |
| --- | --- | --- | --- | --- |
| `kea-primary` | `docker.cloudsmith.io/isc/docker/kea-dhcp4:3.0.0` | `172.28.10.11` | `NET_RAW`, `NET_ADMIN` | Active primary DHCPv4 server (`memfile` leases on volume `kea_primary_leases`) |
| `kea-standby` | `docker.cloudsmith.io/isc/docker/kea-dhcp4:3.0.0` | `172.28.10.12` | `NET_RAW`, `NET_ADMIN` | Passive hot-standby DHCPv4 partner (`memfile` leases on volume `kea_standby_leases`) |
| `lab-ctl` | `kea-dhcp-ha-lab-client:bookworm` (`debian:bookworm-slim`) | `172.28.10.20` | *(none)* | In-network control/inspection container (`curl`, `jq`) querying Kea HTTP APIs |
| `client1` | `kea-dhcp-ha-lab-client:bookworm` (`debian:bookworm-slim`) | DHCP (`172.28.10.100–120`) | `NET_RAW`, `NET_ADMIN` | Real `isc-dhcp-client` (`dhclient`) for initial lease, sync, and failover renewal tests |
| `client2` | `kea-dhcp-ha-lab-client:bookworm` (`debian:bookworm-slim`) | DHCP (`172.28.10.100–120`) | `NET_RAW`, `NET_ADMIN` | Real `isc-dhcp-client` (`dhclient`) for new lease allocation during failover |

Key architectural choices:

- **Built-in Kea 3.0 HTTP control socket (`:8000`) + dedicated HA listener (`:8001`) — no `kea-ctrl-agent` sidecar**: Kea 3.0.0 embeds native HTTP `control-sockets` directly inside `kea-dhcp4` (configured on `0.0.0.0:8000` alongside the local Unix socket `/var/run/kea/kea4-ctrl-socket`). In addition, `libdhcp_ha.so` runs with `multi-threading.http-dedicated-listener: true` (4 listener threads, 4 client threads) on port `8001` (`http://172.28.10.11:8001/` and `http://172.28.10.12:8001/`) for peer-to-peer HA traffic. Because both the management control API and HA peer transport are handled natively by `kea-dhcp4`, no separate `kea-ctrl-agent` sidecar container is required.
- **One shared L2 bridge (`dhcp_lab_net`) — no DHCP relay agent needed**: All five containers attach to a single Docker Compose bridge network (`172.28.10.0/24`, gateway `172.28.10.1`). Because `client1`, `client2`, `kea-primary`, and `kea-standby` share the same Layer 2 broadcast domain and Kea binds raw sockets on `eth0` (`"dhcp-socket-type": "raw"`), client `DHCPDISCOVER` and `DHCPREQUEST` broadcasts (`255.255.255.255:67`) reach both Kea servers directly. **No DHCP relay agent (`dhcrelay` / IP helper) is needed.**
- **Non-overlapping address plan**: Docker IPAM auto-allocation is confined to `172.28.10.224/27`, static lab services sit at `.11`, `.12`, and `.20`, and Kea's DHCPv4 pool spans `172.28.10.100 - 172.28.10.120` (advertising router and DNS server `172.28.10.1`). During tests, `client1` and `client2` flush `eth0` before invoking `dhclient` so their active interface address comes strictly from Kea.
- **Lease timers**: `valid-lifetime: 120` seconds, `renew-timer: 30` seconds, `rebind-timer: 60` seconds. Leases persist in CSV `memfile` format at `/var/lib/kea/kea-leases4.csv` (`lfc-interval: 1800`) inside named Docker volumes.
- **Minimal privileges and zero published host ports**: Only `cap_add: [NET_RAW, NET_ADMIN]` is granted to containers that send/receive raw DHCP packets or configure `eth0` — `privileged: true` is never used. No service defines `ports:`, so **zero ports are published on the host**; all control API queries run from `lab-ctl` inside `dhcp_lab_net`.

## HA Mode and Timers

Both servers are configured identically in [`config/kea-primary/kea-dhcp4.conf`](config/kea-primary/kea-dhcp4.conf) and [`config/kea-standby/kea-dhcp4.conf`](config/kea-standby/kea-dhcp4.conf) except for `server-tag` and `this-server-name`.

- **Mode**: `hot-standby` with `"auto-failover": true` on both peers (`kea-primary` as `primary`, `kea-standby` as `standby`). Under healthy operation, `kea-primary` serves the entire pool (scope `["kea-primary"]`), while `kea-standby` serves no clients (scope `[]`) and maintains a live copy of the lease database.
- **Peer endpoints**: `http://172.28.10.11:8001/` and `http://172.28.10.12:8001/` over the shared `dhcp_lab_net` bridge.

| Parameter | Lab Value | Why Chosen |
| --- | --- | --- |
| `heartbeat-delay` | `2000` ms | Sends heartbeats every 2 seconds (vs. 10s default) so outages and recoveries are detected promptly in lab runs. |
| `max-response-delay` | `6000` ms | Declares communication interrupted after 6 seconds of missed responses (3x `heartbeat-delay`, vs. 60s default), keeping failover deterministic and fast (~6s) without tripping on minor scheduling jitter. |
| `max-ack-delay` | `2000` ms | Bounds how long a client's DHCP `secs` elapsed time must wait before counting toward unacked-client failover evaluation (vs. 10s default). |
| `max-unacked-clients` | `0` | Transitions immediately to `partner-down` as soon as `max-response-delay` elapses, rather than waiting for additional clients to fail renewal first. Ideal for a two-client lab; production networks generally use a non-zero value. |
| `sync-timeout` | `10000` ms | Caps bulk lease sync HTTP requests at 10 seconds (vs. 60s default) — generous for a small lab lease table while failing fast on errors. |
| `send-lease-updates` | `true` | Enables real-time synchronous lease replication from the active server to its partner on every allocation/renewal. |
| `sync-leases` | `true` | Enables automatic bulk lease database synchronization when a partner starts up or returns from downtime. |

## How Lease Sync Works in Kea HA

Per the ISC Kea Administrator Reference Manual (ARM), Kea HA relies on two hook libraries loaded into `kea-dhcp4`: `libdhcp_lease_cmds.so` (which exposes lease query/mutation commands) and `libdhcp_ha.so` (which drives the HA state machine, heartbeats, and replication).

1. **Real-time lease updates (`send-lease-updates: true`)**: Whenever the active server allocates, renews, or deletes a lease while in `hot-standby`, `libdhcp_ha.so` sends a synchronous `lease4-update` (or `lease4-del`) command to its partner's dedicated HA HTTP listener (`:8001`) *before* transmitting `DHCPACK` to the client. By the time the client receives confirmation, the standby already holds the identical lease record. When the active server is in `partner-down` (partner unreachable), real-time updates are skipped (incrementing `unsent-update-count`) so DHCP service continues uninterrupted.
2. **Bulk lease synchronization (`sync-leases: true`)**: When a partner starts up or restarts after downtime, it walks the Kea HA recovery state machine:
   - **`waiting`**: Contacts the surviving partner via `ha-heartbeat` and learns that a sync is needed.
   - **`syncing`**: Runs the bulk synchronization process (equivalent to the `ha-sync` command), fetching active leases in pages from the surviving partner using `lease4-get-page` and merging them into its local `memfile` database.
   - **`ready`**: Signals to the partner that its lease database is caught up.
   - **`hot-standby`**: Both servers return to steady-state `hot-standby` — `kea-primary` reclaims scope `["kea-primary"]` and `kea-standby` drops back to `[]`.

## How to Run

### Using `make`

```bash
make up      # Build client/lab-ctl image and start all 5 containers in the background
make status  # Show docker compose ps and query status-get on both Kea servers via lab-ctl
make test    # Run the automated 6-check verification suite (./tests/run-tests.sh)
make down    # Stop and remove containers and network (preserves named lease volumes)
make clean   # Full reset: stop containers, delete lease volumes, and clean temp artifacts
```

### Without `make` (direct `docker compose` equivalents)

`./tests/run-tests.sh` automatically detects if `make` is not installed and runs the exact `Makefile` commands directly. You can also run each step manually:

```bash
# Equivalent to: make up
docker compose up -d --build

# Equivalent to: make status
docker compose ps
docker compose exec -T lab-ctl curl -sf -X POST -H "Content-Type: application/json" \
  -d '{"command":"status-get"}' http://172.28.10.11:8000/ | docker compose exec -T lab-ctl jq '.[0].arguments."high-availability"'
docker compose exec -T lab-ctl curl -sf -X POST -H "Content-Type: application/json" \
  -d '{"command":"status-get"}' http://172.28.10.12:8000/ | docker compose exec -T lab-ctl jq '.[0].arguments."high-availability"'

# Equivalent to: make test
./tests/run-tests.sh

# Equivalent to: make down
docker compose down --remove-orphans

# Equivalent to: make clean
docker compose down -v --remove-orphans
```

## Expected Results per Check

Running `./tests/run-tests.sh` executes 6 automated checks (13 assertions/checkpoints total). A complete passing run is captured in [`tests/transcript.txt`](tests/transcript.txt).

| Check | What Is Tested | Expected & Observed Outcome (from [`tests/transcript.txt`](tests/transcript.txt)) |
| --- | --- | --- |
| **Check 1 — Pair healthy** | All services start; query `status-get` and `ha-heartbeat` on `172.28.10.11:8000` and `172.28.10.12:8000`. | Both servers converge to `"state": "hot-standby"` with `"in-touch": true` in **1s**. `kea-primary` holds scopes `["kea-primary"]`; `kea-standby` holds `[]`. |
| **Check 2 — Lease served** | Flush `eth0` on `client1` and run real `dhclient -v -1`. | Full DORA exchange completes with `kea-primary` (`172.28.10.11`). `client1` receives `172.28.10.100` (`DHCPACK of 172.28.10.100 from 172.28.10.11`), verified on `eth0`, in `/var/lib/dhcp/dhclient.leases` (`dhcp-server-identifier 172.28.10.11`, lease time `120s`), and in `kea-primary` `DHCP4_LEASE_ALLOC`/`DHCPACK` logs. |
| **Check 3 — Lease sync (part 1)** | Query `lease4-get` (`172.28.10.100`) and `lease4-get-all` on both servers. | Both `kea-primary` and non-answering `kea-standby` return `"result": 0` with the exact same active lease (`"ip-address": "172.28.10.100"`, `"state": 0`, matching `hw-address` and `cltt`). |
| **Check 4 — Failover (part 2)** | Hard-kill `kea-primary` (`docker compose kill kea-primary`), wait for failover, lease `client2`, and renew `client1`. | **4a**: `kea-standby` detects `"communication-interrupted": true`, enters `"state": "partner-down"` with scope `["kea-primary"]` in **6s** (within 25s bound).<br>**4b**: `client2` receives `172.28.10.101` from `kea-standby` (`172.28.10.12`), proving no double-issue (`172.28.10.101 != 172.28.10.100`).<br>**4c**: `kea-standby` still holds `client1`'s lease via `lease4-get` and honors `client1`'s renewal with `DHCPACK of 172.28.10.100 from 172.28.10.12`, updating `dhcp-server-identifier` to `172.28.10.12` while `client1` keeps `172.28.10.100`. |
| **Check 5 — Recovery** | Restart `kea-primary` (`docker compose start kea-primary`), wait for convergence, compare full lease tables. | Pair converges back to `"state": "hot-standby"` (`in-touch: true`) in **3s**, with `kea-primary` reclaiming `["kea-primary"]` and `kea-standby` returning to `[]`. Both `172.28.10.100` (`client1`) and outage-issued `172.28.10.101` (`client2`) exist identically on both servers. |
| **Check 6 — Clean teardown and reproducibility** | Run full `clean` + `up`, verify empty lease DBs, and reproduce Checks 1–3 from scratch. | Both servers converge to `"hot-standby"` (**0s** once up) with **0** leases in `lease4-get-all`. Fresh `client1` lease (`172.28.10.100` from `kea-primary`) and real-time sync to `kea-standby` pass cleanly (`ALL 6 CHECKS PASSED (13 assertions/checkpoints passed)`). |

## Honest Limits

- **One shared Docker bridge is not two server rooms**: Every container runs on a single host bridge (`dhcp_lab_net`). Killing `kea-primary` demonstrates a clean *dead-partner* failover, not a network partition (split-brain) where both servers remain alive and reachable by clients while cut off from each other. A partitioned partner behaves very differently from a dead one, and Kea's split-brain protections are only exercised here for the dead-partner case.
- **Lab timers are not production defaults**: The short lease lifetime (`valid-lifetime: 120s`, `renew-timer: 30s`, `rebind-timer: 60s`) and aggressive HA timers (`heartbeat-delay: 2000ms`, `max-response-delay: 6000ms`, `max-ack-delay: 2000ms`, `max-unacked-clients: 0`) are tuned for rapid, deterministic testing. Production deployments typically use much longer lease lifetimes, larger heartbeat/response delays, and a non-zero `max-unacked-clients` value to avoid unnecessary failover during brief link blips.
- **DHCPv4 only**: This lab tests `kea-dhcp4` exclusively. DHCPv6 (`kea-dhcp6`) HA is out of scope.
- **Client retry/renewal behavior and Kea lease-reuse caching**: Actual client failover experience depends on the DHCP client implementation's retry backoff and renewal state machine (`isc-dhcp-client` / `dhclient` 4.4.3-P1 here; other OS clients behave differently). In addition, Kea enables lease-reuse caching by default (`cache-threshold: 0.25`, i.e., 25% of `valid-lifetime`). When `client1` renews early during Check 4c (~17s into its 120s lease), Kea serves the cached remaining lifetime (`103s` in [`tests/transcript.txt`](tests/transcript.txt)) rather than resetting the full `120s` clock.

## Security & Credentials Note

**No credentials, tokens, or password-shaped values exist anywhere in this repository or its lab configurations.** The Kea HTTP control sockets (`:8000`) and dedicated HA peer listeners (`:8001`) are unauthenticated intentionally because they are isolated on the private Docker Compose bridge network (`dhcp_lab_net`) with zero published host ports.

In production environments, always secure both the Kea control API and the HA peer communication channel with mutual TLS (client certificates) and/or HTTP basic authentication, and place HA/control traffic on a dedicated management network segment.
