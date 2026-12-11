# Lab Fixtures Reference

> **Notice — Throwaway Lab-Only Fixtures**
> Every IP address, subnet, hostname, username, password, negative-test credential, and TACACS+ shared secret documented below is a **made-up, throwaway, RFC 1918 lab-only fixture** created solely for this local Docker Compose TACACS+ device-administration lab. None of these values represent real infrastructure, real accounts, or production secrets.

All environment variables are defined in [`fixtures/lab-fixtures.env`](./lab-fixtures.env) and mirrored in [`fixtures/tac_plus-ng.cfg`](./tac_plus-ng.cfg).

## Network & Host Fixtures (RFC 1918 Only)

| Variable | Value | Role |
| --- | --- | --- |
| `LAB_SUBNET` | `10.200.49.0/24` | Isolated Docker bridge subnet (`tacacs_lab_net`, zero host ports published) |
| `LAB_GATEWAY` | `10.200.49.1` | Docker bridge gateway for `tacacs_lab_net` |
| `TACACS_SERVER_IP` | `10.200.49.10` | `tacacs-server` container running Marc Huber's `tac_plus-ng` |
| `TACACS_HOSTNAME` | `tacacs-aaa-01.lab.internal` | Fake internal lab hostname for `tacacs-server` |
| `TACACS_PORT` | `49` | Standard TACACS+ TCP port (internal Docker network only) |
| `DEVICE_IP` | `10.200.49.20` | `device` container (simulated managed network device running OpenSSH + `pam_tacplus` + `tacacs-shell`) |
| `DEVICE_HOSTNAME` | `edge-rtr-01.lab.internal` | Fake internal lab hostname for `device` |

## Shared Secret Fixture

| Variable | Value | Scope |
| --- | --- | --- |
| `TACACS_SHARED_SECRET` | `LabTacacsSecret2026!` | Throwaway TACACS+ shared key configured in `host lab_devices` (`10.200.49.0/24`) and on `device` |

## User & Credential Fixtures

| Role / Case | Username Variable | Username | Password Variable | Password | TACACS+ Group / Profile | Expected Behavior |
| --- | --- | --- | --- | --- | --- | --- |
| Network Admin (privileged) | `ADMIN_USER` | `netadmin` | `ADMIN_PASS` | `AdminLabPass2026!` | `netadmins` → `admin_profile` (`priv-lvl = 15`) | SSH login permitted; all `show` and `configure` shell commands authorized and accounted |
| Read-Only Operator | `RO_USER` | `netro` | `RO_PASS` | `ReadOnlyLabPass2026!` | `netreadonly` → `readonly_profile` (`priv-lvl = 1`) | SSH login permitted; `show` commands authorized and accounted; `configure` and all other commands explicitly **denied** by `tac_plus-ng` |
| Invalid Password (negative test) | `ADMIN_USER` / `RO_USER` | `netadmin` / `netro` | `WRONG_PASS` | `WrongLabPass999!` | N/A | Rejected at TACACS+ authentication; SSH login fails and `authentication.log` records the failed attempt |

## AAA Log Destinations (`tacacs-server`)

| AAA Stream | Container Path | Purpose |
| --- | --- | --- |
| Authentication | `/var/log/tac_plus-ng/authentication.log` | Records successful and failed login attempts (including `WRONG_PASS` rejections) |
| Authorization | `/var/log/tac_plus-ng/authorization.log` | Records session and per-command `permit` / `deny` authorization decisions |
| Accounting | `/var/log/tac_plus-ng/accounting.log` | Records `start`/`stop` accounting entries with commands and arguments for all permitted commands |
