# BIND 9 DNSSEC Lab (`lab.example.`)

A self-contained, reproducible Dockerized DNSSEC lab running official ISC BIND 9.20 (`internetsystemsconsortium/bind9:9.20`). It demonstrates authoritative zone signing, explicit trust-anchor wiring, recursive validation (`delv` and RFC 6840 `AD`/`CD`/`DO` flag behavior), tamper detection (`bogus` / `SERVFAIL`), clean restoration, and fresh rebuild reproducibility—entirely inside private Docker networks with **zero published host ports**.

---

## What This Lab Proves

1. **Authoritative DNSSEC signing works end-to-end**: `auth` serves `lab.example.` with both Key Signing Key (KSK, flags `257`) and Zone Signing Key (ZSK, flags `256`) `DNSKEY` records and cryptographic `RRSIG` signatures over zone data.
2. **Explicit DS trust linkage**: The SHA-256 `DS` digest derived directly from the generated KSK via `dnssec-dsfromkey -2` matches the trust anchor wired into the validating resolver and `delv`.
3. **Validating resolution succeeds with RFC 6840 flag semantics**: `delv` reports `; fully validated`, `dig +dnssec +adflag` receives `NOERROR` with the `ad` (Authentic Data) flag and `RRSIG`, and `dig +noadflag +nodnssec` receives `NOERROR` without the `ad` flag.
4. **Tampering without re-signing is caught and rejected**: Modifying `app.lab.example.` from `192.0.2.10` to `192.0.2.99` in the signed zone without re-signing causes the validating resolver to mark the response `bogus` and return `SERVFAIL`, and causes `delv` to fail validation. By contrast, querying the resolver with `+cd` (Checking Disabled) or querying `auth` directly still returns the tampered IP (`192.0.2.99`), proving the `SERVFAIL` is cryptographic rejection rather than an upstream outage.
5. **Restore and clean reproducibility**: Restoring the pristine signed zone immediately restores valid answers, and `make clean && make up` regenerates fresh keys, signatures, and trust anchors that pass the entire test suite from scratch.

---

## Topology Summary

All three containers use the pinned official image `internetsystemsconsortium/bind9:9.20`. No `ports:` mappings exist anywhere in `docker-compose.yml`; all DNS queries and administrative commands are executed inside the private networks via `docker compose exec`.

```text
+------------------------------------------------------------------------+
|  client_net (10.53.1.0/24)                                             |
|                                                                        |
|   +------------------------+          +-----------------------------+  |
|   | client                 |  DNS     | resolver                    |  |
|   | bind9-dnssec-client    +--------->| bind9-dnssec-resolver       |  |
|   | 10.53.1.10             | (valid.) | 10.53.1.53                  |  |
|   |                        |          | recursion: 10.53.1.0/24     |  |
|   | (dig, delv, dsfromkey) |          | dnssec-validation: yes      |  |
|   +-----------+------------+          +--------------+--------------+  |
|               |                                      |                 |
+---------------+--------------------------------------+-----------------+
                | 10.53.2.100                          | 10.53.2.10
                | (direct non-validating               | (static-stub
                |  diagnostic queries)                 |  upstream query)
+---------------+--------------------------------------+-----------------+
|  auth_net (10.53.2.0/24)                             v                 |
|                                       +-----------------------------+  |
|                                       | auth                        |  |
|                                       | bind9-dnssec-auth           |  |
|                                       | 10.53.2.53                  |  |
|                                       | recursion: no               |  |
|                                       | zone: lab.example. (signed) |  |
|                                       +-----------------------------+  |
+------------------------------------------------------------------------+
```

### Services & Addressing (RFC 1918 / RFC 5737)

| Service | Container Name | Network(s) & IP(s) | Role |
| :--- | :--- | :--- | :--- |
| `auth` | `bind9-dnssec-auth` | `auth_net`: `10.53.2.53` | Authoritative-only server (`recursion no;`) serving signed `lab.example.` |
| `resolver` | `bind9-dnssec-resolver` | `client_net`: `10.53.1.53`<br>`auth_net`: `10.53.2.10` | Validating recursive resolver (`allow-recursion` restricted to `10.53.1.0/24` and `127.0.0.1`) |
| `client` | `bind9-dnssec-client` | `client_net`: `10.53.1.10`<br>`auth_net`: `10.53.2.100` | Diagnostic toolbox (`dig`, `delv`, `dnssec-dsfromkey`); mounts `./generated:/lab/generated:ro` |

