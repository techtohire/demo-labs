# PacketFence NAC Lab — Synthetic Test Fixtures (`testdata/`)

This directory is the canonical source of truth for all synthetic NetOps lab fixtures used across Docker Compose provisioning, automated verification (`tests/`), evidence capture, and documentation.

## Synthetic Data & Safety Guarantee

All fixtures in this directory are **100% synthetic and lab-only**:

- **IPv4 addresses**: Strictly RFC 5737 documentation blocks (`192.0.2.0/24` TEST-NET-1, `198.51.100.0/24` TEST-NET-2, `203.0.113.0/24` TEST-NET-3), plus `127.0.0.1` loopback for local UI/portal bindings. Zero public or corporate IPs.
- **MAC addresses**: Strictly locally-administered unicast addresses under `02:00:00:xx:xx:xx` (IEEE 802 locally-administered bit set, multicast bit clear).
- **Hostnames & emails**: Strictly under the RFC 2606 reserved `.lab.example` domain (`*.lab.example`, `*@lab.example`).
- **Credentials & secrets**: Obviously fake lab-only placeholder values (`LabAdminPass2026!`, `LabUserPass2026!`, `LabRadiusSecret2026`). Zero real secrets, zero real user or customer data.

## Files in `testdata/`

| File | Purpose |
| --- | --- |
| [`fixtures.json`](./fixtures.json) | Machine-readable canonical source of truth for endpoints, admin/test credentials, roles, VLAN map, switch/NAS, nodes, and expected RADIUS test outcomes. |
| [`role-vlan-map.conf`](./role-vlan-map.conf) | PacketFence `roles.conf` and `switches.conf` reference mapping `sw-access-01.lab.example` (`192.0.2.10`) with `VlanMap=Y`, `RoleMap=Y`, and all 5 role-to-VLAN assignments. |
| [`seed-fixtures.sh`](./seed-fixtures.sh) | Idempotent helper script supporting fixture validation (`--mode validate`), shell variable export/sourcing (`--mode print-env` or `source`), MariaDB seed SQL generation (`--mode sql`), and PacketFence Admin REST API seeding (`--mode api`). |
| [`README.md`](./README.md) | This inventory and safety attestation. |

## Fixture Inventory

### 1. Accounts (Synthetic Lab-Only)

| Role | Username / PID | Password | Email | Department / Role |
| --- | --- | --- | --- | --- |
| Admin UI / API | `admin` | `LabAdminPass2026!` | `admin@lab.example` | PacketFence Admin |
| Test User | `labuser1` | `LabUserPass2026!` | `labuser1@lab.example` | `NetOps-Lab` / `corp-staff` (VLAN `100`) |
| Negative Test | `labuser1` | `WrongLabPass2026!` | — | Expected RADIUS `Access-Reject` |

### 2. Endpoint Nodes

| Label | MAC Address | Hostname | IP (RFC 5737) | Owner | Status | Assigned / Expected Role | Expected VLAN |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Registered corporate workstation | `02:00:00:10:00:01` | `ws-corp-01.lab.example` | `192.0.2.101` | `labuser1` | `reg` | `corp-staff` | `100` |
| Unregistered guest laptop | `02:00:00:10:00:02` | `guest-laptop-01.lab.example` | `192.0.2.102` | *(none / `default`)* | `unreg` | `registration` | `20` |

### 3. Role-to-VLAN Mapping

| PacketFence Role | VLAN ID | Purpose | Documentation Range (RFC 5737) |
| --- | --- | --- | --- |
| `default` | `10` | Default fallback VLAN | `192.0.2.0/24` |
| `registration` | `20` | Unregistered device captive portal VLAN | `198.51.100.0/24` |
| `isolation` | `30` | Quarantine / remediation VLAN | `203.0.113.0/24` |
| `corp-staff` | `100` | Authenticated corporate staff VLAN | `192.0.2.0/24` |
| `guest` | `200` | Restricted guest VLAN | `203.0.113.0/24` |

### 4. Lab Switch / RADIUS Authenticator

| Parameter | Value |
| --- | --- |
| Hostname / NAS-Identifier | `sw-access-01.lab.example` |
| IP Address | `192.0.2.10` (RFC 5737 TEST-NET-1) |
| RADIUS Shared Secret | `LabRadiusSecret2026` |
| PacketFence Switch Type | `PacketFence::Standard` |
| Mode & Enforcement | `production`, VLAN enforcement (`VlanMap=Y`, `RoleMap=Y`) |

## Quick Usage

```bash
# Validate fixture hygiene and config consistency
./testdata/seed-fixtures.sh --mode validate

# Source canonical PF_LAB_* environment variables in scripts
source ./testdata/seed-fixtures.sh

# Render idempotent MariaDB seed SQL
./testdata/seed-fixtures.sh --mode sql

# Idempotently seed fixtures via PacketFence Admin REST API
PF_API_URL=https://127.0.0.1:1443/api/v1 ./testdata/seed-fixtures.sh --mode api
```
