# Authentik Web GUI Hands-On Lab (Loopback-Only Ubuntu VM)

Reusable hands-on lab for deploying official **authentik** (`ghcr.io/goauthentik/server:2026.8.7`) with **PostgreSQL 16** (`docker.io/library/postgres:16-alpine`) inside an isolated Ubuntu 24.04.5 LTS VM, bound strictly to loopback (`127.0.0.1`).

## Architecture & Observed Versions

| Component | Version / Image | Listener Scope |
| --- | --- | --- |
| Guest OS | Ubuntu 24.04.5 LTS | Isolated VM (`authentik-lab`) |
| Docker Engine | `29.1.3` | Local daemon |
| Docker Compose | `2.40.3` (Compose v2) | Local stack |
| authentik Server & Worker | `ghcr.io/goauthentik/server:2026.8.7` | `127.0.0.1:9000` (HTTP), `127.0.0.1:9443` (HTTPS) |
| Database | `docker.io/library/postgres:16-alpine` | Internal Docker network (`5432/tcp`) |

## Files in This Lab

- `install.sh` — Installs Docker Engine + Compose v2, downloads the official `compose.yml` from `https://docs.goauthentik.io/compose.yml`, generates a `0600` `.env` locked to `127.0.0.1:9000` and `127.0.0.1:9443`, pulls the official images, starts the stack, and waits for `/-/health/ready/` (`HTTP 200`).
- `verify.sh` — Verifies healthy containers, official container registries (`ghcr.io/goauthentik/server` and `postgres:16-alpine`), loopback-only TCP listeners (`127.0.0.1:9000` and `127.0.0.1:9443` with zero wildcard listeners), and `HTTP 200` on `/-/health/ready/`.
- `cleanup.sh` — Stops the loopback test app (if running) and runs `docker compose stop` so ports `9000` and `9443` close cleanly while preserving the PostgreSQL database volume and the Ubuntu VM.
- `sample.env` — Redacted sample `.env` showing the loopback port overrides (`COMPOSE_PORT_HTTP=127.0.0.1:9000`, `COMPOSE_PORT_HTTPS=127.0.0.1:9443`). Never commit a real `.env`.
- `.gitignore` — Excludes `.env`, keys, VM disks (`*.vhdx`, `*.iso`, `*.img`), runtime data, and logs.

## Quick Start (Inside the Isolated Ubuntu VM)

```bash
chmod +x install.sh verify.sh cleanup.sh

# 1. Install official authentik bound strictly to loopback
./install.sh

# 2. Verify official images, loopback-only listeners, and readiness
./verify.sh
```

After `verify.sh` reports `ALL CHECKS PASSED.`, open `http://127.0.0.1:9000/` inside the VM (or over an SSH local port forward) to complete the first-run `akadmin` setup at `/if/flow/initial-setup/`, then sign in to the Admin Interface at `http://127.0.0.1:9000/if/admin/`.

## Observed OIDC Note (Grant Types & Signing Key)

When configuring an **OAuth2/OpenID Provider** in authentik `2026.8.7` (especially via API), ensure:
1. `grant_types` includes `authorization_code` (otherwise `/application/o/authorize/` returns `error=invalid_request` and logs `Invalid grant_type for provider: authorization_code`).
2. A signing key (for example the built-in `authentik Self-signed Certificate`) is assigned for OIDC ID token signing.
3. The provider is attached to an **Application** so the per-provider `OpenID Configuration URL` (`/.well-known/openid-configuration`) becomes active.

## Non-Destructive Cleanup

Stop all services without deleting the database volume or the VM:

```bash
./cleanup.sh
```

## Safety Warning

This lab intentionally binds plain HTTP (`127.0.0.1:9000`) to loopback only inside an isolated VM. Never expose an unhardened lab identity provider to a LAN or public network. Before any shared or production deployment, terminate TLS with valid certificates, configure a proper FQDN Base URL, rotate `PG_PASS` and `AUTHENTIK_SECRET_KEY`, enforce MFA on administrator accounts, and keep test instances strictly separate from production directories.

## Official Sources

- Welcome to authentik: https://docs.goauthentik.io/
- Installation and Configuration: https://docs.goauthentik.io/install-config/
- Docker Compose installation: https://docs.goauthentik.io/install-config/install/docker-compose/
- Applications: https://docs.goauthentik.io/add-secure-apps/applications/
- Providers: https://docs.goauthentik.io/add-secure-apps/providers/