### Fictional Zone Records (`lab.example.`)

All application host records use RFC 5737 documentation IPv4 ranges; nameserver glue uses the private `auth_net` RFC 1918 address:

| Owner Name | Type | RDATA | Purpose |
| :--- | :--- | :--- | :--- |
| `ns1.lab.example.` | `A` | `10.53.2.53` | Authoritative nameserver address on `auth_net` |
| `app.lab.example.` | `A` | `192.0.2.10` | Primary validation & tamper test target (tampered to `192.0.2.99` in Check 4) |
| `web.lab.example.` | `A` | `198.51.100.20` | Secondary signed host record |
| `api.lab.example.` | `A` | `203.0.113.30` | Tertiary signed host record |

---

## How Signing Works

Signing is handled explicitly by `scripts/setup.sh`, which runs inside an ephemeral `internetsystemsconsortium/bind9:9.20` container (so no host BIND tools are required) and is invoked automatically by `make up`.

1. **Algorithm choice — `ECDSAP256SHA256` (DNSSEC algorithm `13`)**:
   - Designated **MUST-implement** for signing and validation by RFC 8624.
   - Supported natively across BIND 9.20 tooling (`dnssec-keygen`, `dnssec-signzone`, `dnssec-dsfromkey`, `named`, `delv`).
   - Fast key generation and signing with compact keys and signatures (reducing UDP packet size and fragmentation risk compared to legacy RSA keys).
2. **Separate KSK and ZSK generation (`dnssec-keygen`)**:
   - **KSK (Key Signing Key, flags `257`)**: Generated with `dnssec-keygen -a ECDSAP256SHA256 -f KSK`. Signs the `DNSKEY` RRset and anchors external trust via its `DS` hash.
   - **ZSK (Zone Signing Key, flags `256`)**: Generated with `dnssec-keygen -a ECDSAP256SHA256`. Signs the zone's operational RRsets (`SOA`, `NS`, `A`, `NSEC`).
   - Both key pairs are written fresh into the gitignored `generated/keys/` directory.
3. **Zone signing (`dnssec-signzone`)**:
   - Signs `auth/zones/db.lab.example` into `generated/zones/db.lab.example.signed`.
   - Saves an untouched copy at `generated/zones/db.lab.example.signed.good` so `scripts/restore.sh` can cleanly undo the Check 4 tamper test.
4. **DS calculation (`dnssec-dsfromkey -2`)**:
   - Computes the SHA-256 (digest type `2`) Delegation Signer (`DS`) record from the KSK `.key` file, writing `generated/ds.txt` and formatting `generated/trust-anchors.conf`.
5. **Pre-flight validation**:
   - Runs `named-checkconf` on the BIND configs and `named-checkzone` on the signed zone before containers start.

---

## How the Validator's Trust Is Wired

This is a single-zone lab with **no public root (`.`) or parent (`example.`) zone container**. Instead of following a live delegation chain down from the root zone, the lab wires trust for `lab.example.` directly into the validating resolver:

1. `scripts/setup.sh` generates `generated/trust-anchors.conf` from the KSK's SHA-256 `DS` record:
   ```bind
   trust-anchors {
       "lab.example." static-ds <keytag> 13 2 "<sha256-digest>";
   };
   ```
2. `resolver/named.conf` enables `dnssec-validation yes;`, includes `/etc/bind/generated/trust-anchors.conf`, and routes queries for `lab.example.` directly to `auth` (`10.53.2.53`) via a `static-stub` zone:
   ```bind
   zone "lab.example" {
       type static-stub;
       server-addresses { 10.53.2.53; };
   };
   ```
3. Inside `client`, `delv` uses the exact same trust-anchor file with `+root=lab.example` (since the anchor is scoped to `lab.example.` rather than `.`): `delv @10.53.1.53 -a /lab/generated/trust-anchors.conf +root=lab.example app.lab.example A`. This lets `delv` independently verify the cryptographic chain from the configured `DS` anchor down through the `DNSKEY` and `RRSIG` to the `A` record.

