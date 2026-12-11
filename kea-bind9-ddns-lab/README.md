# Kea DHCPv4 + BIND9 DDNS Lab

A self-contained Docker Compose network operations lab demonstrating **DHCP and DNS operating as a single coordinated system** through **TSIG-authenticated Dynamic DNS (DDNS)** with **ISC Kea** and **ISC BIND9**.

Instead of maintaining static host entries by hand whenever endpoints appear or move, Kea hands out IPv4 leases, immediately notifies its DHCP-DDNS (`D2`) daemon over loopback, and `D2` sends cryptographically signed RFC 2136 DNS updates to BIND9 to create or withdraw both forward (`A`) and reverse (`PTR`) records automatically.

All five containers run on an isolated Docker bridge network (`10.200.60.0/24`) with **zero published host ports**, so the lab never interferes with your host's DHCP or DNS services.

---

## Architecture & Component Flow

```text
+-----------------------------------------------------------------------------+
| Docker Bridge Network: lab_lan (10.200.60.0/24, gateway 10.200.60.1)        |
| Docker IPAM bootstrap range: 10.200.60.240/28 (isolated from DHCP scopes)   |
|                                                                             |
|  +------------------------+         +------------------------------------+  |
|  | kea-lab-client-dynamic |         | kea-lab-client-reserved            |  |
|  | (dynamic pool .100-.150)         | MAC 02:42:0a:c8:3c:50 -> .50       |  |
|  +-----------+------------+         +-----------------+------------------+  |
|              |  1. DHCPv4 DORA / DHCPRELEASE          |                     |
|              |     (raw L2/UDP 67-68 on eth0)         |                     |
|              +-------------------+--------------------+                     |
|                                  v                                          |
|  +-----------------------------------------------------------------------+  |
|  | Shared Network Namespace: 10.200.60.20 (kea.lab.example)              |  |
|  |                                                                       |  |
|  |  +----------------------+  2. JSON NCR over UDP   +----------------+  |  |
|  |  | kea-lab-kea          | ----------------------> | kea-lab-kea-   |  |  |
|  |  | (kea-dhcp4)          |    127.0.0.1:53001      | ddns (D2)      |  |  |
|  |  | memfile CSV leases   |                         |                |  |  |
|  |  +----------------------+                         +-------+--------+  |  |
|  +-----------------------------------------------------------|-----------+  |
|                                                              |              |
|                 3. RFC 2136 DNS UPDATE (UDP/53)              |              |
|                    Source IP: 10.200.60.20                   |              |
|                    TSIG key:  kea-ddns-key (HMAC-SHA256)     |              |
|                                                              v              |
|  +-----------------------------------------------------------------------+  |
|  | kea-lab-bind9: 10.200.60.10 (ns1.lab.example)                         |  |
|  | Authoritative primary (recursion disabled)                            |  |
|  |   - Forward zone: lab.example                -> A records             |  |
|  |   - Reverse zone: 60.200.10.in-addr.arpa     -> PTR records           |  |
|  |   - ACL: requires BOTH source IP 10.200.60.20 AND kea-ddns-key        |  |
|  +-----------------------------------------------------------------------+  |
+-----------------------------------------------------------------------------+
```

### End-to-End Lifecycle

