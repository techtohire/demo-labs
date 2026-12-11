# FreeRADIUS EAP-TLS Lab

A self-contained, reproducible Docker lab proving **mutual X.509 certificate authentication over RADIUS using EAP-TLS only**, including real OpenSSL Certificate Revocation List (CRL) enforcement.

## What This Lab Proves

This lab runs a hardened, EAP-TLS-only FreeRADIUS server and a containerized `eapol_test` supplicant on an isolated Docker bridge network to verify six core behaviors end to end:

1. **Healthy EAP-TLS-only server**: FreeRADIUS validates its configuration cleanly (`radiusd -C`), listens with zero published host ports, disables all password-based/legacy EAP methods (no MD5, GTC, PEAP, TTLS, or MSCHAPv2), and explicitly rejects any non-EAP RADIUS request.
2. **Valid client certificate accepted**: A client presenting a valid Lab CA-signed certificate (`client-valid@lab.local`) completes mutual TLS authentication and receives RADIUS `Access-Accept` (`SUCCESS`).
3. **Missing client certificate rejected**: A client attempting EAP-TLS without a client certificate or private key (`client-nocert@lab.local`) receives RADIUS `Access-Reject` (`FAILURE`).
4. **Untrusted CA certificate rejected**: A client presenting a structurally valid certificate signed by a separate untrusted CA (`client-untrusted@untrusted.local`) is rejected with OpenSSL `error 20 : unable to get local issuer certificate`, a fatal `unknown CA` TLS alert, and RADIUS `Access-Reject` (`FAILURE`).
5. **Revoked certificate rejected selectively via CRL**: A Lab CA-signed client certificate revoked in the CRL (`client-revoked@lab.local`) is rejected with OpenSSL `error 23 : certificate revoked`, a fatal `certificate revoked` TLS alert, and RADIUS `Access-Reject` (`FAILURE`), while an immediate re-test of `client-valid@lab.local` in the same run still returns `Access-Accept` (`SUCCESS`).
6. **Clean teardown and reproducibility**: Running `make clean && make up` deletes containers, network, and generated PKI artifacts, regenerates a fresh CA/CRL and certificates with new random 16-byte serial numbers, and reproduces valid acceptance, CRL revocation, and selective re-check cleanly.

---

## Topology

```text
+-----------------------------------------------------------------------------+
|  Isolated Docker Bridge Network: freeradius-eap-tls-lab-net                 |
|  Driver: bridge | Subnet: 172.29.181.0/24 | Published Host Ports: NONE      |
|                                                                             |
|   +-------------------------------+     +-------------------------------+   |
|   | eap-tls-supplicant            |     | eap-tls-freeradius            |   |
|   | hostname: supplicant.lab.local|     | hostname: radius.lab.local    |   |
|   | IPv4: 172.29.181.20           |     | IPv4: 172.29.181.10           |   |
|   |                               |     |                               |   |
|   | /usr/bin/eapol_test           |     | radiusd -f -xx -l stdout      |   |
|   | (Ubuntu 24.04 eapoltest pkg)  +---->+ UDP 1812 (auth) / 1813 (acct) |   |
|   | EAP-TLS over RADIUS           |     | EAP-TLS ONLY + OpenSSL CRL    |   |
|   | cap_drop: [ALL], user: ubuntu |     | cap_drop: [ALL]               |   |
|   +-------------------------------+     +-------------------------------+   |
|                  ^                                      ^                   |
|                  | docker exec                          | docker exec/logs  |
+------------------+--------------------------------------+-------------------+
                             Host (no published ports)
```

### Containers & Pinned Images

| Service | Container Name | Hostname | IPv4 Address | Image | Hardening |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `freeradius` | `eap-tls-freeradius` | `radius.lab.local` | `172.29.181.10` | `freeradius/freeradius-server:3.2.11-alpine` | `cap_drop: [ALL]`, `no-new-privileges:true`, `:ro` mounts, no `privileged: true` |
| `supplicant` | `eap-tls-supplicant` | `supplicant.lab.local` | `172.29.181.20` | `freeradius-eap-tls-lab-supplicant:ubuntu-24.04` (built from `ubuntu:24.04`) | `cap_drop: [ALL]`, `no-new-privileges:true`, `init: true`, non-root `ubuntu` user, `:ro` mounts, no `privileged: true` |