---

## RFC 6840 Flag Behavior Summary

DNSSEC validation relies on three protocol flags that clients and validating resolvers coordinate via RFC 6840:

- **`DO` (DNSSEC OK — EDNS0 OPT header bit; `dig +dnssec` / `+nodnssec`)**: Tells the server the client understands DNSSEC and wants `RRSIG` and denial-of-existence records included in the response.
- **`AD` (Authentic Data — DNS header bit; `dig +adflag` / `+noadflag`)**: Per RFC 6840 §5.7–5.8, a validating resolver sets `AD=1` in a response **only** if (1) every RRset in the Answer and Authority sections cryptographically validates, **and** (2) the query requested validation status by setting either `AD=1` (`+adflag`) or `DO=1` (`+dnssec`). Modern `dig` sends `+adflag` by default, so explicitly passing `+noadflag +nodnssec` causes the resolver to return a valid `NOERROR` answer **without** the `ad` header flag.
- **`CD` (Checking Disabled — DNS header bit; `dig +cd`)**: Per RFC 6840 §5.9, instructs the validating resolver to bypass DNSSEC signature checks on cache miss and return raw upstream answers—even if they are `bogus`—without setting `AD=1` for unvalidated or bogus data (note that BIND 9.20 may still set `AD=1` when serving an already-cached, previously validated RRset to a client that sent `AD=1`/`DO=1`). This is the standard diagnostic tool for separating cryptographic validation failures from network or authoritative server outages.

| Query Mode | `dig` Flags | Good Zone Result | Tampered Zone Result |
| :--- | :--- | :--- | :--- |
| Validating + DNSSEC records | `@10.53.1.53 +dnssec +adflag` | `NOERROR`, `ad` + `ra` flags, `192.0.2.10` + `RRSIG` | `SERVFAIL`, no answer (`bogus`) |
| Validating, client opts out of `AD`/`DO` | `@10.53.1.53 +noadflag +nodnssec` | `NOERROR`, `ra` flag, **no `ad` flag**, `192.0.2.10` | `SERVFAIL`, no answer (`bogus`) |
| Bypass validation on resolver | `@10.53.1.53 +cd` | `NOERROR`, `192.0.2.10` (no `ad` if uncached; cached validated data may retain `ad`) | `NOERROR`, **no `ad` flag**, `192.0.2.99` |
| Direct authoritative query | `@10.53.2.53 +norecurse` | `NOERROR`, `aa` flag, `192.0.2.10` | `NOERROR`, `aa` flag, `192.0.2.99` |

---

## How to Run

### Makefile Targets

```bash
make up      # Run scripts/setup.sh (generate keys, sign zone, write trust anchor) and start containers
make test    # Execute ./tests/run-tests.sh (Checks 1–6 with hard assertions)
make status  # Show running container status
make down    # Stop and remove containers and private networks
make clean   # Tear down containers/networks and remove generated/
```

A saved transcript of a full passing test run is recorded in [tests/transcript.txt](tests/transcript.txt).

### Expected Results Per Check (`make test`)