1. **DHCPv4 DORA exchange (`client` <-> `kea-lab-kea`)**: When `lab-dhcp acquire` runs inside a client container, it flushes the temporary Docker IPAM address on `eth0` and launches BusyBox `udhcpc` with `-x hostname:<hostname>`. `kea-dhcp4` listens on `eth0` using raw sockets (`dhcp-socket-type: "raw"`), assigns an IPv4 lease (either from the dynamic pool `10.200.60.100–10.200.60.150` or from a MAC-based host reservation), pushes router `10.200.60.1`, DNS server `10.200.60.10`, and domain `lab.example`, and persists the active lease to `/var/lib/kea/kea-leases4.csv`.
2. **Internal D2 handoff (`kea-lab-kea` -> `kea-lab-kea-ddns`)**: Because `kea-lab-kea-ddns` shares the `kea` container's network namespace (`network_mode: "service:kea"`), `kea-dhcp4` sends JSON-formatted Name Change Requests (NCRs) over loopback UDP to `127.0.0.1:53001` with `ddns-qualifying-suffix` set to `lab.example`.
3. **TSIG-signed RFC 2136 update (`kea-lab-kea-ddns` -> `kea-lab-bind9`)**: `kea-dhcp-ddns` signs forward (`lab.example.`) and reverse (`60.200.10.in-addr.arpa.`) DNS UPDATE messages with `kea-ddns-key` (`HMAC-SHA256`) and transmits them from `10.200.60.20` to `10.200.60.10:53`.
4. **Authoritative publication & withdrawal (`kea-lab-bind9`)**: BIND9 checks that the update came from `10.200.60.20` and carries a valid `kea-ddns-key` signature, writes the change to its live zone and `.jnl` journal in `/var/lib/bind`, and immediately serves the updated `A` and `PTR` records. When a client releases its lease (`DHCPRELEASE`) or the lease expires and is reclaimed, Kea sends a removal NCR through the same path and BIND9 withdraws both records (`NXDOMAIN`).

---

## Addressing, Container, Image, and Zone Plan

### Network & Addressing Plan

| Purpose | Address / Range | Notes |
| --- | --- | --- |
| Lab bridge subnet (`lab_lan`) | `10.200.60.0/24` | Isolated Docker bridge network |
| Default gateway | `10.200.60.1` | Configured in Docker IPAM and Kea `routers` option |
| BIND9 authoritative DNS (`ns1.lab.example`) | `10.200.60.10` | Static container IP; pushed via DHCP `domain-name-servers` |
| Kea DHCPv4 + D2 (`kea.lab.example`) | `10.200.60.20` | Static container IP shared by `kea` and `kea-ddns` |
| Reserved client (`client-reserved`) | `10.200.60.50` | Fixed host reservation for MAC `02:42:0a:c8:3c:50` |
| Dynamic DHCPv4 pool (`subnet4` id `1`) | `10.200.60.100–10.200.60.150` | Assigned dynamically by `kea-dhcp4` |
| Docker IPAM bootstrap range | `10.200.60.240/28` | Keeps Docker's initial container IPs outside the DHCP pool and reservation |

### Containers & Pinned Images

All images use pinned tags, and **zero host ports** are bound (`HostConfig.PortBindings={}` on every container):

| Service | Container Name | Image / Build | Network | Key Mounts / Volumes |
| --- | --- | --- | --- | --- |
| `bind9` | `kea-lab-bind9` | `internetsystemsconsortium/bind9:9.20` | `lab_lan` (`10.200.60.10`) | `./bind9/{named.conf,tsig.key,entrypoint.sh,zones-template}` (`:ro`), named volumes `bind9_lib` (`/var/lib/bind`) and `bind9_cache` (`/var/cache/bind`) |
| `kea` | `kea-lab-kea` | `docker.cloudsmith.io/isc/docker/kea-dhcp4:2.6.2` | `lab_lan` (`10.200.60.20`) | `./kea/kea-dhcp4.conf` (`:ro`), named volume `kea_leases` (`/var/lib/kea`) |
| `kea-ddns` | `kea-lab-kea-ddns` | `docker.cloudsmith.io/isc/docker/kea-dhcp-ddns:2.6.2` | `service:kea` (shared netns, `127.0.0.1:53001` + `10.200.60.20`) | `./kea/kea-dhcp-ddns.conf` (`:ro`) |
| `client-dynamic` | `kea-lab-client-dynamic` | `./client` (`alpine:3.21` + `bind-tools`, `iproute2`) | `lab_lan` (IPAM bootstrap, replaced by DHCP) | — |
| `client-reserved` | `kea-lab-client-reserved` | `./client` (`alpine:3.21` + `bind-tools`, `iproute2`) | `lab_lan` (`mac_address: 02:42:0a:c8:3c:50`) | — |

