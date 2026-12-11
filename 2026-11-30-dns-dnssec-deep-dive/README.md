# DNS & DNSSEC Deep Dive — Hands-On BIND 9 Docker Lab

This lab accompanies the **DNS and DNSSEC Deep Dive: Resolution, Delegation, and the Chain of Trust** lesson video. It runs a self-contained, isolated DNS hierarchy and validating recursive resolver using the official ISC BIND 9 container image (`internetsystemsconsortium/bind9:9.20`), letting you walk real delegations by hand, inspect live DNSSEC records (`DNSKEY`, `RRSIG`, `DS`), validate a full chain of trust with `delv` and `dig`, tamper with a signed record to trigger `SERVFAIL` / bogus validation, and restore clean validation.

## Safety & Isolation Design

- **Zero published host ports:** There are no `ports:` mappings in `docker-compose.yml`. All queries run from inside the `toolbox` container via `docker compose exec`.
- **Internal-only network:** All containers sit on an isolated Docker bridge (`internal: true`, `172.30.53.0/24`) with no external internet routing.
- **Fictional names & documentation addressing:** Zone data uses the reserved `.example` TLD (`lab.example.`) with RFC 5737 TEST-NET-1 IPv4 addresses (`192.0.2.0/24`) and RFC 3849 IPv6 documentation addresses (`2001:db8:1::/48`).
- **No committed credentials:** No keys or secrets are stored in this repository. At startup, `lab-init` generates ephemeral ECDSA P-256 (`ECDSAP256SHA256`, algorithm 13) DNSSEC key pairs, signs all three zones with `dnssec-signzone`, and creates an ephemeral lab-fixture `rndc.key` inside the container volume (`/lab-state/conf/rndc.key`) solely for local `rndc reload` and `rndc flush` commands in Exercises 4 and 5.

## Lab Topology

All containers run `internetsystemsconsortium/bind9:9.20` (verified on BIND `9.20.31`):

| Service | Container | IP (`dns-lab-net`) | Role |
|---|---|---|---|
| `lab-init` | `dns-lab-init` | `172.30.53.5` | One-shot setup: generates KSK/ZSK keys, signs `.`, `example.`, and `lab.example.` with `dnssec-signzone`, links `DS` records, writes trust anchor & configs |
| `root-ns` | `dns-root-ns` | `172.30.53.10` | Authoritative server for lab root `.` (delegates `example.` with `NS`, glue `A`, and `DS`) |
| `tld-ns` | `dns-tld-ns` | `172.30.53.11` | Authoritative server for `example.` (delegates `lab.example.` with `NS`, glue `A`, and `DS`) |
| `auth-ns` | `dns-auth-ns` | `172.30.53.20` | Authoritative server for `lab.example.` (signed with `dnssec-signzone`, NSEC3 enabled) |
| `resolver` | `dns-resolver` | `172.30.53.30` | Validating recursive resolver (`dnssec-validation yes;`) configured with the lab root trust anchor |
| `toolbox` | `dns-toolbox` | `172.30.53.50` | Client container with `dig` and `delv` (`dns: [172.30.53.30]`) |

### Signing Method Used
This lab uses **explicit static signing with `dnssec-keygen` and `dnssec-signzone`** (`lab/scripts/init-lab.sh`):
- Each zone (`.`, `example.`, `lab.example.`) gets a fresh ZSK (`256`) and KSK (`257`) using `ECDSAP256SHA256` (algorithm 13).
- `dnssec-dsfromkey -2` generates SHA-256 `DS` records inserted into the parent zone before the parent is signed.
- `lab.example.` is signed with `-3 a1b2c3d4` (NSEC3), producing `/lab-state/zones/db.lab.example.signed` plus an untouched backup `/lab-state/zones/db.lab.example.signed.good`.
- Static signing makes Exercise 4 crystal clear: editing one `A` record inside `db.lab.example.signed` without re-signing leaves the existing `RRSIG` intact over the old data, immediately exposing signature tampering to the validator.

---

## Quick Start

```bash
cd lab
docker compose up -d
docker compose ps
```

To tear down everything (including the ephemeral volume and generated keys):

```bash
docker compose down -v
```

---

## Exercises

Run all commands from inside the `lab/` directory.

### Exercise 1: Walk the Delegation by Hand (`dig +norecurse` and `dig +trace`)

**1a. Query the lab root server (`172.30.53.10`) without recursion:**
```bash
docker compose exec toolbox dig @172.30.53.10 +norecurse www.lab.example A
```
Expected result: `ANSWER: 0`, `AUTHORITY` referral for `example. IN NS ns1.example.`, and `ADDITIONAL` in-bailiwick glue `ns1.example. IN A 172.30.53.11`:
```text
;; ->>HEADER<<- opcode: QUERY, status: NOERROR
;; flags: qr; QUERY: 1, ANSWER: 0, AUTHORITY: 1, ADDITIONAL: 2

;; AUTHORITY SECTION:
example.		300	IN	NS	ns1.example.

;; ADDITIONAL SECTION:
ns1.example.		300	IN	A	172.30.53.11
```

