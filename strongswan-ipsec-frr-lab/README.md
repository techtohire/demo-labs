# strongSwan IPsec + FRRouting Dual-Tunnel Failover Lab

A self-contained Docker Compose lab demonstrating route-based **IKEv2 / IPsec** site-to-site **tunnel failover** and automatic failback across two independent transit paths using **strongSwan** (`swanctl` / VICI), Linux kernel **XFRM interfaces**, and **FRRouting** (`zebra` + `staticd`) floating static routes.

## Architecture Overview

Two private RFC 1918 site LANs (`site_a_lan` and `site_b_lan`) are connected through two gateway containers (`gw-a` and `gw-b`) across two isolated Docker transit bridges (`transit_1` and `transit_2`). Each gateway establishes two parallel RFC 7296 **IKEv2** tunnels bound to Linux **XFRM interfaces**:

- **Primary tunnel (`ike-transit1` / `child-transit1`)** over `transit_1`, bound to `xfrm1` (`if_id 101` / `0x65`), preferred in FRR with administrative distance **10**.
- **Standby tunnel (`ike-transit2` / `child-transit2`)** over `transit_2`, bound to `xfrm2` (`if_id 102` / `0x66`), held in reserve in FRR with administrative distance **20**.

All four Docker networks are configured with `internal: true` and `.254` IPAM gateways (preventing `.1` collisions with `gw-a` and `gw-b`). Zero host ports are published.

```text
                           +-----------------------------------------------+
                           |         transit_1  (172.16.1.0/24)            |
                           |  172.16.1.1 <=== ike-transit1 ===> 172.16.1.2 |
                           |  xfrm1 (if_id 101 / 0x65, 10.255.1.1<->.2/30) |
                           |         [FRR primary route: distance 10]      |
                           +-------+-------------------------------+-------+
                                   |                               |
+-----------------+  site_a_lan  +-+-------------+   +-------------+-+  site_b_lan  +-------------------+
|   site-a-host   | 10.10.1.0/24 |     gw-a      |   |     gw-b      | 10.20.1.0/24 |    site-b-host    |
|  10.10.1.10/24  +--------------+  10.10.1.1    |   |   10.20.1.1   +--------------+   10.20.1.10/24   |
|  gw: 10.10.1.1  |              |  (Initiator)  |   |  (Responder)  |              |   gw: 10.20.1.1   |
+-----------------+              |  strongSwan   |   |  strongSwan   |              |   HTTP :8080      |
                                 |  FRR 10.4.0   |   |  FRR 10.4.0   |              | ("site-b-host ok")|
                                 +-+-------------+   +-------------+-+              +-------------------+
                                   |                               |
                           +-------+-------------------------------+-------+
                           |         transit_2  (172.16.2.0/24)            |
                           |  172.16.2.1 <=== ike-transit2 ===> 172.16.2.2 |
                           |  xfrm2 (if_id 102 / 0x66, 10.255.2.1<->.2/30) |
                           |         [FRR standby route: distance 20]      |
                           +-----------------------------------------------+
```

### Repository Structure

- `docker-compose.yml` — Four-container topology (`gw-a`, `gw-b`, `site-a-host`, `site-b-host`) and four internal bridge networks.
- `gateway/Dockerfile` — Pinned gateway image built on `quay.io/frrouting/frr:10.4.0` with strongSwan, iptables, and tcpdump.
- `gateway/entrypoint.sh` — Sets sysctls, creates `xfrm1`/`xfrm2` in `DOWN` state (MTU `1400`, IPv6 disabled), starts FRR and `charon`, and loads `swanctl.conf`.
- `gateway/xfrm-updown.sh` — strongSwan CHILD SA updown hook that toggles `xfrm1`/`xfrm2` link state to drive FRR failover and failback.
- `host/Dockerfile` & `host/entrypoint.sh` — Pinned `alpine:3.21` endpoint image; sets default route and runs BusyBox `httpd` on `site-b-host:8080`.
- `configs/strongswan.conf` — Shared `charon` tuning (DPD/retransmit timers, `install_routes = no`, VICI enabled, `stroke`/`bypass-lan` disabled).
- `configs/gw-a/swanctl.conf` & `configs/gw-b/swanctl.conf` — IKEv2 connection and CHILD SA definitions for initiator (`gw-a`) and responder (`gw-b`).
- `configs/frr/daemons` & `configs/gw-{a,b}/frr.conf` — FRR daemon enablement (`zebra`, `staticd`) and floating static routes.
- `tests/run-tests.sh` — Automated end-to-end verification suite covering port hygiene and Checks 1–6.
- `Makefile` — Convenience wrappers (`up`, `down`, `test`, `clean`).