### Authoritative DNS Zones

Read-only seed templates live in `bind9/zones-template/` and are copied into `/var/lib/bind/` on first start by `bind9/entrypoint.sh` so git-tracked templates are never mutated:

| Zone | Type | Seed Template | Initial SOA Serial | Seed Records |
| --- | --- | --- | --- | --- |
| `lab.example` | Primary | `bind9/zones-template/db.lab.example` | `2026113001` (`$TTL 60`) | `ns1 IN A 10.200.60.10`, `kea IN A 10.200.60.20` |
| `60.200.10.in-addr.arpa` | Primary | `bind9/zones-template/db.10.200.60` | `2026113001` (`$TTL 60`) | `10 IN PTR ns1.lab.example.`, `20 IN PTR kea.lab.example.` |

---

## TSIG Authentication & BIND9 Update ACL

Both `bind9/tsig.key` and `kea/kea-dhcp-ddns.conf` share an obvious **throwaway lab-only fixture key**:

- **Key name**: `kea-ddns-key`
- **Algorithm**: `hmac-sha256` (`HMAC-SHA256` in Kea D2)
- **Secret**: `bGFiLW9ubHktdHNpZy1maXh0dXJlLW5vdC1mb3ItcHJvZCE=` (base64-encoded literal `lab-only-tsig-fixture-not-for-prod!`)

> **Lab fixture only — not for production use.** This key is intentionally committed in plaintext so the lab boots reproducibly out of the box. Never reuse this secret outside an isolated local lab.

In `bind9/named.conf`, both dynamic zones enforce a two-condition update policy:

```text
allow-update { !{ !10.200.60.20; any; }; key "kea-ddns-key"; };
```

Because BIND9 evaluates ACL elements in order (first match wins), a plain list like `{ 10.200.60.20; key "kea-ddns-key"; }` would behave as logical **OR**—allowing unsigned updates from `10.200.60.20` or signed updates from anywhere else. Using the negated nested match `!{ !10.200.60.20; any; };` first immediately rejects every source IP other than `10.200.60.20` before the `key "kea-ddns-key"` check is evaluated. An RFC 2136 update is therefore accepted **only** when **both** conditions hold:

1. The packet originates from Kea/D2 at `10.200.60.20`, **and**
2. The packet carries a valid `kea-ddns-key` HMAC-SHA256 TSIG signature.

---

## How to Run the Lab

### Prerequisites

- Docker with the Compose v2 plugin (`docker compose`)
- Bash (`./scripts/lab.sh` works directly even when GNU `make` is not installed)
- Optional: GNU `make` for the `Makefile` shortcuts

### Lifecycle Commands

Every `Makefile` target delegates to `./scripts/lab.sh`, so both forms are identical:

| Action | With `make` | Direct script (no `make` required) | What it does |
| --- | --- | --- | --- |
| Start lab | `make up` | `./scripts/lab.sh up` | Builds `./client`, starts all 5 containers, and waits for `kea-lab-bind9`, `kea-lab-kea`, and `kea-lab-kea-ddns` to report `healthy` |
| Run automated tests | `make test` | `./scripts/lab.sh test` (or `./tests/run-tests.sh`) | Ensures the stack is up and executes all 6 verification checks |
| Tear down stack & state | `make down` | `./scripts/lab.sh down` | Runs `docker compose down -v --remove-orphans`, deleting containers, `lab_lan`, and named volumes (`bind9_lib`, `bind9_cache`, `kea_leases`) |
| Full cleanup | `make clean` | `./scripts/lab.sh clean` | Runs `down -v --remove-orphans --rmi local` and purges any generated runtime directories (`runtime`, `state`, `generated`, `kea/leases`, `kea/run`, `bind9/var`, `bind9/cache`) |