- **No floating `:latest` tags**: Both the official FreeRADIUS image (`freeradius/freeradius-server:3.2.11-alpine`) and the supplicant base image (`ubuntu:24.04`) use explicit pinned version tags.
- **How `eapol_test` is packaged**: `supplicant/Dockerfile` builds on `ubuntu:24.04` and installs the official Ubuntu `eapoltest` package (`2:2.10-21ubuntu0.4`, providing `/usr/bin/eapol_test` from upstream `wpa_supplicant`) along with `openssl`, copies the four test configs (`valid.conf`, `nocert.conf`, `untrusted.conf`, `revoked.conf`) into `/etc/eapol_test/`, and idles as the non-root `ubuntu` user.
- **Zero published host ports**: `docker-compose.yml` contains zero `ports:` declarations (`docker port` is empty for both containers). All commands and test runs execute through `docker exec` on the shared `freeradius-eap-tls-lab-net` bridge network (`172.29.181.0/24`).
- **CA key isolation**: Only `certs/ca-store/` (public `ca.crt`, `ca.crl`, and hash symlinks) and `certs/server/` are mounted read-only into `eap-tls-freeradius` (under `/opt/etc/raddb/certs/`, which the image symlinks at `/etc/raddb/certs/`). Only `certs/ca-store/` and `certs/clients/` are mounted read-only into `eap-tls-supplicant`. The CA private keys (`certs/ca/ca.key` and `certs/untrusted-ca/untrusted-ca.key`, mode `0600`) are **never** mounted into any container.

### Repository Layout

```text
.
├── docker-compose.yml              # Isolated bridge network & hardened container definitions
├── Makefile                        # certs, up, down, test, clean, status targets
├── scripts/
│   └── setup-ca.sh                 # Throwaway OpenSSL PKI & CRL generator (-> gitignored certs/)
├── freeradius/
│   ├── clients.conf                # RADIUS client stanza for 172.29.181.0/24 & 127.0.0.1
│   ├── mods-available/eap          # EAP-TLS-only configuration with strict TLS & CRL checks
│   └── sites-available/default     # Default virtual server rejecting non-EAP requests
├── supplicant/
│   ├── Dockerfile                  # Pinned Ubuntu 24.04 image with official eapoltest package
│   └── eapol_test/
│       ├── valid.conf              # Lab CA-signed valid client cert test
│       ├── nocert.conf             # Missing client cert/key negative test
│       ├── untrusted.conf          # Separate untrusted CA client cert negative test
│       └── revoked.conf            # Lab CA-signed revoked client cert negative test
├── tests/
│   ├── run-tests.sh                # Automated 6-check verification suite
│   └── transcript.txt              # Saved passing test transcript
├── README.md
└── narration.txt                   # Plain-spoken technical walkthrough script
```

---

## Certificate Plan

`scripts/setup-ca.sh` generates a complete, throwaway OpenSSL PKI under `certs/` (gitignored and never committed). Every run initializes a fresh CA database with a random 16-byte hex starting serial number and generates 2048-bit RSA keys with SHA-256 signatures.

