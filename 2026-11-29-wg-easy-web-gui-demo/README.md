# WireGuard Easy (wg-easy) Admin Web GUI Hands-On Lab

Hands-on lab deploying the official **wg-easy** (`ghcr.io/wg-easy/wg-easy:15`, resolved to `v15.5.0`) container inside an isolated Hyper-V Generation 2 Ubuntu 24.04 LTS VM with loopback-only web UI binding (`127.0.0.1:51821`).

> **Non-Affiliation Notice (from official GitHub README):**
> wg-easy is licensed under AGPL-3.0-only and is not affiliated, associated, authorized, endorsed by, or in any way officially connected with Jason A. Donenfeld, ZX2C4, or Edge Security. "WireGuard" and the "WireGuard" logo are registered trademarks of Jason A. Donenfeld.

## Lab Environment & Verified Versions

- **Virtual Machine:** Hyper-V Generation 2 Ubuntu 24.04.5 LTS (`wg-easy-gui-demo-vm`), 2 vCPU, 4 GB RAM, 24 GB VHDX, attached to internal `Default Switch`
- **Kernel:** `6.8.0-147-generic`
- **Container Runtime:** Official Docker Engine `29.10.1` + Docker Compose plugin `v5.8.1` (installed from the official Docker apt repository; no snap, no WSL2, no Docker Desktop)
- **Pinned Image:** `ghcr.io/wg-easy/wg-easy:15` (resolved to `v15.5.0`, digest `sha256:071f79a639e9361123a5e57733107320207b844ddbbd92dfa6962f541fe8aac8`)
- **Avoid `latest`:** Per official docs, the `latest` tag points to the older `v14` release and should be avoided.

## Security & Exposure Warnings

1. **Loopback-Only Binding:** `PORT` defaults to `51821` and `HOST` defaults to `0.0.0.0`. This lab publishes `"127.0.0.1:51821:51821/tcp"` and `"127.0.0.1:51820:51820/udp"` so neither the web console nor WireGuard UDP is exposed to the Windows host, LAN, or internet.
2. **HTTP (`INSECURE=true`) Warning:** Official docs require `INSECURE=true` to allow logins over plain HTTP, and warn explicitly that this is insecure and a TLS reverse proxy (such as Caddy or Traefik) should be used in production. In this lab, `INSECURE=true` is acceptable **only** because the web UI is bound exclusively to `127.0.0.1:51821` inside an isolated VM and accessed via an SSH local tunnel.
3. **Password & Key Hygiene:** Never commit `INIT_PASSWORD`, password hashes, `.env` files, private keys, preshared keys, or unredacted QR codes. If you use unattended setup (`INIT_ENABLED=true` and grouped `INIT_*` variables) on first start, remove those variables immediately after setup completes.

## Quick Start (Inside the Isolated Ubuntu 24.04 VM)

1. Install official Docker Engine from the Docker apt repository (`https://docs.docker.com/engine/install/ubuntu/`).
2. Copy `docker-compose.yml` and `verify.sh` into `/opt/wg-easy-lab` on the VM.
3. Start the container (always use `up` / `down`, **never** `start` / `stop` per official docs):

   ```bash
   cd /opt/wg-easy-lab
   sudo docker compose pull
   sudo docker compose up -d
   ```

4. Verify health and loopback-only sockets:

   ```bash
   chmod +x verify.sh
   ./verify.sh
   ```

5. From the Windows host, open a local SSH loopback tunnel to reach the web console safely:

   ```powershell
   ssh -i <path-to-your-vm-key> -N -L 127.0.0.1:51821:127.0.0.1:51821 labadmin@<VM_IP>
   ```

   Then open `http://127.0.0.1:51821/` in a light-theme browser to complete the 5-step first-start setup wizard (`/setup/1` through `/setup/success`), sign in, create clients, inspect the Admin Panel (`General`, `Config`, `Interface`, `Hooks`), and test the QR/config workflow while keeping all keys private.

## Cleanup & Stop the VM

Inside the Ubuntu VM:

```bash
chmod +x cleanup.sh
./cleanup.sh
```

Then stop the Hyper-V VM from Windows PowerShell (do not delete the VM or VHDX if you want to reuse it):

```powershell
Stop-VM -Name wg-easy-gui-demo-vm
Get-VM -Name wg-easy-gui-demo-vm | Select-Object Name, State
```

## Official Sources

- Official Docs Home: https://wg-easy.github.io/wg-easy/latest/
- Getting Started & Tagging Convention: https://wg-easy.github.io/wg-easy/latest/getting-started/
- Optional Configuration (`PORT`, `HOST`, `INSECURE`): https://wg-easy.github.io/wg-easy/latest/advanced/config/optional-config/
- Unattended Setup (`INIT_*` groups): https://wg-easy.github.io/wg-easy/latest/advanced/config/unattended-setup/
- No Reverse Proxy (`INSECURE=true` warning): https://wg-easy.github.io/wg-easy/latest/examples/tutorials/reverse-proxyless/
- Official GitHub Repository: https://github.com/wg-easy/wg-easy
- Official Container Image: `ghcr.io/wg-easy/wg-easy:15`

## Upstream source (vendored copy)

The software used in this demo is open source. A snapshot of its public repository (a shallow clone with the `.git` folder removed) is copied into this folder so the demo is reproducible. These are the project's own files under its own license; see each project for the current version.

| Project | Source | Commit | Copy |
|---|---|---|---|
| wg-easy/wg-easy | https://github.com/wg-easy/wg-easy | `e4bf1b181e2ca0095c87b8a3ce6f6efdcf8821ee` | [`upstream/wg-easy/`](upstream/wg-easy/) |

Files over 50 MB skipped for `wg-easy`: none.
