# HAProxy + Keepalived VIP Failover Lab

A self-contained, reproducible Docker Compose lab proving automated active/standby Virtual IP (VIP) failover and HTTP load balancing with HAProxy and Keepalived (VRRP) across isolated RFC 1918 networks with zero published host ports.

## What This Lab Proves

1. **Single-owner Virtual IP without split-brain** — Keepalived runs unicast VRRP between two load balancers (`lb1` and `lb2`) so strictly one node holds the VIP (`10.88.10.100/24`) at any moment.
2. **Active health-checked HTTP load balancing** — HAProxy on the active VIP holder balances client HTTP requests round-robin across two nginx backends (`web1` and `web2`) over an isolated internal backend network.
3. **Automatic VIP failover on node failure** — Killing the active load balancer (`lb1`) causes Keepalived on the standby node (`lb2`) to claim the VIP and send gratuitous ARP updates automatically, restoring client traffic through the same VIP within seconds with zero manual intervention.
4. **Uninterrupted service continuity** — Post-failover client requests continue returning HTTP 200 from both `web1` and `web2` through the surviving load balancer (`lb2`).
5. **Deterministic VRRP preemption failback** — Starting `lb1` again triggers default VRRP preemption (higher priority `150` vs. `100`), cleanly returning VIP ownership to `lb1` while `lb2` drops back to `BACKUP` with zero split-brain.
6. **Clean teardown and fresh reproducibility** — Tearing the stack down completely and bringing it back up reproduces convergence, VIP ownership, and load balancing deterministically.

## Topology Summary

All traffic runs exclusively inside private RFC 1918 Docker bridge networks with **zero published host ports**:

```text
                         front_net (10.88.10.0/24)
                 ┌──────────────────────────────────────────┐
                 │                                          │
          [ client ]                                  VIP: 10.88.10.100/24
         10.88.10.50                                  (VRRP VRID 51, unicast)
                                                    ┌───────┴───────┐
                                                    ▼               ▼
                                              [ lb1 (MASTER) ] [ lb2 (BACKUP) ]
                                               10.88.10.11      10.88.10.12
                                               priority 150     priority 100
                                               10.88.20.11      10.88.20.12
                                                    │               │
                 ┌──────────────────────────────────┴───────────────┴─────────┐
                 │           backend_net (10.88.20.0/24, internal)            │
                 └──────────────────────┬───────────────────────┬─────────────┘
                                        ▼                       ▼
                                   [ web1 ]                [ web2 ]
                                  10.88.20.21             10.88.20.22
                                (backend=web1)          (backend=web2)
```

### Networks

| Network | Subnet | Type | Interface on LBs | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| `front_net` | `10.88.10.0/24` | Bridge | `eth0` (`interface_name: eth0`, `priority: 1000`) | Client-to-VIP traffic and unicast VRRP advertisements between `lb1` and `lb2` |
| `backend_net` | `10.88.20.0/24` | Internal bridge (`internal: true`) | `eth1` (`interface_name: eth1`, `priority: 500`) | Load-balancer-to-backend HTTP traffic and HAProxy health checks |

### Nodes and Addressing

| Service | Base / Pinned Image | `front_net` IP | `backend_net` IP | Role |
| :--- | :--- | :--- | :--- | :--- |
| `lb1` | `haproxy:3.0-alpine` (HAProxy 3.0.31) + Alpine `keepalived` (2.3.4), `iproute2`, `socat`, `procps` | `10.88.10.11` | `10.88.20.11` | VRRP `MASTER` (priority `150`, VRID `51`, preemption enabled), HAProxy (`X-LB-Node: lb1`) |
| `lb2` | `haproxy:3.0-alpine` (HAProxy 3.0.31) + Alpine `keepalived` (2.3.4), `iproute2`, `socat`, `procps` | `10.88.10.12` | `10.88.20.12` | VRRP `BACKUP` (priority `100`, VRID `51`, preemption enabled), HAProxy (`X-LB-Node: lb2`) |
| `web1` | `nginx:1.27-alpine` | — | `10.88.20.21` | HTTP backend returning `200 OK` with `backend=web1` |
| `web2` | `nginx:1.27-alpine` | — | `10.88.20.22` | HTTP backend returning `200 OK` with `backend=web2` |
| `client` | `alpine:3.21` + `curl`, `iproute2` | `10.88.10.50` | — | In-network test client sending requests to `http://10.88.10.100/` |

### Design Choices and Mechanics

