# PacketFence v15.2.0 Local NAC Lab

Video: https://youtu.be/gt2VXXoW7Lk

A self-contained Network Access Control (NAC) lab running **PacketFence v15.2.0** on native Ubuntu Docker Engine using Inverse Inc.'s official `ghcr.io/inverse-inc/packetfence/*:v15.2.0` service images, official MariaDB (`10.11`), and official Redis (`7-alpine`).

This lab proves end-to-end PacketFence NAC workflows on a single workstation using strictly synthetic RFC 5737 fixtures:
- **Admin Web UI & REST API** reachable on `https://127.0.0.1:1443`
- **FreeRADIUS user authentication** (`Access-Accept` with role/VLAN attributes for valid credentials; `Access-Reject` for wrong password)
- **MAC Authentication Bypass (MAB) & role-based VLAN placement** (registered corporate node -> `corp-staff` / VLAN `100`; unregistered node -> `registration` / VLAN `20`)
- **Node registration & role visibility** via both the Admin REST API (`/api/v1/nodes`, `/api/v1/node/<mac>`) and `pfcmd`
- **Captive Portal** answering on `http://127.0.0.1:8080/captive-portal` and `https://127.0.0.1:8443/captive-portal`

---

## 1. What PacketFence Is & Lab Architecture

[PacketFence](https://www.packetfence.org/) is an open-source Network Access Control (NAC) platform maintained by Inverse Inc. (Akamai). In enterprise networks it enforces 802.1X, MAC Authentication Bypass (MAB), captive portal onboarding, endpoint fingerprinting, and dynamic role-to-VLAN assignment across switches and wireless controllers.

### Lab Topology

All 12 runtime services communicate over an isolated Docker Compose bridge network (`pf-net`, `172.30.0.0/24`). Only the two HAProxy edge containers publish ports, bound strictly to `127.0.0.1`:

```text
  Host (127.0.0.1 ONLY)                        Private Docker Network: pf-net (172.30.0.0/24)
  ─────────────────────                        ──────────────────────────────────────────────
  https://127.0.0.1:1443 ──► pf-haproxy-admin ──┬──► pf-httpd-admin-dispatcher (Admin Vue SPA)
                                                └──► pf-api-frontend ──► pf-pfperl-api (REST API / pfcmd)

  http://127.0.0.1:8080  ──┐
  https://127.0.0.1:8443 ──┴► pf-haproxy-portal ───► pf-httpd-portal (Captive Portal)

  Local authenticator substitute (radclient) ──────► pf-radiusd-auth (FreeRADIUS :1812)
                                                           │
                                                           ▼
                                                     pf-httpd-aaa (NAC policy engine :7070)

  Shared Backend & Control Plane (private pf-net only, ZERO host ports):
    • pf-pfconfig (:44444)   • pf-mariadb (mariadb:10.11)
    • pf-redis-cache         • pf-redis-queue (redis:7-alpine)

  One-shot Bootstrap Containers (Exited 0):
    • pf-init       (seeds conf/, raddb/, MariaDB pf-schema-15.2.sql, certs, synthetic fixtures)
    • pf-configgen  (runs PacketFence generateConfig() after pfconfig is healthy)
```

---

## 2. Official Docker Research & Honest Verdict

Before writing `docker-compose.yml`, we researched `github.com/inverse-inc/packetfence` (latest release tag `v15.2.0`), the official installation guide (`docs/installation/installation.asciidoc`), and the GHCR container registry (`docker manifest inspect`).

### What Upstream Publishes
1. **No official standalone `docker-compose.yml` exists.** The official installation documentation prescribes installing the `packetfence` DEB or RPM package on Debian 12 or RHEL 8.
2. **Systemd orchestrates containers on the host.** On a standard Debian/RHEL install, host `systemd` units launch individual PacketFence containers via `*-docker-wrapper` scripts using host bind mounts (`/usr/local/pf/conf`, `/usr/local/pf/var/run`, `/var/lib/mysql`), `--network=host`, host `/dev/log` syslog, and host `iptables`/D-Bus.
3. **Official `v15.2.0` service images DO exist on GHCR.** Verified live via `docker manifest inspect` and pulled directly in this lab:
   - `ghcr.io/inverse-inc/packetfence/pfconfig:v15.2.0`
   - `ghcr.io/inverse-inc/packetfence/pfperl-api:v15.2.0`
   - `ghcr.io/inverse-inc/packetfence/api-frontend:v15.2.0`
   - `ghcr.io/inverse-inc/packetfence/httpd.admin_dispatcher:v15.2.0`
   - `ghcr.io/inverse-inc/packetfence/haproxy-admin:v15.2.0`
   - `ghcr.io/inverse-inc/packetfence/httpd.aaa:v15.2.0`
   - `ghcr.io/inverse-inc/packetfence/radiusd-auth:v15.2.0`
   - `ghcr.io/inverse-inc/packetfence/httpd.portal:v15.2.0`
   - `ghcr.io/inverse-inc/packetfence/haproxy-portal:v15.2.0`
   - `ghcr.io/inverse-inc/packetfence/pfcmd:v15.2.0` (used as the base for `Dockerfile.init`)

### Honest Verdict

> **Verdict:** PacketFence's official Docker containers are **not a production-shaped standalone Docker Compose distribution** — upstream uses them as a **host-managed packaging and service-isolation convenience** tightly coupled to a Debian/RHEL host package and `systemd`.

Running the official GHCR images directly in standalone Docker Compose without a host `packetfence` package required a lightweight bootstrap image ([`Dockerfile.init`](Dockerfile.init), built `FROM ghcr.io/inverse-inc/packetfence/pfcmd:v15.2.0`) to extract the official `v15.2.0` `conf/` and `raddb/` templates from the upstream release tarball, load `pf-schema-15.2.sql`, generate TLS certificates, and work around **three concrete host-systemd assumptions we hit live**:

1. **Systemd `timedatectl` dependency in `pfconfig`:** If `general.timezone` differs from the container's `/etc/timezone`, `pfconfig` runs `sudo timedatectl set-timezone` and fails with:
   `System has not been booted with systemd as init system (PID 1). Can't operate. Failed to connect to bus: Host is down.`
   *Fix:* Leave `timezone=` empty in `config/pf.conf`.
2. **Host `/dev/log` syslog panic in Go services:** `httpd.admin_dispatcher` and `api-frontend` panic at startup with `panic: Unix syslog delivery error` when host `/dev/log` is absent.
   *Fix:* Set `LOG_OUTPUT=stdout` in the shared Compose environment.
3. **Host-network assumptions in `pfperl-api`, HAProxy, and FreeRADIUS:** `pfperl-api`'s default entrypoint binds only `127.0.0.1:22224` and `100.64.0.1:22224`, so we override it to `http://0.0.0.0:22224` on the private `pf-net` bridge. HAProxy configs are adapted to `pf-net` service DNS names, FreeRADIUS's status site is enabled, and non-MAC PAP requests are routed through `packetfence-local-auth` (`pflocal` SQL) so local `radclient` tests exercise real PacketFence user auth and policy evaluation.

In short: for a **production** PacketFence deployment, follow the official Debian 12 / RHEL 8 package + systemd installation. For a **local NetOps lab**, composing the official `ghcr.io/inverse-inc/packetfence/*:v15.2.0` images with our minimal init bootstrap is clean, reproducible, and runs unmodified official runtime binaries.

---

## 3. Published Ports & Network Isolation

| Service / Container | Image | Host Port Binding | Exposure |
| :--- | :--- | :--- | :--- |
| `haproxy-admin` (`pf-haproxy-admin`) | `ghcr.io/inverse-inc/packetfence/haproxy-admin:v15.2.0` | `127.0.0.1:1443 -> 1443/tcp` | Loopback only (Admin UI & `/api/v1` HTTPS) |
| `haproxy-portal` (`pf-haproxy-portal`) | `ghcr.io/inverse-inc/packetfence/haproxy-portal:v15.2.0` | `127.0.0.1:8080 -> 80/tcp`<br>`127.0.0.1:8443 -> 443/tcp` | Loopback only (Captive Portal HTTP & HTTPS) |
| `mariadb` (`pf-mariadb`) | `mariadb:10.11` | None | Private `pf-net` only |
| `redis-cache` (`pf-redis-cache`) | `redis:7-alpine` | None | Private `pf-net` only |
| `redis-queue` (`pf-redis-queue`) | `redis:7-alpine` | None | Private `pf-net` only |
| `pfconfig` (`pf-pfconfig`) | `ghcr.io/inverse-inc/packetfence/pfconfig:v15.2.0` | None | Private `pf-net` only |
| `pfperl-api` (`pf-pfperl-api`) | `ghcr.io/inverse-inc/packetfence/pfperl-api:v15.2.0` | None | Private `pf-net` only |
| `api-frontend` (`pf-api-frontend`) | `ghcr.io/inverse-inc/packetfence/api-frontend:v15.2.0` | None | Private `pf-net` only |
| `httpd.admin_dispatcher` (`pf-httpd-admin-dispatcher`) | `ghcr.io/inverse-inc/packetfence/httpd.admin_dispatcher:v15.2.0` | None | Private `pf-net` only |
| `httpd.aaa` (`pf-httpd-aaa`) | `ghcr.io/inverse-inc/packetfence/httpd.aaa:v15.2.0` | None | Private `pf-net` only |
| `radiusd-auth` (`pf-radiusd-auth`) | `ghcr.io/inverse-inc/packetfence/radiusd-auth:v15.2.0` | None | Private `pf-net` only |
| `httpd.portal` (`pf-httpd-portal`) | `ghcr.io/inverse-inc/packetfence/httpd.portal:v15.2.0` | None | Private `pf-net` only |

- **Zero forbidden ports bound:** Ports `3000, 3001, 5514, 5678, 8085, 8088, 8090, 8099, 9095` are completely unused (verified in [`evidence/01-docker-compose-ps.txt`](evidence/01-docker-compose-ps.txt)).
- **Synthetic fixtures only:** All lab IPs use RFC 5737 documentation space (`192.0.2.0/24`), locally-administered MACs (`02:00:00:*`), `.lab.example` hostnames, and synthetic lab-only credentials documented in [`testdata/fixtures.json`](testdata/fixtures.json) and [`testdata/README.md`](testdata/README.md).

### Role-to-VLAN Policy Map (`sw-access-01.lab.example` / `192.0.2.10`)

| Role | Assigned VLAN | Purpose |
| :--- | :--- | :--- |
| `default` | `10` | Default fallback VLAN |
| `registration` | `20` | Unregistered endpoint VLAN routed to captive portal |
| `isolation` | `30` | Quarantine / remediation VLAN |
| `corp-staff` | `100` | Authenticated corporate staff workstation VLAN |
| `guest` | `200` | Restricted guest network VLAN |

---

## 4. Runbook

All commands assume you are in `/home/muse/ag-lab/packetfence-nac-lab`.

### Start the Stack
```bash
docker compose up -d --build
docker compose ps -a
```
Wait until all 12 runtime containers report `(healthy)` and both one-shot containers (`pf-init`, `pf-configgen`) report `Exited (0)`.

### Run the Full Automated Verification Suite
```bash
./tests/run_tests.sh
```
Optionally save per-check raw artifacts to a directory with `./tests/run_tests.sh --output-dir /tmp/pf-check`. The script reads canonical fixtures from `testdata/fixtures.json` and exits `0` only if all 15 checks pass.

### Inspect Admin UI, API, and Nodes
- **Admin Web UI:** Open `https://127.0.0.1:1443` (accept the lab self-signed certificate) and log in with `admin` / `LabAdminPass2026!`.
- **Captive Portal:** Open `http://127.0.0.1:8080/captive-portal` or `https://127.0.0.1:8443/captive-portal`.
- **Query nodes via `pfcmd`:**
  ```bash
  docker exec pf-pfperl-api /usr/local/pf/bin/pfcmd node view all
  docker exec pf-pfperl-api /usr/local/pf/bin/pfcmd node view 02:00:00:10:00:01
  ```
- **Query nodes via Admin REST API:**
  ```bash
  TOKEN=$(curl -sk -X POST https://127.0.0.1:1443/api/v1/login \
    -H 'Content-Type: application/json' \
    -d '{"username":"admin","password":"LabAdminPass2026!"}' | jq -r '.token')
  curl -sk -H "Authorization: Bearer $TOKEN" https://127.0.0.1:1443/api/v1/node/02:00:00:10:00:01 | jq
  ```

### Run RADIUS / MAB Checks (Local Authenticator Substitute)
```bash
# Valid user -> Access-Accept + Filter-Id="corp-staff" + Tunnel-Private-Group-Id:0="100"
printf 'User-Name = "labuser1"\nUser-Password = "LabUserPass2026!"\nCalling-Station-Id = "02:00:00:10:00:01"\nNAS-IP-Address = 192.0.2.10\nNAS-Port = 1\nNAS-Port-Type = Ethernet\n' \
  | docker exec -i pf-radiusd-auth radclient -x 127.0.0.1:1812 auth LabRadiusSecret2026

# Wrong password -> Access-Reject
printf 'User-Name = "labuser1"\nUser-Password = "WrongLabPass2026!"\nCalling-Station-Id = "02:00:00:10:00:01"\nNAS-IP-Address = 192.0.2.10\nNAS-Port = 1\nNAS-Port-Type = Ethernet\n' \
  | docker exec -i pf-radiusd-auth radclient -x 127.0.0.1:1812 auth LabRadiusSecret2026

# MAB unregistered node -> Access-Accept + Filter-Id="registration" + Tunnel-Private-Group-Id:0="20"
printf 'User-Name = "020000100002"\nUser-Password = "020000100002"\nCalling-Station-Id = "02:00:00:10:00:02"\nNAS-IP-Address = 192.0.2.10\nNAS-Port = 2\nNAS-Port-Type = Ethernet\nService-Type = Call-Check\n' \
  | docker exec -i pf-radiusd-auth radclient -x 127.0.0.1:1812 auth LabRadiusSecret2026
```

### View Logs & Tear Down
```bash
docker compose logs -f radiusd-auth httpd.aaa
docker compose down        # stop and remove containers (preserves volumes)
docker compose down -v     # full clean teardown including MariaDB & conf volumes
```

---

## 5. What We Actually Observed

Every result below was captured live against the running stack and archived under `evidence/`:

| Check Area | Observed Live Result | Raw Evidence / Screenshot |
| :--- | :--- | :--- |
| **Stack Health & Ports** | 12/12 runtime containers `Up (healthy)`, `pf-init` and `pf-configgen` `Exited (0)`. Only `127.0.0.1:1443`, `127.0.0.1:8080`, and `127.0.0.1:8443` bound; 10 backend containers strictly private on `pf-net` (`172.30.0.0/24`). | [`evidence/01-docker-compose-ps.txt`](evidence/01-docker-compose-ps.txt) |
| **Admin Web UI & API** | `https://127.0.0.1:1443/` returns `302 Found -> /admin` (HTTP 200, `<title>PacketFence</title>`). `POST /api/v1/login` returns HTTP 200 with a 64-char bearer token; `/api/v1/system_summary` reports `version: "15.2.0"`, `db_version: "15.2"`. | [`evidence/02-admin-ui-and-api.txt`](evidence/02-admin-ui-and-api.txt)<br>[`evidence/admin-ui-login.png`](evidence/admin-ui-login.png)<br>[`evidence/admin-ui-nodes.png`](evidence/admin-ui-nodes.png) |
| **RADIUS User Auth** | `labuser1` / `LabUserPass2026!` returns `Access-Accept` with `Filter-Id = "corp-staff"`, `Tunnel-Type:0 = VLAN`, `Tunnel-Medium-Type:0 = IEEE-802`, `Tunnel-Private-Group-Id:0 = "100"`. Wrong password (`WrongLabPass2026!`) returns `Access-Reject`. | [`evidence/03-radius-auth-and-mab.txt`](evidence/03-radius-auth-and-mab.txt) |
| **RADIUS MAB & VLAN Placement** | Registered node `02:00:00:10:00:01` (`020000100001`) returns `Access-Accept` with `Filter-Id = "corp-staff"` and `Tunnel-Private-Group-Id:0 = "100"`. Unregistered node `02:00:00:10:00:02` (`020000100002`) returns `Access-Accept` with `Filter-Id = "registration"` and `Tunnel-Private-Group-Id:0 = "20"`. | [`evidence/03-radius-auth-and-mab.txt`](evidence/03-radius-auth-and-mab.txt) |
| **Node Visibility (`pfcmd` + API)** | Both `/api/v1/node/<mac>` and `pfcmd node view` confirm `02:00:00:10:00:01` (`ws-corp-01.lab.example`, owner `labuser1`, `status=reg`, `category=corp-staff`, `last_vlan=100`, `last_switch=192.0.2.10`) and `02:00:00:10:00:02` (`guest-laptop-01.lab.example`, `status=unreg`, `last_role=registration`, `last_vlan=20`). Switch `192.0.2.10` role-to-VLAN map confirmed via `/api/v1/config/switch/192.0.2.10`. | [`evidence/04-node-registration-pfcmd-api.txt`](evidence/04-node-registration-pfcmd-api.txt)<br>[`evidence/admin-ui-nodes.png`](evidence/admin-ui-nodes.png) |
| **Captive Portal** | Both `http://127.0.0.1:8080/captive-portal` and `https://127.0.0.1:8443/captive-portal` return HTTP `200 OK` (`<title>PacketFence Registration system</title>`), presenting *Username/password login* and *Guest signup* for `IP 192.0.2.102` / `MAC 02:00:00:10:00:02`. | [`evidence/05-captive-portal.txt`](evidence/05-captive-portal.txt)<br>[`evidence/captive-portal.png`](evidence/captive-portal.png) |
| **Full Automated Suite** | `./tests/run_tests.sh` passed **15/15 checks, 0 failures (`exit_code=0`)**. | [`evidence/06-full-test-run.txt`](evidence/06-full-test-run.txt) |

---

## 6. Known Limits

1. **No physical or virtual L2 802.1X switch-authenticator integration:** Full switch-authenticator enforcement — including EAPOL frames on an L2 access port, real 802.1Q VLAN tagging/port bouncing, SNMP traps, and RADIUS Change of Authorization (CoA) against a live switch — cannot be executed on a single Docker host without an external switch or dedicated L2 virtual switch/bridge topology (such as Open vSwitch + `hostapd`/supplicant namespaces).
2. **Local authenticator substitute used for RADIUS:** We proved PacketFence's real FreeRADIUS (`pf-radiusd-auth`) and AAA policy engine (`pf-httpd-aaa`) paths using `radclient` executed inside `pf-radiusd-auth` against `127.0.0.1:1812` with `NAS-IP-Address = 192.0.2.10`, `Calling-Station-Id`, and `Service-Type = Call-Check` (for MAB). Note that bare `radtest` omits `Calling-Station-Id`, which PacketFence's NAC authorize pipeline requires.
3. **Captive portal loopback IP-to-MAC mapping:** In production, an unregistered client arrives on the registration VLAN and PacketFence resolves its IP to a MAC via DHCP/ARP (`ip4log`). Because a local browser connects over `127.0.0.1`, `pf-haproxy-portal` defaults `X-Forwarded-For-Packetfence` to the synthetic unregistered node `192.0.2.102` (`02:00:00:10:00:02`) when unset, allowing the live captive portal to render its full registration workflow locally.
4. **Lab-only TLS & credentials:** Self-signed TLS certificates and synthetic credentials from `testdata/fixtures.json` are strictly for local loopback testing and must never be used in production.

---

## 7. Project Files

- [`docker-compose.yml`](docker-compose.yml) & [`Dockerfile.init`](Dockerfile.init) — Compose stack and lightweight v15.2.0 init/configgen image
- [`config/`](config/) & [`init/`](init/) — PacketFence lab configuration files and bootstrap scripts
- [`testdata/`](testdata/) — Canonical RFC 5737 fixtures (`fixtures.json`, `role-vlan-map.conf`, `seed-fixtures.sh`, `README.md`)
- [`tests/run_tests.sh`](tests/run_tests.sh) — 15-check automated live verification suite
- [`evidence/`](evidence/) — Raw observed outputs (`01-*.txt` through `06-*.txt`) and live PNG screenshots
- [`prompts/PROMPTS.md`](prompts/PROMPTS.md) — Chronological record of all prompts used to build and verify this lab
- [`narration.txt`](narration.txt) — Present-tense live lab walkthrough grounded strictly in observed results
