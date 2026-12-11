# NetBird Self-Hosted Web GUI Hands-On Lab

This lab deploys official self-hosted **NetBird** (`netbirdio/netbird-server` Management `v0.84.1` and `netbirdio/dashboard` `v2.100.0`) inside an isolated Ubuntu 24.04 LTS virtual machine (`netbird-web-gui-demo-vm`), binds all host listeners strictly to loopback (`127.0.0.1`), and accesses the official management dashboard over an encrypted SSH loopback tunnel.

## Architecture and Safety Controls

- **Isolation:** Runs inside a dedicated Ubuntu 24.04 LTS VM (Hyper-V Generation 2, 2 vCPUs, 4 GB RAM, 30 GB dynamic VHDX). Does not use Docker Desktop on Windows or WSL2.
- **Official Combined Server:** Uses the official `netbirdio/netbird-server:latest` combined container (Management, Signal, Relay, embedded STUN, embedded Dex IdP, and SQLite store) paired with `netbirdio/dashboard:latest` and an `nginx:1.27-alpine` reverse proxy.
- **Loopback-Only Listeners:**
  - `127.0.0.1:18080/tcp` — Nginx reverse proxy routing `/` to `netbird-dashboard:80` and `/api`, `/oauth2`, `/relay`, `/ws-proxy/`, and gRPC paths to `netbird-server:80`.
  - `127.0.0.1:3478/udp` — Embedded STUN server bound strictly to loopback for lab isolation.
  - Zero `0.0.0.0` or LAN-exposed NetBird ports.
- **Secrets Hygiene:** Lab-only secrets are generated into a mode-600 `secrets.env` file excluded by `.gitignore`. No real passwords, keys, or state files are committed.
- **Zero Cloud Spend:** Runs 100% locally.

## Files in This Lab

- `docker-compose.yml` — Official `netbird-server`, `dashboard`, and loopback-bound `nginx` reverse proxy.
- `nginx.conf` — Reverse proxy routing for Dashboard, REST API, embedded OIDC IdP (`/oauth2`), WebSocket relay, and gRPC endpoints.
- `config.yaml.sample` — Redacted sample configuration for `netbird-server`.
- `dashboard.env.sample` — Sample environment configuration for `netbird-dashboard`.
- `install.sh` — Installs Docker Engine + Compose plugin (if needed), generates mode-600 `secrets.env`, renders mode-600 `config.yaml` and `dashboard.env`, pulls official images, and starts the stack.
- `verify.sh` — Confirms official images are running, verifies NetBird sockets (`18080/tcp`, `3478/udp`) are bound strictly to `127.0.0.1`, tests OIDC discovery and dashboard HTTP 200, and checks mode-600 secret permissions.
- `cleanup.sh` — Stops the NetBird containers (`docker compose stop`) while preserving volumes and without deleting the VM.
- `.gitignore` — Excludes `secrets.env`, `config.yaml`, `dashboard.env`, keys, state databases, and VM disk images.

## Quick Start (Inside the Isolated Ubuntu 24.04 LTS VM)

1. Copy this `lab/` directory to `~/netbird-lab` inside the Ubuntu 24.04 LTS VM and ensure Unix LF line endings:
   ```bash
   cd ~/netbird-lab
   sed -i 's/\r$//' *.sh *.yml *.conf *.sample
   chmod +x install.sh verify.sh cleanup.sh
   ```
2. Run the official self-hosted install:
   ```bash
   ./install.sh
   ```
3. Verify loopback-only listeners, OIDC discovery, and permissions:
   ```bash
   ./verify.sh
   ```
4. From your workstation, open an encrypted loopback SSH tunnel to the VM:
   ```powershell
   ssh -N -i <path-to-lab-key> -L 127.0.0.1:18080:127.0.0.1:18080 netbirdlab@<vm-ip>
   ```
5. Open `http://127.0.0.1:18080/` in your browser, complete the official first-run `/setup` admin account creation wizard, sign in through the embedded IdP, and switch to Light Mode under the top-right profile menu if desired.

## Observed Versions and Troubleshooting Notes

- **Installed Versions Observed:**
  - `netbirdio/netbird-server:latest` — Management server `v0.84.1`
  - `netbirdio/dashboard:latest` — Dashboard `v2.100.0`
- **CRLF Line Endings:** Copying scripts from Windows can introduce `\r\n` endings (`/usr/bin/env: 'bash\r': No such file or directory`). Fix with `sed -i 's/\r$//' *.sh *.yml *.conf *.sample`.
- **Embedded IdP Password Format:** Static `server.auth.owner.password` values in `config.yaml` expect a bcrypt hash; passing a plaintext string causes Dex to log `hashedSecret too short to be a bcrypted password`. Leaving `owner` unset lets NetBird's official `/setup` wizard create the initial admin account cleanly on first visit.

## Cleanup and Stopping the VM

1. Inside the Ubuntu VM, stop the NetBird services without removing volumes:
   ```bash
   cd ~/netbird-lab
   ./cleanup.sh
   ```
2. On the Hyper-V host, stop the VM cleanly without deleting it or its virtual disks:
   ```powershell
   Stop-VM -Name netbird-web-gui-demo-vm
   ```

## Official NetBird Documentation

- NetBird Docs Home: https://docs.netbird.io/
- How NetBird Works: https://docs.netbird.io/about-netbird/how-netbird-works
- Get Started: https://docs.netbird.io/get-started
- Install: https://docs.netbird.io/get-started/install
- Self-Hosted Guide: https://docs.netbird.io/selfhosted/selfhosted-guide
- Identity Providers: https://docs.netbird.io/selfhosted/identity-providers
- Zitadel Identity Provider: https://docs.netbird.io/selfhosted/identity-providers/zitadel
- External Reverse Proxy: https://docs.netbird.io/selfhosted/external-reverse-proxy
- Configuration Files: https://docs.netbird.io/selfhosted/maintenance/configuration-files
- Troubleshooting: https://docs.netbird.io/selfhosted/troubleshooting
- Networks: https://docs.netbird.io/manage/networks
- Access Control: https://docs.netbird.io/manage/access-control
- Manage Network Access: https://docs.netbird.io/manage/access-control/manage-network-access
- DNS: https://docs.netbird.io/manage/dns
- Network Routes: https://docs.netbird.io/manage/network-routes