Because live BIND9 zone files, `.jnl` journals, and `/var/lib/kea/kea-leases4.csv` live exclusively on Docker named volumes (`bind9_lib`, `bind9_cache`, `kea_leases`), running `down` or `clean` wipes all dynamic state while keeping git-tracked templates in `bind9/zones-template/` untouched.

### Manual Inspection & Lease Lifecycle Commands

Once the stack is up, you can drive and inspect the lab manually via `docker exec`:

```bash
# Acquire leases on both clients
docker exec kea-lab-client-dynamic lab-dhcp acquire
docker exec kea-lab-client-reserved lab-dhcp acquire

# Check client interface, MAC, and /tmp/lease.env
docker exec kea-lab-client-dynamic lab-dhcp status
docker exec kea-lab-client-dynamic cat /etc/resolv.conf

# Inspect Kea's memfile lease database
docker exec kea-lab-kea cat /var/lib/kea/kea-leases4.csv

# Query BIND9 directly for forward A and reverse PTR records
docker exec kea-lab-client-dynamic dig +noall +answer @10.200.60.10 client-dynamic.lab.example A
docker exec kea-lab-client-dynamic dig +noall +answer @10.200.60.10 -x 10.200.60.100
docker exec kea-lab-client-reserved dig +noall +answer @10.200.60.10 client-reserved.lab.example A
docker exec kea-lab-client-reserved dig +noall +answer @10.200.60.10 -x 10.200.60.50

# Explicitly release the dynamic lease (triggers DHCPRELEASE -> DDNS withdrawal)
docker exec kea-lab-client-dynamic lab-dhcp release

# Verify NXDOMAIN from the still-addressed reserved client
docker exec kea-lab-client-reserved dig @10.200.60.10 client-dynamic.lab.example A
docker exec kea-lab-client-reserved dig @10.200.60.10 -x 10.200.60.100
```

### Lease Release & Short Lifetime Behavior

- **Explicit release (`lab-dhcp release`)**: `lab-dhcp acquire` starts BusyBox `udhcpc` with `-R` (release on exit) and keeps it running in the background after binding. Running `lab-dhcp release` sends `SIGTERM` to that `udhcpc` process while the leased IPv4 address is still configured on `eth0`, transmitting a unicast `DHCPRELEASE` to `10.200.60.20` before flushing `eth0` and removing `/tmp/lease.env`. Kea logs a zero-lifetime release entry in `kea-leases4.csv` and instructs `D2` to delete the client's `A` and `PTR` records.
- **Short lease timers (`kea/kea-dhcp4.conf`)**: `valid-lifetime` and `max-valid-lifetime` are set to `60` seconds (`renew-timer: 20`, `rebind-timer: 40`), with `reclaim-timer-wait-time: 5` and `hold-reclaimed-time: 0`. If a client disappears without sending `DHCPRELEASE`, its lease expires within 60 seconds and Kea's reclamation loop withdraws the stale DNS records shortly afterward.

---

## Test Evidence Explained

Running `./scripts/lab.sh test` executes `./tests/run-tests.sh` and produces **6 / 6 PASS (exit code 0)**. Below is what each check verified in an observed run and what the outputs prove.

### Check 1 — Containers Healthy, Configs Valid, Zero Host Ports

- All 5 containers reported `status=running`; `kea-lab-bind9`, `kea-lab-kea`, and `kea-lab-kea-ddns` reported `health=healthy`; every container reported `HostConfig.PortBindings={}` (proving zero host port exposure).
- `named-checkconf -z /etc/bind/named.conf` loaded both primary zones cleanly at seed serial `2026113001`:
  - `zone lab.example/IN: loaded serial 2026113001`
  - `zone 60.200.10.in-addr.arpa/IN: loaded serial 2026113001`