| Check | What It Runs | Expected Result |
| :--- | :--- | :--- |
| **Check 1 — Signed zone live** | Direct queries from `client` to `auth` (`10.53.2.53`) for `app.lab.example A` (with and without `+dnssec`) and `lab.example DNSKEY +dnssec`. | `NOERROR` + `aa` flag, `192.0.2.10`, covering `RRSIG` for `A`, plus both KSK (`257`) and ZSK (`256`) `DNSKEY` records with covering `RRSIG`. |
| **Check 2 — DS linkage** | Runs `dnssec-dsfromkey -2` on the KSK in `/lab/generated/keys/` inside `client` and compares against `/lab/generated/ds.txt` and `/lab/generated/trust-anchors.conf`. | Valid SHA-256 `DS` (`alg 13`, `digest type 2`) whose keytag and hex digest match both `ds.txt` and `trust-anchors.conf`. |
| **Check 3 — Validation passes** | Runs `delv @10.53.1.53 -a /lab/generated/trust-anchors.conf +root=lab.example app.lab.example A`, `dig +dnssec +adflag`, and `dig +noadflag +nodnssec` via `resolver`. | `delv` exits `0` with `; fully validated` and `192.0.2.10`; `dig +dnssec +adflag` returns `NOERROR`, `ad` + `ra`, `192.0.2.10`, and `RRSIG`; `dig +noadflag +nodnssec` returns `NOERROR` and `192.0.2.10` without `ad`. |
| **Check 4 — Negative test (tamper without re-signing)** | Runs `./scripts/tamper.sh` (rewrites `192.0.2.10` → `192.0.2.99` in the signed zone without re-signing, reloads `auth`, flushes `resolver`), then queries with `dig +dnssec +adflag`, `delv` (via `resolver` and directly against `auth`), `dig +cd`, and direct `dig @10.53.2.53`. | Validating `dig` returns `SERVFAIL` with no answer and `resolver` logs `RRSIG failed to verify`; `delv` reports `;; resolution failed: failure` via `resolver` and `;; validating app.lab.example/A: no valid signature found` / `;; resolution failed: RRSIG failed to verify` directly against `auth` (never `; fully validated` or `192.0.2.99`); `dig +cd` via `resolver` and direct `dig @10.53.2.53` return `NOERROR` and tampered `192.0.2.99` (no `ad`). |
| **Check 5 — Restore** | Runs `./scripts/restore.sh` (restores `db.lab.example.signed.good`, reloads `auth`, flushes `resolver`) and re-runs Checks 1 and 3. | `app.lab.example.` resolves to `192.0.2.10` again, `delv` reports `; fully validated`, and `dig +dnssec +adflag` shows the `ad` flag. |
| **Check 6 — Clean teardown and reproducibility** | Asserts zero published host ports in `docker compose config`, records pre-clean KSK key material, runs `make clean && make up`, verifies newly generated keys differ, and re-runs Checks 1–5 (`./tests/run-tests.sh --no-repro`). | Zero published ports confirmed, fresh KSK/ZSK generated on rebuild, and Checks 1–5 all pass cleanly. |

---

## Honest Limits

- **Not the public root-to-zone chain of trust**: Wiring a `static-ds` trust anchor for `lab.example.` directly into the resolver proves DNSSEC cryptographic signing, DS-to-KSK binding, signature verification, and bogus rejection—but it is **not** a simulation of the public DNSSEC hierarchy rooted at `.`. In production, operators must publish `DS` records into the parent zone through a registrar/registry, maintain live delegation consistency across root → TLD → domain, and coordinate parent/child updates during key transitions. Multi-signer DNSSEC setups are also out of scope.
- **`SERVFAIL` is the designed failure mode of validation failure**: When a signed RRset fails validation (`bogus`), returning `SERVFAIL` to validating clients is intentional protective behavior—not an availability bug. DNSSEC prioritizes data integrity over returning tampered or unverifiable records.
- **Automated key rollover is out of scope**: This lab uses explicit one-shot `dnssec-keygen` + `dnssec-signzone` signing rather than BIND's automated `dnssec-policy` / `inline-signing` lifecycle. KSK/ZSK rollover state machines, `CDS`/`CDNSKEY` signaling, and scheduled `RRSIG` re-signing before signature expiration are intentionally omitted so every signing artifact remains transparent and easy to inspect.

---

## Documented Throwaway Lab Fixtures

- **Ephemeral DNSSEC zone keys (`generated/keys/`)**: Both the KSK and ZSK are generated fresh by `scripts/setup.sh` inside the gitignored `generated/` directory on every `make up` after a `make clean`. They are never committed to version control and never leave this local lab environment.
- **Throwaway `rndc.key` (`generated/rndc.key`)**: Generated fresh by `rndc-confgen -a -k rndc-key` during setup solely so `scripts/tamper.sh` and `scripts/restore.sh` can issue local loopback (`127.0.0.1:953`) `rndc reload` and `rndc flush` commands inside the `auth` and `resolver` containers. It is a throwaway local fixture excluded from version control and wiped by `make clean`.
