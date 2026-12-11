# Keycloak Web GUI Hands-On Lab (Ubuntu 24.04 LTS Loopback VM)

Hands-on lab kit for installing official **Keycloak 26.8.2** from the official OpenJDK / ZIP distribution inside an isolated Ubuntu 24.04 LTS virtual machine, binding the HTTP listener strictly to loopback (`127.0.0.1:8080`), touring the live Keycloak Web Admin Console, and running reusable verification and non-destructive cleanup scripts.

> **Cost & Safety Warning:** This is a local isolated lab with zero cloud spend. Keycloak is bound strictly to `127.0.0.1:8080`. Never expose an unhardened `start-dev` Keycloak listener to a LAN or public network.

## Verified Versions (Lab Run)

| Component | Observed Version |
| --- | --- |
| Guest OS | Ubuntu 24.04.5 LTS (`Linux 6.8.0-147-generic amd64`) |
| Java Runtime | OpenJDK `25.0.5.1` (`openjdk-25-jdk-headless`, build `25.0.5.1+2-1-24.04.1-Ubuntu`) |
| Keycloak | Official `keycloak-26.8.2.zip` (powered by Quarkus `3.40.1.1`) |
| Listener | Loopback only (`127.0.0.1:8080`, observed as `[::ffff:127.0.0.1]:8080`) |

## Files in This Lab

- `install.sh` — Installs OpenJDK 25 + prerequisites, downloads official `keycloak-26.8.2.zip`, extracts to `/opt/keycloak`, creates a mode-600 secrets file at `~/.config/keycloak-lab/keycloak.env` (never prints the password), and starts `keycloak-lab.service` bound strictly to `--http-host=127.0.0.1 --http-port=8080`.
- `verify.sh` — Verifies Java 25 and Keycloak 26.8.2 versions, `keycloak-lab.service` status, loopback-only listener (`ss -tlnp`, failing if wildcard `0.0.0.0` or `[::]` is detected), and OpenID Connect discovery endpoints for `master` and `netlab`.
- `cleanup.sh` — Non-destructive cleanup: stops and disables `keycloak-lab.service` and verifies port `8080` is closed, while leaving `/opt/keycloak`, lab data, and the VM + disks intact.
- `sample.env` — Redacted sample environment file showing variable names without real secrets.
- `.gitignore` — Excludes `.env`, keys, `vm/`, `*.vhdx`, `*.iso`, and runtime logs.

## Quick Start (Inside an Isolated Ubuntu 24.04 LTS VM)

1. Provision an isolated Ubuntu 24.04 LTS VM (minimum 2 vCPUs, 4 GB RAM, 30 GB disk).
2. Copy this lab folder to `~/keycloak-lab/` inside the VM and make scripts executable:
   ```bash
   chmod +x ~/keycloak-lab/*.sh
   ```
3. Run the official OpenJDK 25 + Keycloak ZIP installer:
   ```bash
   ~/keycloak-lab/install.sh
   ```
4. Verify the loopback-only listener and OpenID Connect discovery endpoint:
   ```bash
   ~/keycloak-lab/verify.sh
   ```
5. Access the Admin Console strictly over a local SSH loopback tunnel from your workstation (so Keycloak never leaves `127.0.0.1` inside the VM):
   ```bash
   ssh -N -L 127.0.0.1:18080:127.0.0.1:8080 ubuntu@<vm-ip>
   ```
   Then open `http://127.0.0.1:18080/admin/` and sign in with `labadmin` and the lab-only password from `~/.config/keycloak-lab/keycloak.env`.

## Live Web GUI Walkthrough Checklist

1. **Master Realm & Server Info:** Confirm `Version 26.8.2` and default enabled features (`HOSTNAME_V2`, `ACCOUNT_V3`, `DPOP`, `PASSKEYS`, `OPENTELEMETRY`). Keep `master` strictly for managing Keycloak.
2. **Create Dedicated Realm:** `Manage realms` -> `Create realm` -> `netlab`.
3. **Register OIDC Client:** Switch to `netlab` -> `Clients` -> `Create client` -> OpenID Connect -> Client ID `netbox-lab`, enable `Client authentication` (confidential client, Standard flow), set Root URL `http://127.0.0.1:8000` and Valid redirect URIs `http://127.0.0.1:8000/complete/oidc/*`.
4. **Create Realm Roles:** `Realm roles` -> create `network-operator` and `network-auditor`.
5. **Create User & Assign Role:** `Users` -> create `netops` (`netops@lab.internal`), set non-temporary password under `Credentials`, assign `network-operator` under `Role mapping` -> `Assign role` -> `Realm roles`.
6. **Inspect Security Controls:** Review `Authentication` (`browser` flow), `Sessions`, `Events`, `Realm settings` (`General`, `Login`, `Tokens`, `Security defenses`), and verify `http://127.0.0.1:18080/realms/netlab/.well-known/openid-configuration`.

## Non-Destructive Cleanup

Stop Keycloak cleanly inside the VM without removing installed binaries or VM disks:
```bash
~/keycloak-lab/cleanup.sh
```
Then power off the VM cleanly from your hypervisor without deleting its virtual disk.

## Official Keycloak Sources

- [OpenJDK Getting Started (Official ZIP)](https://www.keycloak.org/getting-started/getting-started-zip)
- [Configuring Keycloak](https://www.keycloak.org/server/configuration)
- [Configuring the Hostname (v2)](https://www.keycloak.org/server/hostname)
- [Keycloak Guides](https://www.keycloak.org/guides)
- [Server Administration Guide](https://www.keycloak.org/docs/latest/server_admin/index.html)
