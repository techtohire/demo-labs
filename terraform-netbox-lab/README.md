# NetBox + Terraform Local NetOps Lab

A local, self-contained NetOps lab running on Ubuntu Linux with native Docker Engine demonstrating **NetBox as Source of Truth (SoT)** and **Terraform as the actuator**.

## What It Is

This lab models the intended network state for a simulated branch site (`Branch-Lab-01`) and proves a full two-stage **seed → read-back → render → round-trip mutation** workflow using strictly made-up RFC 5737 documentation IPs (`192.0.2.0/24`, `198.51.100.0/24`) and `.lab.invalid` hostnames:

1. **Stage 1 (`terraform/seed/`)**: Uses the official `e-breuninger/netbox` Terraform provider to seed NetBox with the branch site, two VLANs, two RFC 5737 prefixes, one branch router (`br01-rtr-01`) with two interfaces, and five IP addresses (including the router's primary IPv4).
2. **Stage 2 (`terraform/render/`)**: Has **zero shared Terraform state** with Stage 1. It queries NetBox back strictly via `data` sources (`netbox_site`, `netbox_vlans`, `netbox_prefixes`, `netbox_ip_addresses`, `netbox_devices`, `netbox_device_interfaces`) and renders `rendered/br01-rtr-01.cfg` via `templatefile()` and `local_file`.
3. **Round-Trip Proof**: Mutating network truth directly in NetBox via the REST API (or UI) and re-running Stage 2 immediately updates `rendered/br01-rtr-01.cfg`; reverting NetBox restores the baseline configuration byte for byte.

---

## Architecture & Data Flow

```mermaid
flowchart LR
    S1["Stage 1: terraform/seed<br/>(e-breuninger/netbox provider)"] -->|"Seed intended state<br/>(REST API write)"| NB["NetBox v4.4.10<br/>http://127.0.0.1:8085<br/>(Source of Truth)"]
    NB <--> PG["PostgreSQL 16<br/>(internal only)"]
    NB <--> RD["Valkey 8.1<br/>redis + redis-cache<br/>(internal only)"]
    NB -->|"Read back via data sources<br/>(no shared TF state)"| S2["Stage 2: terraform/render<br/>(netbox data + hashicorp/local)"]
    S2 -->|"templatefile() + local_file"| CFG["rendered/br01-rtr-01.cfg<br/>(Router Configuration)"]
    OP["Direct NetBox Change<br/>(API PATCH/POST or UI)"] -.->|"Round-trip mutation"| NB
    CFG -.->|"Re-run Stage 2:<br/>config follows truth"| S2
```

---

## Ports & Services

All containers use official images from Docker Hub (no custom `Dockerfile`). Only NetBox is published to the host, bound strictly to `127.0.0.1:8085` (avoiding `0.0.0.0` and forbidden ports `3000`, `5514`, `5678`, `8088`, `8090`, `8099`, `9095`).

| Service | Official Image | Host Port Binding | Internal Port | Healthcheck |
| --- | --- | --- | --- | --- |
| `netbox` | `docker.io/netboxcommunity/netbox:v4.4.10` | `127.0.0.1:8085->8080/tcp` | `8080/tcp` | `curl -sf http://localhost:8080/api/status/` |
| `netbox-worker` | `docker.io/netboxcommunity/netbox:v4.4.10` | None (internal only) | — | `ps -aux \| grep -v grep \| grep -q rqworker` |
| `postgres` | `docker.io/postgres:16-alpine` | None (internal only) | `5432/tcp` | `pg_isready -q -t 2 -d $POSTGRES_DB -U $POSTGRES_USER` |
| `redis` | `docker.io/valkey/valkey:8.1-alpine` | None (internal only) | `6379/tcp` | `valkey-cli --pass "$REDIS_PASSWORD" ping` (`PONG`) |
| `redis-cache` | `docker.io/valkey/valkey:8.1-alpine` | None (internal only) | `6379/tcp` | `valkey-cli --pass "$REDIS_PASSWORD" ping` (`PONG`) |

**Lab-Only Bootstrap Credentials** (defined in `env/netbox.env`, non-production):
- **Web UI URL**: `http://127.0.0.1:8085`
- **Superuser**: `admin` / `lab-netbox-demo-pass` (`admin@lab.invalid`)
- **API Token**: `0123456789abcdef0123456789abcdef01234567`

---

## Short Compose Runbook

Run all commands from `/home/muse/ag-lab/terraform-netbox-lab`:

- **Start the stack**:
  ```bash
  docker compose up -d
  ```
  *Note*: On a cold boot with a fresh PostgreSQL volume, NetBox runs initial Django database migrations before serving traffic. If the first `docker compose up -d` times out waiting for `netbox` health on slow disks, watch `docker compose logs -f netbox` until `Initialisation is done`, then re-run `docker compose up -d` so `netbox-worker` starts cleanly.
- **Check service status & healthchecks**:
  ```bash
  docker compose ps
  ```
- **Verify NetBox API health**:
  ```bash
  curl -sf http://127.0.0.1:8085/api/status/
  ```
- **Inspect NetBox & worker logs**:
  ```bash
  docker compose logs -f netbox netbox-worker
  ```
- **Stop stack (preserve volumes & seeded data)**:
  ```bash
  docker compose down
  ```
- **Full reset (remove containers and wipe database/cache volumes)**:
  ```bash
  docker compose down -v
  ```

---

## How to Run

### Terraform Execution Wrapper (`./scripts/tf.sh`)

`scripts/tf.sh` automatically uses a local `terraform` binary if installed on the host, or falls back to the official `docker.io/hashicorp/terraform:1.9` container image (`--network host`, host UID/GID mapping, shared `.terraform-plugin-cache`, and default `NETBOX_SERVER_URL=http://127.0.0.1:8085` + lab API token).

Check Terraform version:
```bash
./scripts/tf.sh --version
```

### Option 1: Run the Full Automated Demo & Round-Trip Test Suite

```bash
./tests/run_demo_tests.sh
```

This idempotent script runs all 6 verification steps end-to-end:
1. Docker Compose health & `127.0.0.1:8085` port-binding verification + `/api/status/` check.
2. Stage 1 (`terraform/seed`) `init`, `validate`, and `apply -auto-approve`.
3. NetBox REST API queries verifying the seeded site, VLANs, prefixes, IP addresses, router device, and interfaces.
4. Stage 2 (`terraform/render`) `init`, `validate`, and `apply -auto-approve` to generate `rendered/br01-rtr-01.cfg`.
5. Exact `grep` assertions proving all seeded values exist in `rendered/br01-rtr-01.cfg`.
6. Live round-trip proof: mutates VLAN 20 description and adds temporary IP `198.51.100.50/24` directly via NetBox API, re-runs Stage 2, verifies the rendered config diff, reverts both changes in NetBox, and re-runs Stage 2 to confirm baseline restoration.

### Option 2: Run Each Stage Manually

**Stage 1 — Seed NetBox:**
```bash
./scripts/tf.sh terraform/seed init
./scripts/tf.sh terraform/seed validate
./scripts/tf.sh terraform/seed apply -auto-approve
```

**Verify Seeded Objects via NetBox REST API:**
```bash
TOKEN="0123456789abcdef0123456789abcdef01234567"
curl -sf -H "Authorization: Token $TOKEN" http://127.0.0.1:8085/api/dcim/sites/?slug=branch-lab-01
curl -sf -H "Authorization: Token $TOKEN" http://127.0.0.1:8085/api/ipam/vlans/?site=branch-lab-01
curl -sf -H "Authorization: Token $TOKEN" http://127.0.0.1:8085/api/ipam/prefixes/?site=branch-lab-01
curl -sf -H "Authorization: Token $TOKEN" http://127.0.0.1:8085/api/ipam/ip-addresses/
curl -sf -H "Authorization: Token $TOKEN" http://127.0.0.1:8085/api/dcim/devices/?name=br01-rtr-01
```

**Stage 2 — Read NetBox Back & Render Router Config:**
```bash
./scripts/tf.sh terraform/render init
./scripts/tf.sh terraform/render validate
./scripts/tf.sh terraform/render apply -auto-approve
cat rendered/br01-rtr-01.cfg
```

---

## What We Observed

### Verified Runtime Versions & Stack Health

- **NetBox**: `4.4.10` (`4.4.10-Docker-3.4.2`), Django `5.2.9`, Python `3.12.3`, `rq-workers-running: 1` (verified via `GET http://127.0.0.1:8085/api/status/` returning HTTP `200`).
- **Database & Cache**: `docker.io/postgres:16-alpine`, `docker.io/valkey/valkey:8.1-alpine` (`redis` and `redis-cache`).
- **Terraform**: `Terraform v1.9.8 on linux_amd64` executed via official `docker.io/hashicorp/terraform:1.9` container (no local `terraform` binary on host).
- **Terraform Providers**: `e-breuninger/netbox v5.8.0` and `hashicorp/local v2.9.1`.
- **Docker Compose Health & Ports**: All 5 services (`netbox`, `netbox-worker`, `postgres`, `redis`, `redis-cache`) reported `(healthy)`; `ss -tlnp` and `docker compose port netbox 8080` confirmed listening strictly on `127.0.0.1:8085`.

### Verified Seeded NetBox Inventory (Stage 1: 17 Terraform Resources)

| Object Type | Count | Seeded Lab Values |
| --- | --- | --- |
| Site | 1 | `Branch-Lab-01` (`slug: branch-lab-01`, `active`) |
| VLANs | 2 | VID `10` `branch-mgmt` (`Branch management VLAN`), VID `20` `branch-users` (`Branch user access VLAN`) |
| Prefixes (RFC 5737) | 2 | `192.0.2.0/24` (VLAN 10, `Branch management subnet`), `198.51.100.0/24` (VLAN 20, `Branch user subnet`) |
| Router Device | 1 | `br01-rtr-01` (`LabNet` / `LabRouter-1000`, role `branch-router`, primary IPv4 `192.0.2.1/24`) |
| Router Interfaces | 2 | `GigabitEthernet0/0` (`192.0.2.1/24`, VLAN 10), `GigabitEthernet0/1` (`198.51.100.1/24`, VLAN 20) |
| IP Addresses (RFC 5737) | 5 | `192.0.2.1/24` (`br01-rtr-01.mgmt.lab.invalid`), `192.0.2.10/24` (`br01-sw-01.mgmt.lab.invalid`), `192.0.2.20/24` (`br01-ap-01.mgmt.lab.invalid`), `198.51.100.1/24` (`gw.users.lab.invalid`), `198.51.100.10/24` (`br01-printer-01.users.lab.invalid`) |

### Observed Rendered Router Config (`rendered/br01-rtr-01.cfg`)

Stage 2 produced a 47-line configuration file (baseline SHA1 `2878c01e980e155a6a86e354d03d7d17ce6678ef`). Excerpt:

```text
! ============================================================================
! Simulated Branch Router Configuration (Rendered from NetBox Source of Truth)
! Site:         Branch-Lab-01 (branch-lab-01)
! Description:  Simulated branch site for NetBox + Terraform lab
! Device:       br01-rtr-01
! Primary IPv4: 192.0.2.1
! ============================================================================
hostname br01-rtr-01
!
! --- Site VLANs (2) ---
vlan 10
 name branch-mgmt
 ! description: Branch management VLAN
vlan 20
 name branch-users
 ! description: Branch user access VLAN
!
! --- Site Prefixes (2) ---
! prefix 192.0.2.0/24 - Branch management subnet
! prefix 198.51.100.0/24 - Branch user subnet
!
! --- Router Interfaces (2) ---
interface GigabitEthernet0/0
 description Management interface - VLAN 10
 ip address 192.0.2.1/24
 no shutdown
interface GigabitEthernet0/1
 description User LAN gateway - VLAN 20
 ip address 198.51.100.1/24
 no shutdown
!
! --- NetBox IP Address Inventory (5) ---
ip host br01-rtr-01.mgmt.lab.invalid 192.0.2.1
...
ip host br01-printer-01.users.lab.invalid 198.51.100.10
end
```

### Observed Round-Trip Proof

Running `./tests/run_demo_tests.sh` exited `0` with **6/6 steps PASS**:

1. Mutated NetBox directly via API:
   - `PATCH /api/ipam/vlans/1/` → updated VLAN 20 description to `"Branch user access VLAN - updated in NetBox"`.
   - `POST /api/ipam/ip-addresses/` → added temporary RFC 5737 IP `198.51.100.50/24` (`br01-sensor-01.users.lab.invalid`).
2. Re-ran Stage 2 (`./scripts/tf.sh terraform/render apply -auto-approve`):
   - Terraform detected `ip_addresses: 5 -> 6` and replaced `rendered/br01-rtr-01.cfg` (new SHA1 `6629df0c360be26a7eff09a54738eee463a0f445`).
   - Observed unified diff:
     ```diff
      vlan 20
       name branch-users
     - ! description: Branch user access VLAN
     + ! description: Branch user access VLAN - updated in NetBox
     ...
     -! --- NetBox IP Address Inventory (5) ---
     +! --- NetBox IP Address Inventory (6) ---
     ...
     +ip host br01-sensor-01.users.lab.invalid 198.51.100.50
     +! ipam 198.51.100.50/24 | dns=br01-sensor-01.users.lab.invalid | desc=Temporary lab sensor added directly in NetBox
     ```
3. Reverted both mutations directly in NetBox (`DELETE` temporary IP + `PATCH` VLAN 20 description back) and re-ran Stage 2:
   - `rendered/br01-rtr-01.cfg` returned byte-for-byte to baseline SHA1 `2878c01e980e155a6a86e354d03d7d17ce6678ef` and NetBox IP count returned to `5`.

### Saved Evidence Artifacts

All raw outputs and live authenticated NetBox UI screenshots are stored under `evidence/`:

- `evidence/01-docker-compose-ps.txt` — `docker compose ps`, JSON container inspect, `docker compose port`, and `ss -tlnp` confirming `127.0.0.1:8085` only.
- `evidence/02-netbox-status.json` — Raw `GET /api/status/` JSON response.
- `evidence/03-test-run-full.txt` — Complete stdout/stderr log from `./tests/run_demo_tests.sh` (exit 0, 6/6 PASS).
- `evidence/04-netbox-api-seeded.json` — Raw NetBox REST API responses for sites, VLANs, prefixes, IP addresses, devices, and interfaces.
- `evidence/05-rendered-router-config.cfg` — Exact copy of baseline `rendered/br01-rtr-01.cfg`.
- `evidence/06-roundtrip-proof.txt` — Step 6 round-trip API mutation, Stage 2 re-render plan/diff, and clean revert log.
- `evidence/screenshots/01-netbox-site.png` — Live NetBox UI showing `Branch-Lab-01` (1 device, 2 prefixes, 2 VLANs).
- `evidence/screenshots/02-netbox-vlans-prefixes.png` — Live NetBox UI showing prefixes `192.0.2.0/24` (`branch-mgmt (10)`) and `198.51.100.0/24` (`branch-users (20)`).
- `evidence/screenshots/03-netbox-ip-addresses.png` — Live NetBox UI showing all 5 RFC 5737 IP addresses.
- `evidence/screenshots/04-netbox-device.png` — Live NetBox UI showing router `br01-rtr-01`, interfaces, and primary IPv4 `192.0.2.1`.

---

## Known Limits

- **Lab-only credentials & settings**: Uses static non-production passwords, a static v1 API token, and `LOGIN_REQUIRED=false` (so `/api/status/` responds without authentication). Do not expose outside `127.0.0.1` or reuse in production.
- **Single branch scope**: Models one simulated branch site (`Branch-Lab-01`) and one router (`br01-rtr-01`) using RFC 5737 documentation space (`192.0.2.0/24`, `198.51.100.0/24`) and `.lab.invalid` DNS names.
- **File-based configuration output**: Stage 2 renders a local configuration artifact (`rendered/br01-rtr-01.cfg`) rather than pushing configuration to a live router via NETCONF, RESTCONF, gNMI, or SSH.
- **Cold-boot migration time**: First startup on an empty PostgreSQL volume takes several minutes while NetBox applies Django migrations before reporting healthy; subsequent starts reusing existing volumes are quick.
- **Local Terraform state**: Both `terraform/seed/` and `terraform/render/` store Terraform state locally in their directories rather than using a shared remote backend.