- **Pinned official images**: Every service uses or builds from an official pinned Alpine image tag (`haproxy:3.0-alpine`, `nginx:1.27-alpine`, `alpine:3.21` — never `:latest`) for reproducible builds.
- **Why Keepalived is installed inside the HAProxy image**: Keepalived must add and remove the VIP (`10.88.10.100/24`) on the same network namespace and interface (`eth0`) where HAProxy listens, and it must inspect HAProxy's local process and Unix stats socket directly. Installing `keepalived` from Alpine distro repos inside `lb/Dockerfile` keeps both daemons co-located in one container namespace with minimal Linux capabilities (`NET_ADMIN` and `NET_RAW` only — never `privileged: true`). `lb/entrypoint.sh` verifies `eth0` carries `10.88.10.0/24` before launching both daemons and exits nonzero (stopping the sibling daemon) if either process dies.
- **Why `net.ipv4.ip_nonlocal_bind=1` works**: By default, Linux rejects `bind()` on an IP address that is not currently configured on a local interface. Because only the active VRRP `MASTER` holds `10.88.10.100`, setting the container sysctl `net.ipv4.ip_nonlocal_bind: "1"` allows HAProxy on both `lb1` and `lb2` to bind `10.88.10.100:80` at startup. The moment Keepalived transitions the VIP onto `lb2`, HAProxy is already listening and serves traffic immediately without needing a reload or restart.
- **How `chk_haproxy` tracks HAProxy**: Keepalived defines `vrrp_script chk_haproxy` running `/usr/local/bin/check-haproxy.sh` (`interval 1`, `fall 2`, `rise 2`, `script_user root`, `enable_script_security`) and binds it to `VI_1` via `track_script`. The script checks that `pgrep -x haproxy` succeeds and that `echo "show info" | socat -T 1 stdio UNIX-CONNECT:/var/run/haproxy.sock` returns `^Name: HAProxy`. If HAProxy crashes or hangs, `chk_haproxy` fails and Keepalived relinquishes the VIP so the healthy peer takes over.
- **Unicast VRRP with gratuitous ARP tuning**: Both load balancers peer explicitly via `unicast_src_ip` / `unicast_peer` (`10.88.10.11` <-> `10.88.10.12`) on `eth0` with `virtual_router_id 51`, `advert_int 1`, `garp_master_delay 1`, `garp_master_repeat 3`, `garp_master_refresh 5`, and default preemption enabled (no `nopreempt`). Unicast VRRP avoids Docker bridge multicast quirks and prevents split-brain.
- **HAProxy health checks and identification header**: `backend web_backends` uses `balance roundrobin`, `option httpchk GET /`, `http-check expect status 200`, `check inter 1s fall 2 rise 2`, and `timeout check 2s`. `frontend http_front` injects `X-LB-Node: lb1` / `X-LB-Node: lb2` (emitted lowercase as `x-lb-node:` by HAProxy 3.0 HTX; `tests/run-tests.sh` matches case-insensitively).

## How to Run

> **Zero published host ports**: No container exposes or binds any port on the Docker host (`docker-compose.yml` contains zero `ports:` entries). All traffic runs inside `front_net` from the `client` container.

```bash
# Build images and start the stack
make up

# Inspect VIP ownership, container state, and HAProxy backend health
make status

# Run all 7 automated failover, continuity, failback, and reproducibility checks
make test

# Stop and remove containers and networks
make down

# Full teardown and cleanup (containers, networks, volumes, orphans)
make clean
```

> **If GNU `make` is not installed on the host**: run the exact underlying recipes directly: `docker compose up -d --build` (`make up`), `./tests/run-tests.sh` (`make test`), `docker compose down` (`make down`), and `docker compose down -v --remove-orphans` (`make clean`). `tests/run-tests.sh` automatically detects whether `make` is present and falls back to the exact `Makefile` recipes in Check 7 when `make` is absent.

## Expected Results per Check

Running `make test` (or `./tests/run-tests.sh`) runs [`tests/run-tests.sh`](tests/run-tests.sh), asserting all seven checks with strict pass/fail gates and a nonzero exit code on any failure. A full captured passing transcript (`2026-11-30T23:56:58Z`) is saved at [`tests/test-run-transcript.txt`](tests/test-run-transcript.txt).