---

## Addressing & Tunnel Plan

### RFC 1918 Networks

| Network / Link | Subnet | Purpose | Docker IPAM Gateway |
| --- | --- | --- | --- |
| `site_a_lan` | `10.10.1.0/24` | Site A private LAN (`internal: true`) | `10.10.1.254` |
| `site_b_lan` | `10.20.1.0/24` | Site B private LAN (`internal: true`) | `10.20.1.254` |
| `transit_1` | `172.16.1.0/24` | Primary transit bridge (`internal: true`) | `172.16.1.254` |
| `transit_2` | `172.16.2.0/24` | Standby transit bridge (`internal: true`) | `172.16.2.254` |
| `xfrm1` tunnel | `10.255.1.0/30` | Route-based XFRM interface (`if_id 101`, MTU `1400`) | N/A (point-to-point XFRM) |
| `xfrm2` tunnel | `10.255.2.0/30` | Route-based XFRM interface (`if_id 102`, MTU `1400`) | N/A (point-to-point XFRM) |

### Container Interfaces & Roles

| Container | Role | LAN IP | `transit_1` IP | `transit_2` IP | `xfrm1` IP | `xfrm2` IP |
| --- | --- | --- | --- | --- | --- | --- |
| `site-a-host` | Site A client (`def gw 10.10.1.1`) | `10.10.1.10/24` | — | — | — | — |
| `gw-a` | Site A gateway (IKEv2 Initiator) | `10.10.1.1/24` | `172.16.1.1/24` | `172.16.2.1/24` | `10.255.1.1/30` | `10.255.2.1/30` |
| `gw-b` | Site B gateway (IKEv2 Responder) | `10.20.1.1/24` | `172.16.1.2/24` | `172.16.2.2/24` | `10.255.1.2/30` | `10.255.2.2/30` |
| `site-b-host` | Site B server (`def gw 10.20.1.1`, HTTP `:8080`) | `10.20.1.10/24` | — | — | — | — |

### IKEv2 & CHILD SA Parameters

| Parameter | Primary Tunnel (`transit_1`) | Standby Tunnel (`transit_2`) |
| --- | --- | --- |
| IKE SA name | `ike-transit1` | `ike-transit2` |
| CHILD SA name | `child-transit1` | `child-transit2` |
| XFRM interface & `if_id` | `xfrm1` — `if_id 101` (`0x65` / `0x00000065`) | `xfrm2` — `if_id 102` (`0x66` / `0x00000066`) |
| Endpoints (`gw-a` <-> `gw-b`) | `172.16.1.1` <-> `172.16.1.2` | `172.16.2.1` <-> `172.16.2.2` |
| IKEv2 IDs (`gw-a` / `gw-b`) | `gw-a-t1` / `gw-b-t1` | `gw-a-t2` / `gw-b-t2` |
| Traffic selectors (`local_ts` / `remote_ts`) | `0.0.0.0/0` <-> `0.0.0.0/0` | `0.0.0.0/0` <-> `0.0.0.0/0` |
| IKEv2 cipher suite | `AES_GCM_16-256/PRF_HMAC_SHA2_256/MODP_2048` (`aes256gcm16-prfsha256-modp2048`) | `AES_GCM_16-256/PRF_HMAC_SHA2_256/MODP_2048` (`aes256gcm16-prfsha256-modp2048`) |
| CHILD SA ESP cipher suite | `ESP:AES_GCM_16-256` (`aes256gcm16-modp2048,aes256gcm16`) | `ESP:AES_GCM_16-256` (`aes256gcm16-modp2048,aes256gcm16`) |
| IKE / CHILD lifetimes | IKE `rekey_time=3600s`, `over_time=180s`; CHILD `rekey_time=3600s`, `life_time=3960s` | IKE `rekey_time=3600s`, `over_time=180s`; CHILD `rekey_time=3600s`, `life_time=3960s` |
| FRR administrative distance | `10` (preferred) | `20` (standby) |