**1b. Follow the referral to the `example.` TLD server (`172.30.53.11`):**
```bash
docker compose exec toolbox dig @172.30.53.11 +norecurse www.lab.example A
```
Expected result: `ANSWER: 0`, `AUTHORITY` referral for `lab.example. IN NS ns1.lab.example.`, and `ADDITIONAL` glue `ns1.lab.example. IN A 172.30.53.20`:
```text
;; ->>HEADER<<- opcode: QUERY, status: NOERROR
;; flags: qr; QUERY: 1, ANSWER: 0, AUTHORITY: 1, ADDITIONAL: 2

;; AUTHORITY SECTION:
lab.example.		300	IN	NS	ns1.lab.example.

;; ADDITIONAL SECTION:
ns1.lab.example.	300	IN	A	172.30.53.20
```

**1c. Follow the referral to the authoritative server for `lab.example.` (`172.30.53.20`):**
```bash
docker compose exec toolbox dig @172.30.53.20 +norecurse www.lab.example A
```
Expected result: `flags: qr aa` (Authoritative Answer) returning the `CNAME` and target `A` record:
```text
;; ->>HEADER<<- opcode: QUERY, status: NOERROR
;; flags: qr aa; QUERY: 1, ANSWER: 2, AUTHORITY: 1, ADDITIONAL: 2

;; ANSWER SECTION:
www.lab.example.	300	IN	CNAME	web.lab.example.
web.lab.example.	300	IN	A	192.0.2.10
```

**1d. Run the automated referral trace from root down to `www.lab.example`:**
```bash
docker compose exec toolbox dig @172.30.53.30 +trace www.lab.example A
```
Expected result: Three sequential hops — `.` (`172.30.53.10`) -> `example.` (`172.30.53.11`, showing `NS`, `DS`, and `RRSIG`) -> `lab.example.` (`172.30.53.20`, returning `CNAME`, `A 192.0.2.10`, and `RRSIG`s).

---

### Exercise 2: Query the Signed Zone with `dig +dnssec`

**2a. Request `web.lab.example A` with DNSSEC records (`DO` bit set):**
```bash
docker compose exec toolbox dig @172.30.53.20 web.lab.example A +dnssec
```
Expected result: `EDNS: flags: do`, the `A` record (`192.0.2.10`), and its matching `RRSIG` (algorithm `13`, label count `3`, original TTL `300`, expiration/inception timestamps, ZSK key tag, signer `lab.example.`):
```text
;; ANSWER SECTION:
web.lab.example.	300	IN	A	192.0.2.10
web.lab.example.	300	IN	RRSIG	A 13 3 300 ... lab.example. ...
```

**2b. Inspect the zone's `DNSKEY` RRset (ZSK and KSK):**
```bash
docker compose exec toolbox dig @172.30.53.20 lab.example DNSKEY +dnssec +multi
```
Expected result: Two `DNSKEY` records — flag `256` (`ZSK`) and flag `257` (`KSK`) — plus `RRSIG DNSKEY` signatures (key IDs are randomly generated per lab initialization):
```text
lab.example.		300 IN DNSKEY 256 3 13 ( ... ) ; ZSK; alg = ECDSAP256SHA256 ; key id = ...
lab.example.		300 IN DNSKEY 257 3 13 ( ... ) ; KSK; alg = ECDSAP256SHA256 ; key id = ...
lab.example.		300 IN RRSIG DNSKEY 13 2 300 ( ... )
```

**2c. Inspect the parent `DS` record on `tld-ns` (`172.30.53.11`):**
```bash
docker compose exec toolbox dig @172.30.53.11 lab.example DS +dnssec
```
Expected result: A `DS` record whose key tag matches the `257` KSK from step 2b, algorithm `13`, digest type `2` (SHA-256), signed by `example.`.

---

### Exercise 3: Validate Through the Recursive Resolver (`delv` and `AD` Flag)

**3a. Validate `web.lab.example A` independently with `delv` using the lab root trust anchor:**
```bash
docker compose exec toolbox delv @172.30.53.30 -a /lab-state/conf/lab-trust-anchors.conf +root=. web.lab.example A
```
Expected result:
```text
; fully validated
web.lab.example.	300	IN	A	192.0.2.10
web.lab.example.	300	IN	RRSIG	A 13 3 300 ...
```

