# PowerDNS Authoritative + Validating Recursor Docker Lab

A self-contained, isolated Docker Compose lab that runs a complete authoritative-to-recursive DNS pipeline using **PowerDNS Authoritative 4.9 LTS** (primary and secondary) and **PowerDNS Recursor 5.1**, complete with **AXFR + NOTIFY** zone transfer, **DNSSEC** zone signing and cryptographic validation (including authenticated denial of existence), and **RFC 2136** TSIG-authenticated dynamic updates.

## What This Lab Proves

1. **Authoritative zone serving**: `pdns-primary` serves a standards-compliant `lab.example` zone (`SOA`, `NS`, `A`, `AAAA`, `CNAME`, `MX`, `TXT`) with authoritative (`aa`) answers and authoritative `NXDOMAIN` responses for nonexistent names.
2. **Primary-to-secondary zone replication**: `pdns-secondary` pulls the signed `lab.example` zone from `pdns-primary` via `AXFR` and stays synchronized via `NOTIFY`, matching the primary's `SOA` serial while keeping outbound `AXFR` disabled.
3. **Authoritative vs. recursive separation**: Clients query `pdns-recursor` rather than authoritative servers directly; `pdns-recursor` forwards `lab.example` queries to `pdns-primary` and returns recursive (`ra`, non-`aa`) answers.
4. **End-to-end DNSSEC signing and validation**: `pdns-primary` signs `lab.example` (`DNSKEY`, `RRSIG`, `NSEC`) via `pdnsutil secure-zone` and `pdnsutil rectify-zone`. `pdns-recursor` validates responses using a locally installed trust anchor (returning the `ad` flag), and `delv` independently verifies both positive answers (`; fully validated`) and `NSEC`-backed `NXDOMAIN` responses (`; negative response, fully validated`).
5. **RFC 2136 dynamic updates with convergence**: `dns-toolbox` submits a TSIG-authenticated dynamic update (`nsupdate`) to add `dyn.lab.example`, which increments the `SOA` serial on `pdns-primary`, validates through `pdns-recursor` after rectification/signing, and converges onto `pdns-secondary`.
6. **Clean teardown and reproducibility**: Running `make clean && make up` destroys all generated state, rebuilds the SQLite databases from scratch, mints fresh throwaway DNSSEC and TSIG keys, exports new trust anchors, and passes verification again without manual intervention.

---

## Architecture & Topology

All four containers run on a single isolated Docker bridge network (`lab-net`, subnet `172.30.53.0/24`) with **zero published host ports** and **no `privileged: true` containers**. All queries, diagnostics, and tests execute from inside the network via `docker exec`.

```text
+-----------------------------------------------------------------------------+
|                    Isolated Docker Bridge Network: lab-net                  |
|                          Subnet: 172.30.53.0/24                             |
|                     (Zero host ports published; no privileged)              |
|                                                                             |
|  +-----------------------------+         AXFR / NOTIFY                      |
|  | pdns-primary                | <--------------------------> +---------------------------+
|  | 172.30.53.10                |   allow-axfr: 172.30.53.11   | pdns-secondary            |
|  | PowerDNS Auth 4.9.20        |   also-notify: 172.30.53.11  | 172.30.53.11              |
|  | gsqlite3 + DNSSEC signed    |                              | PowerDNS Auth 4.9.20      |
|  | RFC 2136 updates enabled    |                              | gsqlite3 (secondary only) |
|  +--------------+--------------+                              | outbound AXFR disabled    |
|                 ^                                             +---------------------------+
|                 | Forward lab.example                                       ^
|                 | & RFC 2136 nsupdate                                       |
|                 | (TSIG from .20 only)                                      | Direct verify
|                 |                                                           | (dig)
|  +--------------+--------------+         Recursive DNS (dig / delv)         |
|  | pdns-recursor               | <--------------------------- +-------------+-------------+
|  | 172.30.53.12                |                              | dns-toolbox               |
|  | PowerDNS Recursor 5.1.10    |                              | 172.30.53.20              |
|  | DNSSEC validate + local TA  |                              | alpine:3.21 + bind-tools  |
|  +-----------------------------+                              | dig, delv, nsupdate, bash |
|                                                               +---------------------------+
+-----------------------------------------------------------------------------+
```