| Check | Name | Asserted Behavior & Observed Result (`tests/test-run-transcript.txt`) |
| :---: | :--- | :--- |
| **1** | **Stack converges** | Both `web1` and `web2` report `UP` in HAProxy's stats socket (`/var/run/haproxy.sock`) within 30s, and `docker inspect` confirms `0` published host ports across all 5 containers (`NetworkSettings.Ports` and `HostConfig.PortBindings`). **Observed**: converged in `7s` (`web1=UP, web2=UP` on both `lb1` and `lb2`), `0` published host ports. |
| **2** | **VIP ownership** | `ip -4 addr show` inside `lb1` and `lb2` confirms strictly one holder (`lb1` holds `10.88.10.100/24`, `lb2` has no VIP — zero split-brain), and `client` gets `HTTP 200` with a backend identity via `http://10.88.10.100/`. **Observed**: VIP on `lb1` only; `HTTP 200` (`X-LB-Node=lb1`, `backend=web1`). |
| **3** | **Load balancing** | 10 sequential requests from `client` to `http://10.88.10.100/` all return `HTTP 200` and hit both `backend=web1` and `backend=web2` via round-robin. **Observed**: `10/10` `HTTP 200` via `lb1` (`web1=5, web2=5`, strictly alternating). |
| **4** | **Failover** | Killing the active VIP-holding container (`docker compose kill lb1`, timer started immediately before invoking kill) causes `lb2` to claim `10.88.10.100/24` via VRRP and serve `HTTP 200` with `X-LB-Node: lb2` within the bounded 15s window. **Observed**: VIP detected on `lb2` at `+8535 ms` (`8.535 s`), first post-failover `HTTP 200` (`X-LB-Node=lb2`, `backend=web1`) in **`8804 ms` (`8.804 s`)** (end-to-end from kill invocation, including Docker container kill/teardown latency, VRRP `Master_Down_Interval`, gratuitous ARP, and first client probe). |
| **5** | **Service continuity** | Immediately after failover, 10 sequential requests from `client` to `http://10.88.10.100/` succeed with `HTTP 200`, all served by `lb2` (`X-LB-Node=lb2`) and balanced across `web1` and `web2` with zero manual intervention. **Observed**: `10/10` `HTTP 200` via `lb2` (`web1=5, web2=5`). |
| **6** | **Failback behavior (VRRP preemption)** | Restarting `lb1` (`docker compose start lb1`, timer started immediately before invoking start) triggers configured default VRRP preemption (`lb1` priority `150` > `lb2` priority `100`, no `nopreempt`): within 15s, `lb1` reclaims `10.88.10.100/24`, `lb2` releases it (strictly one holder, zero split-brain), and `client` gets `HTTP 200` from `lb1`. **Observed**: `lb1` reclaimed VIP and served `HTTP 200` (`backend=web1`) in **`8336 ms` (`8.336 s`)**, `lb2` released VIP. |
| **7** | **Clean teardown and reproducibility** | `make clean` (or `docker compose down -v --remove-orphans`) removes all project containers (`0` remaining), `make up` (or `docker compose up -d --build`) brings the stack up fresh, and Checks 1, 2, and 3 re-run via the exact same check functions and pass. **Observed**: `0` containers after teardown; fresh start converged in `7s`, `0` host ports, VIP on `lb1` only, `10/10` `HTTP 200` (`web1=5, web2=5`). |

## Honest Limits

This lab demonstrates real VRRP election, VIP movement, and HAProxy failover mechanics, but a single-host Docker lab is not production infrastructure:

- **Docker bridge networking is not a physical L2/L3 network**: Running VRRP (here configured as unicast between peers) inside containers on one host Linux bridge behaves differently from VRRP on physical switches and routers. Multicast forwarding behavior, gratuitous ARP propagation and neighbor-cache invalidation, and L2 failover timing are materially simpler and faster inside a single kernel bridge than across real switching fabrics.
- **Killing a container is not a host or NIC failure**: `docker compose kill` terminates container processes and immediately tears down the container's veth interface. Real-world failures include kernel panics, power loss, NIC link flaps, switch-port failures, hung processes, and asymmetric network partitions (which introduce genuine split-brain risks).
- **Timers are lab values, not production guidance**: The HAProxy health-check settings (`inter 1s fall 2 rise 2`, `timeout check 2s`) and Keepalived VRRP intervals (`advert_int 1`, `chk_haproxy` `interval 1 fall 2 rise 2`) are tuned for rapid, repeatable lab verification rather than resilience against transient network jitter or CPU/GC pauses in production.
- **State sync is out of scope**: Connection tracking synchronization (`conntrackd`) and HAProxy stick-table peering between `lb1` and `lb2` are not configured. In-flight TCP connections established through `lb1` before it is killed are dropped and must be re-established by the client against `lb2`.

## Documented Throwaway Lab Fixtures

Every password-shaped value in this repository is a non-secret, throwaway lab fixture used solely inside isolated local Docker networks and is never a real credential:

| Value | Location | Purpose | Status |
| :--- | :--- | :--- | :--- |
| `labvrrp1` | `lb/lb1/keepalived.conf`, `lb/lb2/keepalived.conf` | VRRP `auth_pass` (`auth_type PASS`) for instance `VI_1` | Lab-only throwaway fixture (never a real credential) |