**3b. Query the validating recursive resolver with `dig +dnssec`:**
```bash
docker compose exec toolbox dig @172.30.53.30 web.lab.example A +dnssec
```
Expected result: `status: NOERROR` and `flags: qr rd ra ad` (`ad` = Authenticated Data; `aa` is absent because the response came via a recursive resolver):
```text
;; ->>HEADER<<- opcode: QUERY, status: NOERROR
;; flags: qr rd ra ad; QUERY: 1, ANSWER: 2, AUTHORITY: 0, ADDITIONAL: 1
```

**3c. Re-query 2 seconds later to observe caching and TTL countdown:**
```bash
sleep 2
docker compose exec toolbox dig @172.30.53.30 web.lab.example A
```
Expected result: Answer served straight from cache (`Query time: 0 msec`–`2 msec`) with a decremented TTL (e.g., `297` instead of `300`) and `ad` still set.

---

### Exercise 4: Negative Test — Tamper with a Signed Record (`SERVFAIL` / Bogus vs `+cd`)

**4a. Modify `web.lab.example` `A` (`192.0.2.10` -> `192.0.2.99`) in the signed zone file WITHOUT re-signing, reload `auth-ns`, and flush `resolver`'s cache:**
```bash
docker compose exec auth-ns sh -c "sed -i 's/192\.0\.2\.10/192.0.2.99/g' /lab-state/zones/db.lab.example.signed && rndc -s 127.0.0.1 -k /lab-state/conf/rndc.key reload lab.example"
docker compose exec resolver rndc -s 127.0.0.1 -k /lab-state/conf/rndc.key flush
```
Expected result: `zone reload queued`.

**4b. Query through the validating recursive resolver:**
```bash
docker compose exec toolbox dig @172.30.53.30 web.lab.example A +dnssec
```
Expected result: Validation fails (`Bogus`) and the resolver returns **`status: SERVFAIL`** with `ANSWER: 0` (and logs `validating web.lab.example/A: no valid signature found` / `RRSIG failed to verify`):
```text
;; ->>HEADER<<- opcode: QUERY, status: SERVFAIL
;; flags: qr rd ra; QUERY: 1, ANSWER: 0, AUTHORITY: 0, ADDITIONAL: 1
```

**4c. Confirm failure with `delv`:**
```bash
docker compose exec toolbox delv @172.30.53.30 -a /lab-state/conf/lab-trust-anchors.conf +root=. web.lab.example A
```
Expected result:
```text
;; resolution failed: failure
```

**4d. Send a non-validating query (`+cd`, Checking Disabled) to see what an unvalidated client would receive:**
```bash
docker compose exec toolbox dig @172.30.53.30 web.lab.example A +cd
```
Expected result: `status: NOERROR`, `flags: qr rd ra cd` (no `ad` flag), returning the tampered IP **`192.0.2.99`**:
```text
;; ANSWER SECTION:
web.lab.example.	300	IN	A	192.0.2.99
```

---

### Exercise 5: Restore the Clean Signed Zone and Verify Validation Passes Again

**5a. Restore the untouched signed zone backup, reload `auth-ns`, and flush `resolver`'s cache:**
```bash
docker compose exec auth-ns sh -c "cp /lab-state/zones/db.lab.example.signed.good /lab-state/zones/db.lab.example.signed && rndc -s 127.0.0.1 -k /lab-state/conf/rndc.key reload lab.example"
docker compose exec resolver rndc -s 127.0.0.1 -k /lab-state/conf/rndc.key flush
```

**5b. Re-query through the validating resolver:**
```bash
docker compose exec toolbox dig @172.30.53.30 web.lab.example A +dnssec
```
Expected result: `status: NOERROR`, `flags: qr rd ra ad`, and `web.lab.example. 300 IN A 192.0.2.10`.

**5c. Confirm full validation with `delv`:**
```bash
docker compose exec toolbox delv @172.30.53.30 -a /lab-state/conf/lab-trust-anchors.conf +root=. web.lab.example A
```
Expected result:
```text
; fully validated
web.lab.example.	299	IN	A	192.0.2.10
web.lab.example.	299	IN	RRSIG	A 13 3 300 ...
```

---

## Official References

- RFC 1034 — Domain Names: Concepts and Facilities: https://datatracker.ietf.org/doc/html/rfc1034
- RFC 1035 — Domain Names: Implementation and Specification: https://datatracker.ietf.org/doc/html/rfc1035
- RFC 2308 — Negative Caching of DNS Queries: https://datatracker.ietf.org/doc/html/rfc2308
- RFC 4033 — DNS Security Introduction and Requirements: https://datatracker.ietf.org/doc/html/rfc4033
- RFC 4034 — Resource Records for the DNS Security Extensions: https://datatracker.ietf.org/doc/html/rfc4034
- RFC 4035 — Protocol Modifications for the DNS Security Extensions: https://datatracker.ietf.org/doc/html/rfc4035
- ISC BIND 9 Administrator Reference Manual (ARM): https://bind9.readthedocs.io/en/v9.20/