| Artifact | Subject / Identity | Signed By | Key Usage / EKU / SAN | Output Path | Purpose |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Lab Root CA** | `O=FreeRADIUS EAP-TLS Lab, CN=Lab Root CA` | Self-signed (3650d) | `CA:true`; `digitalSignature, cRLSign, keyCertSign` | `certs/ca/ca.{crt,key}` & `certs/ca-store/ca.crt` | Trust anchor for FreeRADIUS and supplicant |
| **Server Cert** | `O=FreeRADIUS EAP-TLS Lab, CN=radius.lab.local` | Lab Root CA (365d) | `CA:FALSE`; `digitalSignature, keyEncipherment`; EKU `serverAuth`; SAN `DNS:radius.lab.local, DNS:freeradius, IP:172.29.181.10` | `certs/server/server.{crt,key}` | Authenticates FreeRADIUS to the supplicant |
| **Valid Client Cert** | `O=FreeRADIUS EAP-TLS Lab, CN=client-valid@lab.local` | Lab Root CA (365d) | `CA:FALSE`; `digitalSignature`; EKU `clientAuth`; SAN `email:client-valid@lab.local` | `certs/clients/client-valid.{crt,key}` | Positive test (`valid.conf`) -> `Access-Accept` |
| **Revoked Client Cert** | `O=FreeRADIUS EAP-TLS Lab, CN=client-revoked@lab.local` | Lab Root CA (365d) | `CA:FALSE`; `digitalSignature`; EKU `clientAuth`; SAN `email:client-revoked@lab.local` | `certs/clients/client-revoked.{crt,key}` | Immediately revoked in Lab CA DB (`keyCompromise`); negative CRL test (`revoked.conf`) -> `Access-Reject` |
| **Lab CA CRL & Hash Symlinks** | Issued by `Lab Root CA` (`default_crl_days = 30`) | Lab Root CA | PEM CRL listing `client-revoked@lab.local` serial | `certs/ca-store/ca.crl`, `<hash>.r0 -> ca.crl`, `<hash>.0 -> ca.crt` | Required by FreeRADIUS OpenSSL `ca_path` lookup so CRL revocation is enforced during TLS handshakes |
| **Untrusted Rogue CA** | `O=Untrusted External CA, CN=Untrusted Rogue CA` | Self-signed (3650d) | `CA:TRUE`; `digitalSignature, cRLSign, keyCertSign` | `certs/untrusted-ca/untrusted-ca.{crt,key}` | Separate external CA not trusted by FreeRADIUS |
| **Untrusted Client Cert** | `O=Untrusted External CA, CN=client-untrusted@untrusted.local` | Untrusted Rogue CA (365d) | `CA:FALSE`; `digitalSignature`; EKU `clientAuth`; SAN `email:client-untrusted@untrusted.local` | `certs/clients/client-untrusted.{crt,key}` | Negative test (`untrusted.conf`) -> `Access-Reject` (`unknown CA`) |

Additionally, `supplicant/eapol_test/nocert.conf` tests identity `client-nocert@lab.local` with `ca_cert` set to the Lab Root CA and `client_cert` / `private_key` intentionally omitted.

### Why the OpenSSL Hash Symlinks Matter

OpenSSL's `ca_path` CRL verification looks up revocation lists by the issuer's subject hash filename (`<hash>.r0`). `scripts/setup-ca.sh` computes both hashes with `openssl x509 -hash -noout` and `openssl crl -hash -noout` and creates `<hash>.0 -> ca.crt` and `<hash>.r0 -> ca.crl` inside `certs/ca-store/`. Without `<hash>.r0`, OpenSSL would not find the CRL in `ca_path` and would fail on a missing CRL rather than evaluating certificate revocation.

---

## FreeRADIUS EAP-TLS & TLS Settings

All settings below match `freeradius/mods-available/eap`, `freeradius/sites-available/default`, and `freeradius/clients.conf`:

### EAP & Virtual Server Policy
- **EAP-TLS only**: `default_eap_type = tls`, `ignore_unknown_eap_types = no`, and only `tls { tls = tls-common }` is configured inside `eap {}`. Password-based and legacy EAP types (MD5, GTC, PEAP, TTLS, MSCHAPv2) are omitted.
- **No non-EAP fallback**: `freeradius/sites-available/default` explicitly rejects any request missing an `EAP-Message` attribute in `authorize` (`if (!&EAP-Message) { reject }`).
- **RADIUS Message-Authenticator**: `require_message_authenticator = yes` is enforced for both `172.29.181.0/24` and `127.0.0.1` in `freeradius/clients.conf`.

### `tls-config tls-common` Settings