> **Non-Production Lab PSK Fixtures:** Both tunnels authenticate with throwaway lab pre-shared keys in `configs/gw-{a,b}/swanctl.conf`:
> - `ike-transit1`: `LAB-ONLY-THROWAWAY-PSK-TRANSIT1-DO-NOT-USE-IN-PROD`
> - `ike-transit2`: `LAB-ONLY-THROWAWAY-PSK-TRANSIT2-DO-NOT-USE-IN-PROD`
>
> These strings exist solely as disposable local lab fixtures and must never be reused outside this isolated test environment.

### Pinned Base Images & Package Versions

| Image | Base Image | Pinned Packages |
| --- | --- | --- |
| `strongswan-ipsec-frr-lab-gateway:local` (`gateway/Dockerfile`) | `quay.io/frrouting/frr:10.4.0` | `strongswan=5.9.13-r2`, `iptables=1.8.10-r3`, `tcpdump=4.99.4-r1` (`bash=5.2.26-r0` and `iproute2=6.9.0-r0` preinstalled in base image) |
| `strongswan-ipsec-frr-lab-host:local` (`host/Dockerfile`) | `alpine:3.21` | `iputils-ping=20240905-r0`, `curl=8.14.1-r3`, `netcat-openbsd=1.226.1.1-r0`, `iproute2=6.11.0-r0`, `busybox-extras=1.37.0-r14` |

---

## Routing Preference & Failover Mechanism

### FRR Floating Static Routes

Routing is owned exclusively by **FRRouting** (`zebra` + `staticd` enabled in `configs/frr/daemons`; `install_routes = no` and `install_virtual_ip = no` in `configs/strongswan.conf` so strongSwan never inserts competing kernel routes).

Each gateway installs two floating static routes with distinct administrative distances:

- **`gw-a`** (`configs/gw-a/frr.conf`):
  ```text
  ip route 10.20.1.0/24 xfrm1 10
  ip route 10.20.1.0/24 xfrm2 20
  ```
- **`gw-b`** (`configs/gw-b/frr.conf`):
  ```text
  ip route 10.10.1.0/24 xfrm1 10
  ip route 10.10.1.0/24 xfrm2 20
  ```

At startup, `gateway/entrypoint.sh` creates `xfrm1` and `xfrm2` in the `DOWN` state with `rp_filter=0` and `disable_ipv6=1` (preventing unsolicited IPv6 Neighbor Discovery / Router Solicitation packets from polluting initial or standby ESP counters). Neither route is active in Zebra until strongSwan establishes the corresponding CHILD SA and brings its XFRM interface `UP`.

### What Detects Failure (RFC 7296 IKEv2 DPD)

Failure on `transit_1` is detected by RFC 7296 **IKEv2 Dead Peer Detection (DPD)** using fast lab timers:

- `dpd_delay = 3s` — sends IKEv2 INFORMATIONAL liveness probes after 3 seconds of tunnel idle time.
- `retransmit_tries = 2`, `retransmit_timeout = 1.0`, `retransmit_base = 1.0` (in `configs/strongswan.conf`) — bounds unacknowledged DPD retransmission timeout to a few seconds.
- `mobike = no` — prevents IKEv2 from migrating `ike-transit1` onto `transit_2`'s IP address when `transit_1` drops.
- `unique = replace` — replaces stale SAs cleanly on reconnect.
- `gw-a` (initiator): `start_action = start`, `keyingtries = 0` (infinite retries), `dpd_action = restart`, `close_action = restart`, plus `retry_initiate_interval = 3` in `configs/strongswan.conf` so `gw-a` keeps probing `172.16.1.2` while `transit_1` is down.
- `gw-b` (responder): `start_action = none`, `dpd_action = clear`, `close_action = clear`, so `gw-b` clears its dead `ike-transit1`/`child-transit1` SA without fighting the initiator.