### Container Inventory & Pinned Images

All images are pinned to exact release versions — never floating `latest` tags — so SQLite schemas, `pdnsutil` flags, Recursor YAML syntax, and `bind-tools` behavior remain deterministic.

| Container | Static IP | Image (Pinned) | Role & Rationale |
| --- | --- | --- | --- |
| `pdns-primary` | `172.30.53.10` | `powerdns/pdns-auth-49:4.9.20` | PowerDNS Authoritative 4.9 LTS primary (`gsqlite3` backend). Serves DNSSEC-signed `lab.example`, allows `AXFR` only to `172.30.53.11/32`, sends `NOTIFY` to `172.30.53.11`, and accepts TSIG-authenticated RFC 2136 updates only from `172.30.53.20/32`. |
| `pdns-secondary` | `172.30.53.11` | `powerdns/pdns-auth-49:4.9.20` | PowerDNS Authoritative 4.9 LTS secondary (`gsqlite3` backend). Matches primary software version, pulls `lab.example` via `AXFR` from `172.30.53.10`, accepts `NOTIFY` only from `172.30.53.10/32`, and disables outbound `AXFR`. |
| `pdns-recursor` | `172.30.53.12` | `powerdns/pdns-recursor-51:5.1.10` | PowerDNS Recursor 5.1 validating resolver (`recursor/recursor.yml`). Supports structured YAML configuration and strict DNSSEC validation (`validate`) with a local trust anchor for `lab.example`. |
| `dns-toolbox` | `172.30.53.20` | `powerdns-lab-toolbox:alpine-3.21` (`FROM alpine:3.21`) | Lightweight client container with `bind-tools` (`dig`, `delv`, `nsupdate`) and `bash`. Mounts read-only lab fixtures at `/etc/dns/trust-anchor.delv` and `/etc/dns/tsig-update.secret`. |

### Isolation & Security Posture

- **Zero published host ports**: `ports:` does not appear anywhere in `docker-compose.yml`. Nothing binds to `0.0.0.0` or `127.0.0.1` on the host.
- **No privileged mode & minimal capabilities**: `privileged: true` is never used. All three DNS containers (`pdns-primary`, `pdns-secondary`, `pdns-recursor`) run with `cap_drop: [ALL]`, `cap_add: [NET_BIND_SERVICE]`, and `security_opt: [no-new-privileges:true]` (as image user `pdns`), while `dns-toolbox` runs with `cap_drop: [ALL]`, `security_opt: [no-new-privileges:true]`, and `init: true`.
- **Scoped network ACLs**:
  - `pdns-primary` allows `AXFR` strictly from `172.30.53.11/32` and RFC 2136 updates strictly from `172.30.53.20/32` with TSIG key `lab-update-key`.
  - `pdns-secondary` accepts `NOTIFY` strictly from `172.30.53.10/32` and sets `disable-axfr=yes`.
  - `pdns-recursor` allows recursive queries only from `172.30.53.0/24` and `127.0.0.0/8`.

### Repository Layout

```text
powerdns-lab/
├── docker-compose.yml          # Isolated lab-net topology, static IPs, zero host ports
├── Makefile                    # up, down, test, status, clean targets
├── primary/pdns.conf           # PowerDNS Authoritative primary configuration
├── secondary/pdns.conf         # PowerDNS Authoritative secondary configuration
├── recursor/recursor.yml       # PowerDNS Recursor 5.1 validating configuration
├── zone/lab.example.zone       # Authoritative zone file for lab.example
├── toolbox/Dockerfile          # Alpine 3.21 client toolbox (dig, delv, nsupdate, bash)
├── scripts/provision.sh        # Idempotent SQLite, DNSSEC, trust anchor & TSIG setup
├── tests/
│   ├── run-tests.sh            # 7-check assertion test suite
│   └── test-transcript.txt     # Saved passing transcript from an actual test run
├── data/                       # (gitignored) Generated SQLite databases
└── generated/                  # (gitignored) Generated trust anchors & throwaway TSIG fixtures
```

---

## Zone Record Table (`lab.example`)