- `kea-dhcp4 -t /etc/kea/kea-dhcp4.conf` confirmed raw socket selection on `eth0` (`DHCPSRV_CFGMGR_SOCKET_TYPE_SELECT using socket type raw`, `DHCPSRV_CFGMGR_ADD_IFACE listening on interface eth0`).
- `kea-dhcp-ddns -t /etc/kea/kea-dhcp-ddns.conf` confirmed D2's loopback listener (`listening on 127.0.0.1, port 53001, using UDP, result: success(0)`).

### Check 2 — Dynamic Client Lease & DNS Option

Running `lab-dhcp acquire` in `kea-lab-client-dynamic` captured the full `udhcpc` v1.37.0 DORA sequence:

```text
udhcpc: started, v1.37.0
udhcpc: broadcasting discover
udhcpc: broadcasting select for 10.200.60.100, server 10.200.60.20
udhcpc: lease of 10.200.60.100 obtained from 10.200.60.20, lease time 60
LEASE_IP=10.200.60.100
LEASE_DNS=10.200.60.10
LEASE_ROUTER=10.200.60.1
LEASE_DOMAIN=lab.example
LEASE_HOSTNAME=client-dynamic
LEASE_MAC=b2:ae:01:3a:75:76
```

- **What this proves**: The client completed Discover -> Offer -> Request -> Ack with `10.200.60.20`, received `10.200.60.100` (the first IP inside the dynamic pool `10.200.60.100–10.200.60.150`) with a 60-second lifetime, and updated `/etc/resolv.conf` to `search lab.example` and `nameserver 10.200.60.10`.
- **Kea lease CSV evidence (`/var/lib/kea/kea-leases4.csv`)**:
  ```text
  address,hwaddr,client_id,valid_lifetime,expire,subnet_id,fqdn_fwd,fqdn_rev,hostname,state,user_context,pool_id
  10.200.60.100,b2:ae:01:3a:75:76,01:b2:ae:01:3a:75:76,60,1796057073,1,1,1,client-dynamic.lab.example,0,,0
  ```
  The row confirms `valid_lifetime=60`, `subnet_id=1`, `fqdn_fwd=1`, `fqdn_rev=1`, qualified hostname `client-dynamic.lab.example`, and `state=0` (active), proving Kea committed the lease and flagged both forward and reverse DDNS updates.

### Check 3 — Dynamic Client Forward `A` & Reverse `PTR` in DNS

Both authoritative queries (`@10.200.60.10`) and default-resolver queries (using the DHCP-provisioned `/etc/resolv.conf`) resolved immediately:

```text
client-dynamic.lab.example. 600   IN A   10.200.60.100
100.60.200.10.in-addr.arpa. 600   IN PTR client-dynamic.lab.example.
```

- **What this proves**: `kea-dhcp4` handed the lease event to `kea-dhcp-ddns` over `127.0.0.1:53001`, `D2` authenticated with `kea-ddns-key` over RFC 2136 to `10.200.60.10`, and BIND9 published matching forward `A` and reverse `PTR` records (with DDNS record TTL `600`) that clients can resolve without hardcoding DNS servers.

### Check 4 — Reserved Client Fixed MAC Lease, Forward/Reverse DNS, and Unauthorized DDNS Refusal

1. **Host reservation**: `kea-lab-client-reserved` (`MAC=02:42:0a:c8:3c:50`) ran `lab-dhcp acquire` and received `10.200.60.50` (outside the `100–150` dynamic pool), logged in `/var/lib/kea/kea-leases4.csv` as:
   ```text
   10.200.60.50,02:42:0a:c8:3c:50,01:02:42:0a:c8:3c:50,60,1796057077,1,1,1,client-reserved.lab.example,0,,0
   ```