### What Moves the Traffic (XFRM Updown Hook -> FRR Zebra)

1. **Normal state:** Both `child-transit1` and `child-transit2` are `INSTALLED`, so `xfrm-updown.sh` has brought both `xfrm1` and `xfrm2` `UP`. FRR selects `xfrm1` (distance `10`, `S>*`) as the active route and keeps `xfrm2` (distance `20`, `S`) in standby.
2. **Failover on `transit_1` outage:** When DPD declares `ike-transit1` dead on each gateway, strongSwan tears down `child-transit1` and invokes `/usr/local/sbin/xfrm-updown.sh` with `PLUTO_VERB=down-client`. The hook checks `ip xfrm state show` for `if_id 0x00000065` (ensuring no replacement SA exists during rekey/replace overlap, where `> 2` XFRM states would be present) and executes `ip link set dev xfrm1 down`. FRR Zebra immediately receives the netlink link-down event, withdraws the distance-10 route, and activates the distance-20 route via `xfrm2` (`S>*`). Traffic flows through `child-transit2` (`ESP` over `transit_2`).
3. **Automatic failback on path restore:** Once `transit_1` comes back up, `gw-a` (`keyingtries = 0`, `dpd_action = restart`, `retry_initiate_interval = 3`) automatically re-establishes `ike-transit1` and installs a fresh `child-transit1` with `gw-b`. On `PLUTO_VERB=up-client`, `xfrm-updown.sh` runs `ip link set dev xfrm1 up` on both gateways. FRR Zebra detects `xfrm1` link-up and restores the distance-10 route as `best`, returning `xfrm2` to idle standby.

### Fault Injection & Path Restoration Commands

Never hardcode Docker interface names (`eth0`/`eth1`/`eth2`), as attachment order can vary. Dynamically resolve `gw-a`'s `transit_1` interface by its `172.16.1.1/24` address:

```bash
# Discover gw-a's transit_1 interface dynamically
T1_IF=$(docker exec gw-a ip -o -4 addr show to 172.16.1.1/24 | awk '{print $2; exit}')

# Inject primary transit_1 link failure
docker exec gw-a ip link set dev "$T1_IF" down

# Restore primary transit_1 link
docker exec gw-a ip link set dev "$T1_IF" up
```

---

## How to Run

No host ports are published by any container; all inspection and testing is executed inside the containers via `docker exec` / `docker compose exec`.

### Using `make`

```bash
make up      # Build gateway & host images and start all 4 containers
make test    # Run the full automated verification suite (./tests/run-tests.sh)
make down    # Stop and remove containers, networks, and anonymous volumes
make clean   # Full teardown including locally built images
```

### Without `make` (Direct `docker compose` Equivalents)

If `make` is not installed on the host, run the exact commands directly:

```bash
# Equivalent to: make up
docker compose build gw-a site-a-host
docker compose up -d

# Equivalent to: make test
./tests/run-tests.sh

# Equivalent to: make down
docker compose down -v --remove-orphans

# Equivalent to: make clean
docker compose down -v --remove-orphans --rmi local
```

### Manual Verification Commands

```bash
# Inspect IKEv2 IKE SAs, CHILD SAs, cipher suites, if_id, and ESP packet/byte counters
docker exec gw-a swanctl --list-sas
docker exec gw-b swanctl --list-sas

# Inspect FRR routing tables and administrative distances
docker exec gw-a vtysh -c "show ip route"
docker exec gw-b vtysh -c "show ip route"
docker exec gw-a vtysh -c "show ip route 10.20.1.0/24"
docker exec gw-b vtysh -c "show ip route 10.10.1.0/24"

# Send ICMP and HTTP/TCP traffic end-to-end across the active tunnel
docker exec site-a-host ping -c 4 10.20.1.10
docker exec site-a-host curl -sf http://10.20.1.10:8080/
```

