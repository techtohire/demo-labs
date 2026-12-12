# Apache Guacamole 1.6.0 Web GUI Hands-On Lab (Loopback Bind & Isolated Ubuntu VM)

Intended public repository path: `techtohire/demo-labs/2026-11-30-guacamole-web-gui-demo`

## Overview

Apache Guacamole is a free, open-source, clientless remote desktop gateway that supports standard protocols including VNC, RDP, and SSH. Once installed, you access remote desktops and terminals directly from a web browser with no browser plugins or client-side agents required.

This lab installs official **Apache Guacamole 1.6.0** inside an isolated Generation 2 Hyper-V **Ubuntu 24.04 LTS** virtual machine (`guacamole-gui-demo-vm`), binds both the web interface (`127.0.0.1:8080`) and the `guacd` proxy daemon (`127.0.0.1:4822`) strictly to loopback, and connects only to safe local loopback SSH targets inside the same isolated VM.

## Official Sources

- Apache Guacamole Project: https://guacamole.apache.org/
- Installing Guacamole (Official Manual): https://guacamole.apache.org/doc/gug/installing-guacamole.html
- Installing Guacamole with Docker (Official Manual): https://guacamole.apache.org/doc/gug/guacamole-docker.html
- Configuring Guacamole (`user-mapping.xml`, `guacamole.properties`): https://guacamole.apache.org/doc/gug/configuring-guacamole.html
- Official Container Images: `guacamole/guacd:1.6.0` and `guacamole/guacamole:1.6.0`

## Safety & Isolation Model

- **Isolated VM only:** Run inside a dedicated Generation 2 Hyper-V Ubuntu 24.04 LTS VM (`guacamole-gui-demo-vm`). Do not install agents on your Windows host and do not bind to bridged/LAN interfaces.
- **Loopback-only listeners:**
  - Guacamole Web UI (Apache Tomcat 9 inside `guacamole/guacamole:1.6.0`): `127.0.0.1:8080` (`http://127.0.0.1:8080/guacamole/`)
  - Guacamole Proxy Daemon (`guacamole/guacd:1.6.0`): `127.0.0.1:4822`
- **Safe local targets only:** Connections target `127.0.0.1:22` (the isolated VM's own OpenSSH service) using a dedicated non-privileged local user (`guaclab`) restricted via `Match User guaclab Address 127.0.0.1` in `/etc/ssh/sshd_config.d/99-guaclab-loopback.conf`.
- **Official `user-mapping.xml` caveat:** Per the official Apache Guacamole documentation, `user-mapping.xml` is a simple built-in authentication method intended **only for verifying a setup** and small isolated tests—**not for production**. Production deployments should use database authentication (PostgreSQL or MySQL) or LDAP/SSO.
- **No committed secrets:** `install.sh` generates fresh lab-only credentials at install time into mode-600 files (`secrets/lab-credentials.env` and `config/user-mapping.xml`), both excluded by `.gitignore`. Only a redacted sample (`config/user-mapping.sample.xml`) is included in this repository.

## Lab Contents

| File | Purpose |
| --- | --- |
| `docker-compose.yml` | Official `guacamole/guacd:1.6.0` and `guacamole/guacamole:1.6.0` bound strictly to `127.0.0.1` |
| `install.sh` | Pulls official 1.6.0 images, patches Tomcat `server.xml` for `127.0.0.1:8080`, creates local `guaclab` SSH user, generates mode-600 secrets, and starts the stack |
| `verify.sh` | Verifies official images, confirms `127.0.0.1:8080` and `127.0.0.1:4822` with zero wildcard listeners, tests HTTP 200, and checks mode-600 secret permissions |
| `cleanup.sh` | Stops Guacamole containers cleanly and verifies ports 8080 and 4822 are closed (without deleting the VM or VHDX) |
| `config/user-mapping.sample.xml` | Redacted official-style `user-mapping.xml` sample with light-theme SSH (`color-scheme: black-white`) |
| `evidence/` | Observed verification outputs and redacted GUI screenshots from the lab run |
| `.gitignore` | Excludes `vm/`, VHDX/ISO images, SSH keys, `.env`, `secrets/`, and live `config/user-mapping.xml` |

## Quick Start (Inside the Isolated Ubuntu 24.04 LTS VM)

```bash
chmod +x install.sh verify.sh cleanup.sh
./install.sh
./verify.sh
```

Then open a browser **inside the isolated VM** to:

```text
http://127.0.0.1:8080/guacamole/
```

Sign in with the lab-only username and password generated in `secrets/lab-credentials.env` (never committed).

## Observed Verification Results

From `evidence/verify_output.txt`:

```text
=== 1. Official Container Images & Status ===
NAMES            IMAGE                       STATUS
guac-lab-web     guacamole/guacamole:1.6.0   Up 7 minutes
guac-lab-guacd   guacamole/guacd:1.6.0       Up 7 minutes (healthy)
PASS: Official images confirmed (guacamole/guacd:1.6.0, guacamole/guacamole:1.6.0).

=== 2. Loopback-Only Socket Verification (8080 & 4822) ===
LISTEN 0      5          127.0.0.1:4822       0.0.0.0:*    users:(("guacd",pid=6957,fd=4))
LISTEN 0      100        127.0.0.1:8080       0.0.0.0:*    users:(("java",pid=7003,fd=45))
PASS: Both 8080 (web UI) and 4822 (guacd) are bound strictly to 127.0.0.1.

=== 3. Local HTTP Check ===
GET http://127.0.0.1:8080/guacamole/ -> HTTP 200
PASS: Local Guacamole web endpoint returned HTTP 200.

=== 4. Secret File Permissions Check ===
600 /home/labadmin/guacamole-lab/config/user-mapping.xml
600 /home/labadmin/guacamole-lab/secrets/lab-credentials.env
PASS: All loopback, image, HTTP, and permission checks passed.
```

## Cleanup & Stopping the VM

1. Inside the Ubuntu VM, stop the Guacamole containers:
   ```bash
   ./cleanup.sh
   ```
2. On the Hyper-V host, stop the VM cleanly without deleting it or its VHDX:
   ```powershell
   Stop-VM -Name guacamole-gui-demo-vm
   Get-VM -Name guacamole-gui-demo-vm
   ```