| Directive | Value | Notes |
| :--- | :--- | :--- |
| `private_key_file` | `/etc/raddb/certs/server/server.key` | Unencrypted (`-nodes`) throwaway lab server key; no `private_key_password` is set |
| `certificate_file` | `/etc/raddb/certs/server/server.crt` | Signed by Lab Root CA (`CN=radius.lab.local`) |
| `ca_file` | `/etc/raddb/certs/ca-store/ca.crt` | Lab Root CA certificate |
| `ca_path` | `/etc/raddb/certs/ca-store` | Directory containing `ca.crt`, `ca.crl`, `<hash>.0`, and `<hash>.r0` |
| `tls_min_version` | `"1.2"` | Legacy TLS 1.0 and TLS 1.1 are disabled |
| `tls_max_version` | `"1.3"` | Permits TLS 1.2–1.3 (`eapol_test` 2.10 negotiates TLS 1.2) |
| `cipher_list` | `ECDHE-ECDSA-AES256-GCM-SHA384:ECDHE-RSA-AES256-GCM-SHA384:ECDHE-ECDSA-AES128-GCM-SHA256:ECDHE-RSA-AES128-GCM-SHA256:ECDHE-ECDSA-CHACHA20-POLY1305:ECDHE-RSA-CHACHA20-POLY1305` | Modern ephemeral ECDHE AEAD ciphers only |
| `cipher_server_preference` | `yes` | Server enforces preferred cipher ordering |
| `ecdh_curve` | `""` | Empty string lets OpenSSL 3.x negotiate modern curves (X25519, P-256, etc.) |
| `check_crl` | `yes` | Enforces CRL checking for client certificates |
| `check_all_crl` | `yes` | Checks CRLs across the verification chain |
| `allow_expired_crl` | `no` | Rejects stale/expired CRLs |
| `cache { enable = no }` | Disabled | Disables TLS session resumption so every test runs a full cert + CRL handshake |
| `ocsp { enable = no }` | Disabled | No external OCSP responder in this offline lab |

---

## How to Run

### Prerequisites
- Docker Engine with Docker Compose v2 (`docker compose`)
- `openssl` (host CLI used by `scripts/setup-ca.sh` and `tests/run-tests.sh`)
- `make` and `bash`

### Make Targets

| Command | Action |
| :--- | :--- |
| `make up` | Runs `./scripts/setup-ca.sh` if `certs/` is missing, builds and starts both containers, and waits until FreeRADIUS logs `Ready to process requests`. |
| `make test` | Runs `./tests/run-tests.sh`, executing all 6 automated checks with hard assertions and exiting nonzero on any failure. |
| `make status` | Displays `docker compose ps` and inspects `freeradius-eap-tls-lab-net` container IPv4 addresses. |
| `make down` | Stops and removes containers and the bridge network (keeps generated `certs/`). |
| `make clean` | Stops and removes containers, volumes, and network, and deletes the generated `certs/` directory. |
| `make certs` | Explicitly runs `./scripts/setup-ca.sh` to regenerate all throwaway PKI artifacts and CRLs in `certs/`. |

### Quick Start

```bash
make up
make status
make test
make down
```

To run a single `eapol_test` case manually via `docker exec`:

```bash
docker exec eap-tls-supplicant \
  eapol_test -c /etc/eapol_test/valid.conf -a 172.29.181.10 -s lab-eap-tls-secret -t 10
```

---

## Expected Results

Running `make test` executes all six checks in `tests/run-tests.sh` and ends with `Summary: 6 passed, 0 failed`. A full saved passing transcript from this suite is stored in [`tests/transcript.txt`](tests/transcript.txt).