All addresses and names follow documentation/reserved RFCs: **RFC 5737** (`192.0.2.0/24`, `198.51.100.0/24`) for IPv4, **RFC 3849** (`2001:db8::/32`) for IPv6, and **RFC 2606** (`lab.example`) for the domain name.

### Static Baseline Records (`zone/lab.example.zone`)

| Name | TTL | Type | Value |
| --- | --- | --- | --- |
| `lab.example.` | `300` | `SOA` | `ns1.lab.example. hostmaster.lab.example. 2026120301 3600 600 86400 300` |
| `lab.example.` | `300` | `NS` | `ns1.lab.example.` |
| `lab.example.` | `300` | `NS` | `ns2.lab.example.` |
| `ns1.lab.example.` | `300` | `A` | `192.0.2.10` |
| `ns2.lab.example.` | `300` | `A` | `192.0.2.11` |
| `www.lab.example.` | `300` | `A` | `192.0.2.80` |
| `www.lab.example.` | `300` | `AAAA` | `2001:db8:53::80` |
| `web.lab.example.` | `300` | `CNAME` | `www.lab.example.` |
| `lab.example.` | `300` | `MX` | `10 mail.lab.example.` |
| `mail.lab.example.` | `300` | `A` | `192.0.2.25` |
| `lab.example.` | `300` | `TXT` | `"v=spf1 ip4:192.0.2.0/24 -all"` |

### Dynamic Update Record (Added in Check 6)

| Name | TTL | Type | Value |
| --- | --- | --- | --- |
| `dyn.lab.example.` | `60` | `A` | `198.51.100.42` |

---

## Design: Transfer, DNSSEC Signing, Validation & Dynamic Updates

### Zone Transfer (`AXFR` + `NOTIFY`)

- **`pdns-primary`** is configured with `primary=yes`, `disable-axfr=no`, `allow-axfr-ips=172.30.53.11/32`, `also-notify=172.30.53.11` (plus `ALSO-NOTIFY` zone metadata), `only-notify=172.30.53.11/32` (preventing spurious `NOTIFY` packets to the RFC 5737 documentation `NS` IPs), and `xfr-cycle-interval=5`. Whenever the zone is provisioned or updated via RFC 2136, PowerDNS sends a `NOTIFY` packet exclusively to `pdns-secondary`.
- **`pdns-secondary`** is configured with `secondary=yes`, `autosecondary=yes`, `allow-notify-from=172.30.53.10/32`, `disable-axfr=yes`, and `xfr-cycle-interval=5`. Provisioning registers `lab.example` as a secondary zone with primary `172.30.53.10` (and a supermaster entry for `172.30.53.10`) so `pdns-secondary` pulls the full zone over `AXFR` and converges quickly in its local SQLite database whenever the primary `SOA` serial advances.

### DNSSEC Signing (`pdnsutil secure-zone` / `rectify-zone`)

During provisioning (`scripts/provision.sh`):

1. `zone/lab.example.zone` is loaded into `pdns-primary`'s SQLite3 database (initialized from the schema shipped inside `powerdns/pdns-auth-49:4.9.20`).
2. `pdnsutil secure-zone lab.example` generates a throwaway ECDSAP256SHA256 CSK (algorithm 13) with `NSEC` and enables live DNSSEC signing (`DNSKEY`, `RRSIG`, and `NSEC` records).
3. `pdnsutil rectify-zone lab.example` computes the canonical `ordername` and `auth` metadata required for valid `NSEC` chains and authenticated denial of existence.
4. `pdnsutil check-zone lab.example` verifies the signed zone has zero errors.

### Recursor Validation & Local Trust Anchor

- **`pdns-recursor`** (`recursor/recursor.yml`) forwards queries for `lab.example` to `172.30.53.10` (`recursor.forward_zones`) and runs with strict DNSSEC validation enabled (`dnssec.validation: validate`).
- Because `lab.example` is a private lab zone with no real parent `.example` zone or registrar/registry `DS` delegation, `scripts/provision.sh` exports the zone's active DNSSEC key/DS material from `pdnsutil show-zone lab.example` into `generated/`:
  - `generated/recursor-trust-anchors.ds` (`DS` records in zone-file format), mounted and loaded via `dnssec.trustanchorfile: /etc/powerdns/recursor-trust-anchors.ds` in `recursor/recursor.yml` so recursive queries set the `ad` (Authenticated Data) flag on valid responses and return `NSEC`-backed `NXDOMAIN` answers.
  - `generated/trust-anchor.delv` (mounted read-only at `/etc/dns/trust-anchor.delv` in `dns-toolbox`) containing the CSK in BIND `trust-anchors { "lab.example." static-key 257 3 13 "..."; };` format so `delv -a /etc/dns/trust-anchor.delv +root=lab.example ...` can perform independent cryptographic validation from the client side.
