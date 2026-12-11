# TACACS+ Device Administration Lab

A self-contained Docker Compose lab on Linux demonstrating the classic **TACACS+ network-device administration AAA pattern**—centralized authentication, per-command authorization, and per-command accounting—that RADIUS does not cover well.

## What It Is

Network infrastructure teams commonly use **TACACS+** (Terminal Access Controller Access-Control System Plus, TCP port 49) for administrative CLI access to routers, switches, and managed Linux network appliances because TACACS+ cleanly separates **Authentication**, **Authorization**, and **Accounting** into independent protocol exchanges.

In this lab, two containers run on an isolated RFC 1918 Docker bridge network:

1. **`tacacs-server` (`tacacs-aaa-01.lab.internal`, `10.200.49.10`)**: Runs Marc Huber's `tac_plus-ng` daemon with centralized user accounts, role groups (`netadmins` and `netreadonly`), per-command authorization profiles (`admin_profile` and `readonly_profile`), and three dedicated AAA log streams (`authentication.log`, `authorization.log`, `accounting.log`).
2. **`device` (`edge-rtr-01.lab.internal`, `10.200.49.20`)**: Simulates a managed Linux network device running OpenSSH with PAM backed by `pam_tacplus.so` and a custom login shell (`/usr/local/bin/tacacs-shell`). Local NSS stub accounts (`netadmin` and `netro`) have locked local passwords (`passwd -l`), forcing SSH login authentication through `tacacs-server`. Every CLI command sent over SSH is authorized against `tac_plus-ng` before execution, accounted with `START` and `STOP` TACACS+ records when permitted, and privileged `configure` commands apply real root-level edits to `/etc/device-lab/running-config.conf` via `sudo` and `/usr/local/sbin/device-config`.

```text
  SSH Client (docker exec)
            │
            ▼  SSH (TCP 22, internal)
  ┌──────────────────────────────────────────────────────┐
  │ device (edge-rtr-01.lab.internal / 10.200.49.20)     │
  │  • OpenSSH + pam_tacplus.so (auth/account/session)   │
  │  • Locked local NSS accounts: netadmin, netro        │
  │  • /usr/local/bin/tacacs-shell (Python tacacs_plus)  │
  │  • sudo -> /usr/local/sbin/device-config (root)      │
  └─────────────────────────┬────────────────────────────┘
                            │  TACACS+ (TCP 49, internal)
                            ▼
  ┌──────────────────────────────────────────────────────┐
  │ tacacs-server (tacacs-aaa-01.lab.internal / .10)     │
  │  • Marc Huber's tac_plus-ng                          │
  │  • /etc/tac_plus-ng/tac_plus-ng.cfg (mounted :ro)    │
  │  • /var/log/tac_plus-ng/{authentication,             │
  │      authorization,accounting}.log                   │
  └──────────────────────────────────────────────────────┘
```

## Maintained Implementations Chosen and Why