---

## Test Evidence Explained

`./tests/run-tests.sh` executes a host-port hygiene check followed by 6 automated verification stages (including 3 reproducibility sub-checks inside Check 6). In the verified live run, the suite exited with code **`0`** (`PASS=10, FAIL=0`).

### Summary of Observed Results

| Check | Result | Observed Evidence |
| --- | --- | --- |
| **Hygiene: Zero published host ports** | PASS | `docker inspect` confirmed empty `HostConfig.PortBindings` across `gw-a`, `gw-b`, `site-a-host`, and `site-b-host`. |
| **Check 1: Tunnels ESTABLISHED + 0 counters** | PASS | Both `ike-transit1`/`child-transit1` (`if_id 0x65`) and `ike-transit2`/`child-transit2` (`if_id 0x66`) were `ESTABLISHED`/`INSTALLED` (`AES_GCM_16-256/PRF_HMAC_SHA2_256/MODP_2048`, `ESP:AES_GCM_16-256`) on `gw-a` and `gw-b`, all at `in=0B/0pkts, out=0B/0pkts`. |
| **Check 2: FRR preferred routing (`xfrm1`)** | PASS | `gw-a` (`10.20.1.0/24`) and `gw-b` (`10.10.1.0/24`) both installed `xfrm1` (distance `10`, `S>*` / `best`) as active and held `xfrm2` (distance `20`, `S`) in standby. |
| **Check 3: Traffic over preferred tunnel** | PASS | `ping -c 4 10.20.1.10` (`4/4 received, 0% loss, rtt avg 0.352ms`) + `curl -sf http://10.20.1.10:8080/` (`site-b-host ok`). `child-transit1` incremented (`gw-a`: `in=879B/10pkts, out=735B/10pkts`; `gw-b`: `in=735B/10pkts, out=879B/10pkts`); `child-transit2` stayed `0B/0pkts` on both gateways. |
| **Check 4: Failover to `xfrm2` + recovery** | PASS | After `ip link set dev eth1 down` on `gw-a` (`172.16.1.1`): FRR reconverged on both gateways to `xfrm2` (distance `20`) in **`4.36s`**; traffic recovered in **`4.36s`** with **`4` lost 1Hz pings** (`probe #1` at `+0.30s` through `probe #4` at `+3.29s` timed out; recovered on `probe #5` at `+4.36s`). Post-failover `ping -c 4` (`0% loss, rtt avg 0.242ms`) + `curl` (`site-b-host ok`) succeeded. `child-transit2` incremented (`gw-a`: `0B/0pkts` -> `in=963B/11pkts, out=871B/12pkts`; `gw-b`: `0B/0pkts` -> `in=871B/12pkts, out=963B/11pkts`). |
| **Check 5: Path restoration & failback** | PASS | After `ip link set dev eth1 up` on `gw-a`: `ike-transit1`/`child-transit1` re-established and FRR returned to `xfrm1` (distance `10`) on both gateways in **`1.30s`**. Post-failback `ping -c 4` (`0% loss, rtt avg 0.214ms`) + `curl` (`site-b-host ok`) succeeded. Fresh `child-transit1` incremented (`gw-a`: `0B/0pkts` -> `in=879B/10pkts, out=735B/10pkts`; `gw-b`: `0B/0pkts` -> `in=735B/10pkts, out=879B/10pkts`); `child-transit2` remained completely unchanged (`in=963B/11pkts, out=871B/12pkts` on `gw-a`, mirrored on `gw-b`). |
| **Check 6: Clean teardown & reproducibility** | PASS | `docker compose down -v --remove-orphans && docker compose up -d` completed (`127.37s` total under busy host Docker I/O; post-`up -d` SA/FRR readiness `1.92s`), followed by Checks 6.1, 6.2, and 6.3 all passing with zero initial counters and identical `879B/10pkts` / `735B/10pkts` traffic counters. |