2. **Forward & reverse DNS for the reservation**:
   ```text
   client-reserved.lab.example. 600 IN A   10.200.60.50
   50.60.200.10.in-addr.arpa.   600 IN PTR client-reserved.lab.example.
   ```
   This proves static MAC-to-IP reservations follow the same DDNS pipeline as dynamic leases.
3. **Unauthorized DDNS refusal**: From `kea-lab-client-reserved` (`10.200.60.50`), the suite ran `nsupdate` without TSIG to inject `unauthorized-test.lab.example 60 A 10.200.60.99` into `10.200.60.10`. BIND9 rejected it:
   ```text
   Unauthorized nsupdate exit=2, output: update failed: REFUSED
   ```
   A follow-up `dig` confirmed `unauthorized-test.lab.example` remained absent, proving that ordinary LAN clients cannot tamper with BIND9 zones.

### Check 5 — Dynamic Lease Release Withdraws DNS Records

Running `lab-dhcp release` in `kea-lab-client-dynamic` emitted `lab-dhcp: released lease on eth0` and appended a release record (`valid_lifetime=0`) to `/var/lib/kea/kea-leases4.csv`:

```text
10.200.60.100,b2:ae:01:3a:75:76,01:b2:ae:01:3a:75:76,0,1796057013,1,1,1,client-dynamic.lab.example,0,,0
```

Querying BIND9 (`10.200.60.10`) from `kea-lab-client-reserved` then showed:

- `client-dynamic.lab.example A` -> `status: NXDOMAIN` (`ANSWER: 0`, `+short` empty)
- `-x 10.200.60.100` (`PTR`) -> `status: NXDOMAIN` (`ANSWER: 0`, `+short` empty)
- `client-reserved.lab.example A` -> `10.200.60.50` and `-x 10.200.60.50 PTR` -> `client-reserved.lab.example.` (untouched)

- **What this proves**: `DHCPRELEASE` cleanly triggers TSIG-authenticated record deletion in both forward and reverse zones without disturbing other active hosts.

### Check 6 — Reproducibility From Clean State

The suite ran `./scripts/lab.sh down` followed by `./scripts/lab.sh up`, confirmed that neither `client-dynamic.lab.example` nor `client-reserved.lab.example` existed in the freshly seeded BIND9 zones before any DHCP acquire, and then re-ran Checks 2, 3, and 4 from scratch:

- `kea-lab-client-dynamic` (with a new container MAC `92:f3:65:cd:80:f7`) again leased `10.200.60.100` and registered forward `A` and reverse `PTR`.
- `kea-lab-client-reserved` (retaining pinned MAC `02:42:0a:c8:3c:50`) again leased `10.200.60.50` and registered forward `A` and reverse `PTR`.
- Unauthorized `nsupdate` again returned `update failed: REFUSED`.

- **What this proves**: Teardown removes all runtime state cleanly, seed zone templates stay uncorrupted, and the entire DHCP-to-DDNS workflow is deterministically reproducible.

---

## Honest Limits

This repository is intentionally scoped as a clear, reproducible NetOps demonstration lab rather than a production deployment:

- **Single subnet and single server pair (no HA / failover)**: There is one `/24` subnet (`10.200.60.0/24`), one `kea-dhcp4`/`kea-dhcp-ddns` instance, and one primary BIND9 server—no DHCP failover, no Kea High Availability (`libdhcp_ha`) hooks, and no secondary DNS servers.
- **No DNSSEC signing**: Dynamic zones are unsigned (`dnssec-validation no;`) and do not configure DNSSEC key policies or `inline-signing`.
- **CSV `memfile` lease backend**: Kea stores leases in a local flat CSV file (`/var/lib/kea/kea-leases4.csv`) rather than an external database backend such as PostgreSQL or MySQL.
- **Shared-secret lab-grade TSIG fixture**: `kea-ddns-key` is a plaintext throwaway secret committed in the repository for zero-friction reproducibility; production environments require proper secret management, restricted file permissions, and periodic key rotation.