- **Important**: This local trust anchor explicitly stands in for a real registrar/registry `DS` chain. In production DNSSEC, the parent zone publishes the `DS` record and the chain of trust anchors at the IANA root (`.`).

### RFC 2136 Dynamic Updates

- `pdns-primary` enables `dnsupdate=yes` with `allow-dnsupdate-from=172.30.53.20/32`.
- Provisioning generates a throwaway HMAC-SHA256 TSIG key (`lab-update-key`) via `pdnsutil generate-tsig-key`, binds it to `lab.example` with zone metadata (`ALLOW-DNSUPDATE-FROM`, `TSIG-ALLOW-DNSUPDATE`, `SOA-EDIT-DNSUPDATE INCREASE`, `ALSO-NOTIFY`), and writes `hmac-sha256:lab-update-key:<base64-secret>` to `generated/tsig-update.secret` (mounted read-only in `dns-toolbox` at `/etc/dns/tsig-update.secret`).
- When `dns-toolbox` runs `nsupdate -y ...` against `172.30.53.10`, `pdns-primary` authenticates the TSIG signature, inserts `dyn.lab.example. 60 IN A 198.51.100.42`, increments the `SOA` serial, rectifies/re-signs the zone, and sends `NOTIFY` so `pdns-secondary` converges to the updated serial.

---

## How to Run

### Prerequisites

- Docker Engine with Docker Compose v2 (`docker compose`)
- GNU Make (`make`)

### Common Commands

```bash
# Build toolbox image, start all 4 containers, initialize SQLite DBs,
# sign lab.example, export trust anchors & TSIG fixture, and trigger AXFR
make up

# Run all 7 automated assertions (includes a full make clean && make up check)
make test

# Show container health status and published-port table
make status

# Stop and remove containers/network while keeping data/ and generated/
make down

# Full teardown: stop containers, remove network/volumes, delete data/ and generated/
make clean
```

A saved passing output transcript from an actual run of `make test` is stored in [`tests/test-transcript.txt`](tests/test-transcript.txt).

### Example Manual Queries (via `dns-toolbox`)

```bash
# Authoritative query directly to primary
docker exec dns-toolbox dig @172.30.53.10 www.lab.example A

# Verify secondary SOA matches primary
docker exec dns-toolbox dig @172.30.53.11 lab.example SOA +short

# Validating recursive query (look for "ad" in flags)
docker exec dns-toolbox dig @172.30.53.12 +dnssec www.lab.example A

# Independent DNSSEC validation with delv (positive and negative)
docker exec dns-toolbox delv @172.30.53.12 -a /etc/dns/trust-anchor.delv +root=lab.example www.lab.example A
docker exec dns-toolbox delv @172.30.53.12 -a /etc/dns/trust-anchor.delv +root=lab.example doesnotexist.lab.example A
```

---

## Test Suite & Expected Results (`tests/run-tests.sh`)

`make test` runs `./tests/run-tests.sh` (`set -euo pipefail`). Every check makes explicit assertions with `PASS:` / `FAIL:` output and exits nonzero on any failure.