### Observed Command Output Snippets

**FRR normal state (`gw-a`, Check 2):**
```text
S>* 10.20.1.0/24 [10/0] is directly connected, xfrm1, weight 1
S   10.20.1.0/24 [20/0] is directly connected, xfrm2, weight 1
```

**strongSwan SA counters after normal traffic (`gw-a`, Check 3):**
```text
child-transit1: #2, reqid 2, INSTALLED, TUNNEL, ESP:AES_GCM_16-256
  in  c1b2793c (-|0x00000065),    879 bytes,    10 packets
  out cba88f19 (-|0x00000065),    735 bytes,    10 packets
child-transit2: #1, reqid 1, INSTALLED, TUNNEL, ESP:AES_GCM_16-256
  in  c91a5422 (-|0x00000066),      0 bytes,     0 packets
  out c11c97fa (-|0x00000066),      0 bytes,     0 packets
```

**FRR during `transit_1` outage (`gw-a` and `gw-b`, Check 4):**
```text
# gw-a
S>* 10.20.1.0/24 [20/0] is directly connected, xfrm2, weight 1

# gw-b
S>* 10.10.1.0/24 [20/0] is directly connected, xfrm2, weight 1
```

---

## Honest Limits

1. **Throwaway lab PSK fixtures, not production PKI:** Both tunnels authenticate with static pre-shared keys (`LAB-ONLY-THROWAWAY-PSK-...`) committed in `configs/gw-{a,b}/swanctl.conf` for reproducible local testing. Production IPsec deployments should use a certificate authority / PKI (X.509 certificates, revocation checks, and managed secret storage) rather than static PSKs in Git.
2. **Measured lab failover timing, not a carrier SLA:** This lab measured **`4.36s`** for FRR reconvergence and traffic recovery with **`4` lost 1Hz pings** under its specific IKEv2 DPD tuning (`dpd_delay = 3s`, `retransmit_tries = 2`, `retransmit_timeout = 1.0`, `retransmit_base = 1.0`), and **`1.30s`** for automatic failback. These numbers reflect this single-host lab setup—not a carrier SLA or sub-second BFD failover guarantee. Real WAN latency, jitter, and packet loss directly affect DPD timing and false-positive sensitivity.
3. **Single-host Docker bridge networks, not physical diversity:** Both `transit_1` (`172.16.1.0/24`) and `transit_2` (`172.16.2.0/24`) are Docker bridge networks running on the same Linux kernel and Docker host. This lab proves IKEv2 DPD, XFRM interface link-state coupling, and FRR floating static route failover behavior—it does not provide physical path diversity, independent ISPs, or hardware gateway redundancy.
4. **Scoped Linux capabilities required for kernel XFRM and FRRouting:** Blanket `privileged: true` is **not** used anywhere and **zero host ports** are exposed, but Linux kernel IPsec and routing still require explicit `cap_add` capabilities in `docker-compose.yml`:
   - `gw-a` and `gw-b` require `NET_ADMIN` (create/toggle Linux kernel XFRM interfaces, program kernel XFRM states/policies via netlink, update routing tables), `NET_RAW` (raw sockets used by FRR and packet diagnostics), and `SYS_ADMIN` (explicitly required by FRR 10.4.0 `zebra`/`mgmtd` `privs_init`, which demands `cap_net_admin,cap_net_raw,cap_sys_admin=p`). In addition, strongSwan `charon` runs with `user = root` and `group = root` in `configs/strongswan.conf` inside the gateway containers so `/usr/local/sbin/xfrm-updown.sh` retains `CAP_NET_ADMIN` when setting `xfrm1`/`xfrm2` link state.
   - `site-a-host` and `site-b-host` require `NET_ADMIN` only, solely to install the default route via their respective site gateways (`10.10.1.1` and `10.20.1.1`).