| Check | Scenario | Expected `eapol_test` Result | Expected FreeRADIUS / Host Evidence |
| :--- | :--- | :--- | :--- |
| **Check 1** | Server health & configuration | Containers `eap-tls-freeradius` and `eap-tls-supplicant` running | `docker port` empty (zero published host ports); `radiusd -C -X` reports `Configuration appears to be OK`; logs contain `Ready to process requests` |
| **Check 2** | Valid client cert (`valid.conf`) | Exit `0`, `RADIUS message: code=2 (Access-Accept)`, `SUCCESS` | Logs show `TLS-Client-Cert-Common-Name = "client-valid@lab.local"` and `Sent Access-Accept` |
| **Check 3** | No client cert (`nocert.conf`) | Nonzero exit, `EAP-TLS: Private key not configured`, `RADIUS message: code=3 (Access-Reject)`, `FAILURE` | Logs show `Sent Access-Reject` |
| **Check 4** | Untrusted CA cert (`untrusted.conf`) | Nonzero exit, `RADIUS message: code=3 (Access-Reject)`, `FAILURE` | Logs show `ERROR: (TLS) OpenSSL says error 20 : unable to get local issuer certificate`, `Alert write:fatal:unknown CA`, and `Sent Access-Reject` |
| **Check 5** | Revoked cert via CRL + selective proof (`revoked.conf`, then `valid.conf`) | `revoked.conf`: nonzero exit, `code=3 (Access-Reject)`, `FAILURE`. Immediate `valid.conf` re-check: exit `0`, `code=2 (Access-Accept)`, `SUCCESS` | Revoked logs show `TLS-Client-Cert-Common-Name = "client-revoked@lab.local"`, `ERROR: (TLS) OpenSSL says error 23 : certificate revoked`, `Alert write:fatal:certificate revoked`, and `Sent Access-Reject`; valid re-check returns `Access-Accept` |
| **Check 6** | Clean teardown & reproducibility (`make clean && make up`) | Rebuilt `valid.conf` -> `SUCCESS`; rebuilt `revoked.conf` -> `FAILURE`; rebuilt selective `valid.conf` -> `SUCCESS` | `certs/` removed and regenerated with a new random `server.crt` serial number; rebuilt FreeRADIUS enforces `error 23 : certificate revoked` on the revoked cert while accepting the valid cert |

---

## Honest Limits

This repository is a focused protocol and PKI verification lab. It is **not** a production Network Access Control (NAC) deployment:

- **Single containerized FreeRADIUS node**: Running one FreeRADIUS container is useful for repeatable protocol testing, not for production NAC architecture, policy orchestration, or operational monitoring.
- **No real switch or NAS authenticator in the path**: `eapol_test` stands in for the supplicant side and speaks EAP-over-RADIUS directly to FreeRADIUS over UDP 1812. There is no physical or virtual switch/AP acting as a Network Access Server (NAS).
- **No 802.1X port enforcement**: Because there is no real switchport, this lab does not enforce IEEE 802.1X controlled/uncontrolled port states, EAPOL frames on an Ethernet link, dynamic VLAN assignment, downloadable ACLs, or Change of Authorization (CoA).
- **No redundancy or high availability**: There is only a single FreeRADIUS instance with no primary/secondary failover, load balancing, or RADIUS proxy tier.
- **No production PKI**: The Lab CA is a throwaway local OpenSSL CA created by a shell script. Production concerns — hardware-backed CA keys (HSM), offline root with issuing intermediates, automated enrollment (SCEP/EST/ACME/MDM), certificate lifecycle and renewal, CRL distribution points (CDP), and OCSP responders — are intentionally out of scope.

---

## Credentials Note

- **Throwaway PKI fixtures only**: All private keys, certificates, and CRLs under `certs/` are throwaway lab fixtures generated fresh by `scripts/setup-ca.sh`. The `certs/` directory (and key/cert/CRL extensions) are excluded via `.gitignore` and are never committed to Git.
- **Unencrypted private keys**: All generated RSA keys are intentionally created unencrypted (`-nodes`, no passphrase) as throwaway lab fixtures, matching `scripts/setup-ca.sh` and `freeradius/mods-available/eap` (which omits `private_key_password`). Server and client fixture keys use mode `0644` so bind-mounted containers running with `cap_drop: [ALL]` (no `CAP_DAC_OVERRIDE`) can read them cleanly without elevated capabilities; CA private keys are kept at mode `0600` and are never mounted into any container.
- **Throwaway RADIUS shared secret**: The RADIUS shared secret `lab-eap-tls-secret` (used in `freeradius/clients.conf` and `tests/run-tests.sh`) is a documented, lab-only throwaway fixture restricted to the isolated `172.29.181.0/24` Docker bridge network with zero published host ports.
- **No real credentials**: There are no production secrets, real user credentials, or real organizational certificates anywhere in this repository.