| Check | What It Verifies | Expected Passing Result |
| --- | --- | --- |
| **Check 1: Server health & configuration** | All 4 containers (`pdns-primary`, `pdns-secondary`, `pdns-recursor`, `dns-toolbox`) are running; `pdnsutil check-zone lab.example` succeeds on `pdns-primary` with zero errors; zero host ports are published (verified via both `docker inspect` and `docker-compose.yml`); no container runs with `privileged: true`. | `PASS` — all 4 containers healthy, zone clean, zero host ports, no privileged containers. |
| **Check 2: Primary authoritative answers** | `dig @172.30.53.10` returns exact values for `www.lab.example` `A` (`192.0.2.80`), `AAAA` (`2001:db8:53::80`), `web.lab.example` `CNAME` (`www.lab.example.`), `lab.example` `MX` (`10 mail.lab.example.`), and `TXT` (`"v=spf1 ip4:192.0.2.0/24 -all"`) with the `aa` flag set; `nonexistent.lab.example` returns `NXDOMAIN` with `aa`. | `PASS` — all baseline records and `NXDOMAIN` match exact values with `aa` set. |
| **Check 3: Secondary transfer** | Polls `pdns-secondary` (`172.30.53.11`) until its `SOA` serial matches `pdns-primary` exactly and it serves `www.lab.example` `A` (`192.0.2.80`) with the `aa` flag set. | `PASS` — secondary `SOA` serial matches primary and serves authoritative `www.lab.example`. |
| **Check 4: Recursor path** | `dns-toolbox` queries only `pdns-recursor` (`@172.30.53.12`) for `www.lab.example` `A` and `lab.example` `MX`, asserting exact answers, `SERVER: 172.30.53.12#53`, `ra` flag set, and `aa` flag **not** set. | `PASS` — answers arrive through the recursor (`ra` set, `aa` absent) with exact values. |
| **Check 5: DNSSEC validation** | Verifies `pdns-primary` serves `DNSKEY` and `RRSIG`; `dig @172.30.53.12 +dnssec www.lab.example A` returns `ad` + `192.0.2.80`; `delv` reports `; fully validated`; `doesnotexist.lab.example` returns `NXDOMAIN` with `ad`, `NSEC`, and `RRSIG`, and `delv` reports `; negative response, fully validated`. | `PASS` — positive answer and negative `NSEC` proof both cryptographically validate. |
| **Check 6: Dynamic update (RFC 2136)** | Idempotently sends `nsupdate` from `dns-toolbox` with `/etc/dns/tsig-update.secret` to set `dyn.lab.example. 60 IN A 198.51.100.42`; asserts primary serves `198.51.100.42` with an incremented `SOA` serial (`new_serial > old_serial`); rectifies/flushes cache as needed and asserts `delv` reports `; fully validated`; polls until `pdns-secondary` converges to `new_serial` and serves `198.51.100.42`. | `PASS` — dynamic record added, signed, validated via recursor, and replicated to secondary. |
| **Check 7: Clean teardown & reproducibility** | Executes `make clean` followed by `make up`, then re-runs Checks 2, 3, and 5 against the freshly provisioned stack (with newly generated DNSSEC keys and trust anchor). | `PASS` — fresh rebuild passes authoritative, secondary, and DNSSEC validation checks (`ALL 7 CHECKS PASSED`). |

---

## Honest Limits

This repository is an educational and verification **container lab**, **not** a production DNS deployment:

- **No real parent delegation or registrar `DS` chain**: `lab.example` is an isolated RFC 2606 name. The local trust anchor installed in `pdns-recursor` and `delv` stands in for a real parent zone, registry, and registrar `DS` delegation chain back to the public root zone.
- **Throwaway DNSSEC key lifecycle**: Zone keys are generated ephemerally on `make up` and destroyed on `make clean`. Production DNSSEC requires durable key storage (e.g., HSM or protected key vault), documented KSK/ZSK rollover procedures, and parent `DS` synchronization.
- **Throwaway RFC 2136 TSIG fixture**: Dynamic updates use a generated throwaway HMAC-SHA256 TSIG key (`lab-update-key`) restricted to the `dns-toolbox` container IP (`172.30.53.20/32`) inside the isolated bridge network. This proves the RFC 2136 protocol flow, not production key management, secret rotation, or multi-tenant authorization.
- **No anycast, HA, or load hardening**: All four containers run on a single Docker host with SQLite3 (`gsqlite3`) backends. There is no BGP anycast, no multi-region failover, no production query load testing, no Response Rate Limiting (RRL), and no DDoS protection.

---

## Credentials Note

There are **zero real credentials, private keys, or secrets** anywhere in this repository. Every DNSSEC keypair, trust anchor, SQLite database, and RFC 2136 TSIG update key is a throwaway lab fixture generated locally at provisioning time by `scripts/provision.sh` and written exclusively to the gitignored `generated/` and `data/` directories.