| Component | Base Image | Upstream Implementation | Why Chosen |
| --- | --- | --- | --- |
| `tacacs-server` | `debian:bookworm-slim` (multi-stage build) | Marc Huber's **`tac_plus-ng`** ([`MarcJHuber/event-driven-servers`](https://github.com/MarcJHuber/event-driven-servers))<br>Observed build: `tac_plus-ng version f9fce87b0b996b2eab9abc16b5aece383256cf17/PCRE2/OpenSSL 3.0.22 25 Aug 2026` | Actively maintained modern successor to legacy Shrubbery `tac_plus`, with structured policy scripting (`profile`, `ruleset`), config validation (`tac_plus-ng -P`), and separate AAA log destinations. Built from official `debian:bookworm-slim` because upstream distributes source rather than an official Docker Hub image. |
| `device` (PAM) | `ubuntu:24.04` (multi-stage build) | **`kravietz/pam_tacplus` v1.7.0** ([`pam_tacplus-1.7.0.tar.gz`](https://github.com/kravietz/pam_tacplus/releases/download/v1.7.0/pam_tacplus-1.7.0.tar.gz)) | Actively maintained upstream PAM module (`pam_tacplus.so` + `libtac.so`) used by OpenSSH for TACACS+ `auth`, `account`, and `session` stacks. Built from official upstream source because Ubuntu 24.04 does not ship a `libpam-tacplus` apt package. |
| `device` (CLI AuthZ/Acct) | `ubuntu:24.04` | Python **`tacacs_plus`** ([`ansible/tacacs_plus`](https://github.com/ansible/tacacs_plus)) inside `/usr/local/bin/tacacs-shell` | Actively maintained pure-Python TACACS+ client library enabling real per-command TACACS+ `AUTHOR` requests and `ACCT` `START`/`STOP` records for every non-interactive (`-c`) and interactive shell command. |
| `device` (Privilege Escalation) | `ubuntu:24.04` | OpenSSH + `sudo` + `/usr/local/sbin/device-config` | Validated via `visudo -cf /etc/sudoers.d/tacacs-device`; allows `netadmin` to perform real Linux root writes to root-owned (`0644`) `/etc/device-lab/running-config.conf`, while `netro` has no `sudo` entry and is blocked upstream by TACACS+ command authorization before `sudo` is ever called. |

## Network & Ports

Defined in [`docker-compose.yml`](./docker-compose.yml) and verified in [`evidence/01-stack-status.txt`](./evidence/01-stack-status.txt):

- **Docker Bridge Network**: `tacacs_lab_net` (project network `tacacs-device-admin-lab_tacacs_lab_net`), RFC 1918 subnet `10.200.49.0/24`, gateway `10.200.49.1`.
- **`tacacs-server`**:
  - Hostname: `tacacs-aaa-01.lab.internal`
  - Static IP: `10.200.49.10`
  - Port: `49/tcp` (internal Docker network only)
- **`device`**:
  - Hostname: `edge-rtr-01.lab.internal`
  - Static IP: `10.200.49.20`
  - Port: `22/tcp` (internal Docker network only)
- **Host Port Publishing**: **Zero host ports are published** (`HostConfig.PortBindings={}` on both containers). All verification tests and manual SSH proofs run via `docker exec` over container-to-container networking.

## Lab-Only Fixtures

> **Throwaway Lab-Only Fixtures Notice**
> Every IP address, subnet, hostname, username, password, negative-test password, and TACACS+ shared secret in this repository is a **made-up, throwaway, RFC 1918 lab-only fixture**. None of these values represent real hosts, accounts, or production secrets.

See [`fixtures/lab-fixtures.env`](./fixtures/lab-fixtures.env), [`fixtures/tac_plus-ng.cfg`](./fixtures/tac_plus-ng.cfg), and the full reference table in [`fixtures/FIXTURES.md`](./fixtures/FIXTURES.md):

| Fixture | Value | Purpose |
| --- | --- | --- |
| Subnet / Gateway | `10.200.49.0/24` / `10.200.49.1` | Isolated RFC 1918 Docker bridge |
| `tacacs-server` | `tacacs-aaa-01.lab.internal` (`10.200.49.10:49`) | `tac_plus-ng` AAA server |
| `device` | `edge-rtr-01.lab.internal` (`10.200.49.20:22`) | Managed Linux device (OpenSSH + `pam_tacplus` + `tacacs-shell`) |
| Shared Secret | `LabTacacsSecret2026!` | Throwaway TACACS+ key for `10.200.49.0/24` |
| Admin User (`ADMIN_USER` / `ADMIN_PASS`) | `netadmin` / `AdminLabPass2026!` | Group `netadmins` → `admin_profile` (`priv-lvl = 15`, all shell commands permitted) |
| Read-Only User (`RO_USER` / `RO_PASS`) | `netro` / `ReadOnlyLabPass2026!` | Group `netreadonly` → `readonly_profile` (`priv-lvl = 1`, only `show` commands permitted; all others denied) |
| Wrong Password (`WRONG_PASS`) | `WrongLabPass999!` | Negative authentication test fixture |

## Runbook / How to Run

### 1. Build and Start the Stack

```bash
docker compose up -d --build
```

`tacacs-server` validates `/etc/tac_plus-ng/tac_plus-ng.cfg` via `tac_plus-ng -P` before starting in foreground mode (`tac_plus-ng -f`). `device` waits until `tacacs-server` passes its TCP/49 healthcheck, generates `/etc/pam.d/sshd` from `/etc/tacacs-lab/lab-fixtures.env`, and starts `sshd -D -e`.

### 2. Verify Health and Zero Published Host Ports

```bash
docker compose ps
docker inspect -f '{{.Name}}: PortBindings={{json .HostConfig.PortBindings}} Ports={{json .NetworkSettings.Ports}}' tacacs-server device
```

Both `tacacs-server` and `device` should show `(healthy)` with `PortBindings={}`.

### 3. Run the Automated End-to-End Test Suite

```bash
./tests/run_tests.sh
```

[`tests/run_tests.sh`](./tests/run_tests.sh) sources [`fixtures/lab-fixtures.env`](./fixtures/lab-fixtures.env) and executes 6 live verification checks against the running containers, exiting `0` only if all 6 pass.

### 4. Run Manual SSH Proofs via `docker exec`

Load the lab fixture variables in your shell and run real SSH sessions inside `device` targeting `10.200.49.20`:

```bash
source ./fixtures/lab-fixtures.env

# 1. netadmin: permitted privileged configuration change (root write via sudo)
docker exec -e SSHPASS="$ADMIN_PASS" device \
  sshpass -e ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
  -o PubkeyAuthentication=no -o PreferredAuthentications=password,keyboard-interactive \
  "${ADMIN_USER}@${DEVICE_IP}" "configure description Lab-Core-Uplink-Verified"

# 2. netadmin: verify updated running-config
docker exec -e SSHPASS="$ADMIN_PASS" device \
  sshpass -e ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
  -o PubkeyAuthentication=no -o PreferredAuthentications=password,keyboard-interactive \
  "${ADMIN_USER}@${DEVICE_IP}" "show running-config"

# 3. netro: permitted read-only show commands
docker exec -e SSHPASS="$RO_PASS" device \
  sshpass -e ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
  -o PubkeyAuthentication=no -o PreferredAuthentications=password,keyboard-interactive \
  "${RO_USER}@${DEVICE_IP}" "show version"

docker exec -e SSHPASS="$RO_PASS" device \
  sshpass -e ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
  -o PubkeyAuthentication=no -o PreferredAuthentications=password,keyboard-interactive \
  "${RO_USER}@${DEVICE_IP}" "show interfaces"

# 4. netro: privileged configure command DENIED by TACACS+ (expect exit code 13)
docker exec -e SSHPASS="$RO_PASS" device \
  sshpass -e ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
  -o PubkeyAuthentication=no -o PreferredAuthentications=password,keyboard-interactive \
  "${RO_USER}@${DEVICE_IP}" "configure description Unauthorized-Change"

# 5. Wrong password: rejected at SSH authentication (expect exit code 5)
docker exec -e SSHPASS="$WRONG_PASS" device \
  sshpass -e ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
  -o PubkeyAuthentication=no -o PreferredAuthentications=password,keyboard-interactive \
  "${ADMIN_USER}@${DEVICE_IP}" "show version"
```

### 5. Inspect the Three `tac_plus-ng` AAA Logs

```bash
docker exec tacacs-server cat /var/log/tac_plus-ng/authentication.log
docker exec tacacs-server cat /var/log/tac_plus-ng/authorization.log
docker exec tacacs-server cat /var/log/tac_plus-ng/accounting.log
```

### 6. Tear Down

```bash
docker compose down
```

## What We Observed

All observations below come strictly from live execution outputs captured under [`evidence/`](./evidence/):

- **Stack status & isolation ([`evidence/01-stack-status.txt`](./evidence/01-stack-status.txt))**:
  - `tacacs-server` (`10.200.49.10/24`) and `device` (`10.200.49.20/24`) both reported `healthy` on `tacacs-device-admin-lab_tacacs_lab_net` (`10.200.49.0/24`, gateway `10.200.49.1`).
  - Both containers showed `HostConfig.PortBindings={}` (zero host ports published).
  - `tac_plus-ng -v` reported `tac_plus-ng version f9fce87b0b996b2eab9abc16b5aece383256cf17/PCRE2/OpenSSL 3.0.22 25 Aug 2026`.
- **Automated test suite ([`evidence/02-test-runner-output.txt`](./evidence/02-test-runner-output.txt))**:
  - `./tests/run_tests.sh` passed **6/6 tests, 0 failed**, exit code `0`:
    1. **Test 1 (Stack health & TACACS+ auth probe)**: containers healthy; direct `tacacs_plus` client probe returned `valid_auth=True invalid_auth=False`.
    2. **Test 2 (Admin SSH + privileged `configure`)**: `netadmin` updated root-owned (`root:644`) `/etc/device-lab/running-config.conf` with `Lab-Core-Uplink-Verified`.
    3. **Test 3 (Read-only SSH + `show`)**: `netro` ran `show version` and `show running-config` successfully.
    4. **Test 4 (Read-only SSH + privileged `configure` DENIED)**: `netro` received exit code `13`, `/etc/device-lab/running-config.conf` remained unchanged, and `authorization.log` recorded `deny` for `netro`/`configure`.
    5. **Test 5 (TACACS+ accounting for both users)**: `accounting.log` recorded `netadmin` (`configure`) and `netro` (`show`).
    6. **Test 6 (Wrong password rejected)**: SSH rejected `WRONG_PASS` for both `netadmin` and `netro` (exit codes `5`/`5`), and `authentication.log` recorded both failures.
- **Live SSH proofs ([`evidence/03-live-ssh-proofs.txt`](./evidence/03-live-ssh-proofs.txt)) & running configuration ([`evidence/07-device-running-config.txt`](./evidence/07-device-running-config.txt))**:
  - `netadmin` `show version`, `configure description Lab-Core-Uplink-Verified` (`Configuration updated: description Lab-Core-Uplink-Verified`), and `show running-config` all exited `0`.
  - `/etc/device-lab/running-config.conf` remained owned by root (`-rw-r--r-- 1 root root`) and contained `description Lab-Core-Uplink-Verified`.
  - `netro` `show version` and `show interfaces` (`eth0@if493 UP 10.200.49.20/24`) exited `0`.
  - `netro` `configure description Unauthorized-Change` exited `13` with `% Authorization failed: TACACS+ server denied command 'configure description Unauthorized-Change' for user 'netro'`, and `Unauthorized-Change` never appeared in `/etc/device-lab/running-config.conf`.
  - `netadmin` with `WRONG_PASS` exited `5` with `Permission denied, please try again.`
- **Centralized TACACS+ AAA server logs**:
  - **Authentication ([`evidence/04-tacacs-authentication.log`](./evidence/04-tacacs-authentication.log))**: Recorded `ascii login succeeded` for valid `netadmin` and `netro` SSH sessions, `ascii login failed` for wrong-password SSH attempts, and `shell login succeeded` / `shell login failed` for the direct `tacacs_plus` client probe.
  - **Authorization ([`evidence/05-tacacs-authorization.log`](./evidence/05-tacacs-authorization.log))**: Recorded `admin_profile permit shell` for `netadmin` (`show version`, `configure description Lab-Core-Uplink-Verified`, `show running-config`), `readonly_profile permit shell` for `netro` (`show version`, `show interfaces`, `show running-config`), and explicit `readonly_profile deny shell configure description Unauthorized-Change` for `netro`.
  - **Accounting ([`evidence/06-tacacs-accounting.log`](./evidence/06-tacacs-accounting.log))**: Recorded `start` and `stop` entries for both `netadmin` (`configure description Lab-Core-Uplink-Verified`, `show version`, `show running-config`) and `netro` (`show version`, `show interfaces`, `show running-config`). Because `netro`'s denied `configure` command was blocked at authorization before execution, only the SSH session `start`/`stop` appeared—no command-execution accounting entry was generated for the denied command.

## Known Limits & Factual Protocol Notes

- **Separation of A, A, and A**: Factually, **TACACS+ separates authentication, authorization, and accounting** into distinct protocol exchanges, allowing per-command authorization and per-command accounting after login. By contrast, RADIUS couples authentication and authorization into a single Access-Request/Access-Accept exchange and is primarily geared toward network-access admission rather than per-command CLI control.
- **Transport Security (RFC 8907)**: Factually, **TACACS+ packet body obfuscation (the RFC 8907 MD5-based XOR stream derived from the shared key and session metadata) is not modern encryption**. Classic TACACS+ over plain TCP port 49 must not be treated as cryptographically strong confidentiality or integrity protection on untrusted networks; production deployments require encrypted transport (such as **TACACS+ over TLS** / RFC 9887 or IPsec) and/or strictly isolated out-of-band management planes.
- **Lab-Only Scope Limits**:
  - `fixtures/tac_plus-ng.cfg` stores throwaway cleartext lab passwords (`password login = clear`) for readability in a local lab; production setups should use hashed credentials or external identity backends (LDAP/AD/SAML/MFA).
  - `device` uses pre-created locked local NSS stub accounts (`netadmin`, `netro`) so glibc/OpenSSH can resolve UIDs/shells without an external directory service.
  - `/usr/local/bin/tacacs-shell` intentionally implements a scoped set of device commands (`show version`, `show interfaces`, `show running-config`, `show hostname`, and `configure <hostname|description|banner> <value>`) rather than a full routing NOS.
  - `tacacs-server` runs as a single container over plain internal TCP/49 without high availability or TLS wrapping.
