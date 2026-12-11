# Traefik Proxy Web GUI Hands-On Lab (Loopback Ubuntu 24.04 LTS VM)

Hands-on reverse proxy and web dashboard lab for network technicians using official **Traefik Proxy** (`traefik:v3`) and official `traefik/whoami` sample containers running on Docker Engine inside an isolated Ubuntu 24.04 LTS VM, with every listener bound strictly to loopback (`127.0.0.1`).

## Official Documentation

- Traefik Proxy Documentation: https://doc.traefik.io/traefik/
- Docker and Traefik Quick Start: https://doc.traefik.io/traefik/getting-started/docker/
- Traefik Official GitHub Repository: https://github.com/traefik/traefik

## Lab Architecture & Loopback Port Bindings

Every published port in `docker-compose.yml` is bound strictly to `127.0.0.1` inside the isolated VM — nothing is exposed to `0.0.0.0`, the LAN, or the host:

| Service | Image | Loopback Bind | Purpose |
| --- | --- | --- | --- |
| `traefik` | `traefik:v3` | `127.0.0.1:80` | `web` HTTP EntryPoint for sample routes |
| `traefik` | `traefik:v3` | `127.0.0.1:8080` | `dashboard` EntryPoint (`api@internal` behind BasicAuth) |
| `whoami-web` (2 replicas) | `traefik/whoami:latest` | Internal Docker network | Routed via `Host(\`whoami.lab.internal\`)` with `lab-headers` middleware |
| `whoami-api` | `traefik/whoami:latest` | Internal Docker network | Routed via `Host(\`api.lab.internal\`) && PathPrefix(\`/v1\`)` with `strip-v1` + `lab-headers` middleware |

## Prerequisites

- Isolated Ubuntu 24.04 LTS VM (Hyper-V Gen 2 or VMware; not Docker Desktop on Windows and not WSL2)
- Official Ubuntu packages installed by `install.sh`: `docker.io`, `docker-compose-v2`, `apache2-utils`, `curl`, `jq`, `iproute2`

## Quick Start

1. Run the installer script inside the isolated Ubuntu VM:
   ```bash
   bash install.sh
   ```
   This installs Docker Engine, generates a random lab-only BasicAuth credential into mode-600 files under `./auth/` (excluded by `.gitignore`), pulls the official images, and starts the stack.

2. Verify loopback-only bindings, dashboard authentication (`401` unauthenticated vs `200` authenticated), and live sample routes:
   ```bash
   bash verify.sh
   ```

3. Open the Traefik Web Dashboard locally inside the VM (or over a local SSH tunnel) at:
   - `http://127.0.0.1:8080/dashboard/`
   - Sign in with the username and random password stored in your local mode-600 `./auth/lab-dashboard.env` file.

4. Inspect the live Traefik Dashboard views:
   - **Overview**: `web` (`:80`) and `dashboard` (`:8080`) EntryPoints, HTTP Router/Service/Middleware counts, and the active Docker Provider.
   - **HTTP -> Routers**: `whoami-web@docker`, `whoami-api@docker`, and `traefik-dashboard@docker`.
   - **HTTP -> Services**: Click `whoami-web@docker` to view both round-robin load-balanced backend containers.
   - **HTTP -> Middlewares**: Inspect `dashboard-auth@docker` (BasicAuth), `lab-headers@docker` (custom response header), and `strip-v1@docker` (StripPrefix `/v1`).

## Observed Lab Results (Traefik v3.8.0 on Ubuntu 24.04.5 LTS)

- `docker exec traefik traefik version` reported `Version: 3.8.0`, `Codename: salers`, `Go version: go1.27.4`, `OS/Arch: linux/amd64`.
- `ss -tlnH | grep -E ':(80|8080)\s'` confirmed `127.0.0.1:80` and `127.0.0.1:8080` only (zero `0.0.0.0` or `[::]` wildcard bindings).
- Unauthenticated `GET http://127.0.0.1:8080/dashboard/` returned `HTTP 401`; authenticated request using mode-600 `./auth/lab-dashboard.env` returned `HTTP 200`.
- `GET http://127.0.0.1:8080/api/overview` reported `{"routers":{"total":3,"warnings":0,"errors":0},"services":{"total":6,"warnings":0,"errors":0},"middlewares":{"total":3,"warnings":0,"errors":0}}`.
- Four requests to `http://127.0.0.1:80/` with `Host: whoami.lab.internal` alternated round-robin across both `whoami-web` replicas (`c011009fe834` and `3b133bc95228`) and included `X-Lab-Proxy: Traefik-Loopback-Demo`.
- `GET http://127.0.0.1:80/v1/status` with `Host: api.lab.internal` stripped `/v1` and forwarded `GET /status HTTP/1.1` with `X-Forwarded-Prefix: /v1` to `whoami-api`.

## Security Notes

- Never use `--api.insecure=true` on any non-loopback or shared network. This lab enables `--api.dashboard=true`, sets `--providers.docker.exposedbydefault=false`, binds `:8080` to `127.0.0.1`, and requires HTTP BasicAuth via a mode-600 `htpasswd` file.
- Never commit `./auth/`, `*.htpasswd`, `.env`, keys, or VM disk images (`*.vhdx`, `*.iso`) to Git.

## Cleanup

Stop and remove the lab containers cleanly without deleting the VM:
```bash
bash cleanup.sh
```

Then stop the isolated Hyper-V VM from the host without deleting the VM or its VHDX:
```powershell
Stop-VM -Name traefik-gui-demo-vm
Get-VM -Name traefik-gui-demo-vm | Select-Object Name, State
```

## Upstream source (vendored copy)

The software used in this demo is open source. A snapshot of its public repository (a shallow clone with the `.git` folder removed) is copied into this folder so the demo is reproducible. These are the project's own files under its own license; see each project for the current version.

| Project | Source | Commit | Copy |
|---|---|---|---|
| traefik/traefik | https://github.com/traefik/traefik | `43b27758c5ffc5fd92f50652fa1bcb7a4d97cf2b` | [`upstream/traefik/`](upstream/traefik/) |

Files over 50 MB skipped for `traefik`: none.
