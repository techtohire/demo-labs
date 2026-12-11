# Ansible Semaphore UI Hands-On Lab (Loopback Ubuntu 24.04 LTS VM)

This lab deploys official **Semaphore UI** (also called **Ansible Semaphore**, `semaphoreui/semaphore:v2.20.24`) inside an isolated **Ubuntu 24.04 LTS** virtual machine using official Docker Engine, binds the web interface strictly to loopback (`127.0.0.1:3000`), and walks through a complete safe Ansible workflow targeting `localhost` only.

## Official Sources

- Semaphore UI Documentation: https://semaphoreui.com/docs
- Semaphore UI Installation Guide: https://semaphoreui.com/docs/admin-guide/installation
- Semaphore UI Docker Installation: https://semaphoreui.com/docs/admin-guide/installation/docker

## What This Lab Builds

- **Isolated VM**: Ubuntu 24.04 LTS (Hyper-V Gen 2 or VMware), with Docker Engine installed inside the VM (not Docker Desktop on Windows and not WSL2).
- **Official Container Image**: `semaphoreui/semaphore:v2.20.24` (SQLite backend persisted on the `semaphore-data` Docker volume).
- **Loopback-Only Web Listener**: Port `3000` is bound strictly to `127.0.0.1:3000:3000` inside the VM — never `0.0.0.0`, never exposed to the Windows host or LAN neighbors.
- **Credential Hygiene**: `install.sh` generates a random admin password and 32-byte base64 `SEMAPHORE_ACCESS_KEY_ENCRYPTION` key into a mode-`600` `.env` file (excluded by `.gitignore`) without printing secrets to stdout.
- **Safe Local Automation**: Uses a local read-only Git repository (`/opt/semaphore-lab-repo:ro`), a loopback-only static inventory (`localhost ansible_connection=local ansible_host=127.0.0.1`), and `playbooks/localhost-check.yml` (`ansible.builtin.ping`, safe runtime facts, and a `check_mode: true` / `diff: true` RFC 5737 `Loopback0` snippet).

## Files in This Folder

| File | Purpose |
| --- | --- |
| `docker-compose.yml` | Official SQLite Semaphore UI Compose definition pinned to `v2.20.24` and bound to `127.0.0.1:3000:3000` |
| `.env.example` | Redacted sample configuration (no real passwords or keys) |
| `install.sh` | Installs Docker Engine on Ubuntu 24.04 LTS, generates mode-`600` `.env`, initializes the local Git repo, and starts Semaphore UI |
| `verify.sh` | Verifies Docker Engine, official image/version, `127.0.0.1:3000` loopback-only listener (`ss -tlnp`), `.env` mode `600`, and `/api/ping` HTTP 200 |
| `cleanup.sh` | Stops the Semaphore UI container (`docker compose stop`) without deleting Docker volumes or the VM |
| `playbooks/localhost-check.yml` | Safe localhost-only ping, runtime facts, and RFC 5737 dry-run diff playbook |
| `.gitignore` | Excludes `.env`, keys, databases, `vm/`, and `.vhdx` / `.iso` disk images |

## Quick Start (Inside the Isolated Ubuntu 24.04 LTS VM)

```bash
chmod +x install.sh verify.sh cleanup.sh
bash install.sh
bash verify.sh
```

Then open a browser **inside the Ubuntu VM** and navigate to:

```text
http://127.0.0.1:3000
```

Sign in with the `SEMAPHORE_ADMIN` (`admin`) and generated password stored in your local mode-`600` `.env` file.

## GUI Walkthrough Steps

1. **Create Project**: `Network Lab Demo`
2. **Key Store**: Create `Local No-Auth Key` (Type: `None`)
3. **Repositories**: Create `Local Playbook Repo` (`file:///opt/semaphore-lab-repo`, Branch: `main`, Access Key: `Local No-Auth Key`)
4. **Variable Groups**: Create `Loopback Lab Vars`
5. **Inventory**: Create `Localhost Loopback Only` (Ansible Inventory, User Credentials: `Local No-Auth Key`, Type: `Static`):
   ```ini
   [local]
   localhost ansible_connection=local ansible_host=127.0.0.1
   ```
6. **Task Templates**: Create `Safe Loopback Check` (Ansible Playbook, Repository: `Local Playbook Repo`, Path: `localhost-check.yml`, Inventory: `Localhost Loopback Only`, Variable Groups: `Loopback Lab Vars`)
7. **Run Task**: Launch `Safe Loopback Check` and confirm `Status: Success` (`ok=5 changed=1 unreachable=0 failed=0`) plus the Dashboard `HISTORY` and `ACTIVITY` audit tabs.

## Observed Lab Versions & Verification

- Guest OS: Ubuntu 24.04.5 LTS (`6.8.0-147-generic`)
- Docker Engine: `29.10.1` / Docker Compose: `v5.8.1`
- Semaphore UI: `semaphoreui/semaphore:v2.20.24` (`v2.20.24-7cf38e07-1794403222`)
- Loopback listener: `LISTEN 0 4096 127.0.0.1:3000 0.0.0.0:*`
- Health check: `GET http://127.0.0.1:3000/api/ping -> HTTP 200`
- Task #1 result: `Loopback ping succeeded: pong`, `Ansible Version: 2.20.11`, dry-run diff for `Loopback0` (`192.0.2.1/32`), `PLAY RECAP: localhost ok=5 changed=1 unreachable=0 failed=0`

## Cleanup

Stop the Semaphore UI container inside the VM without deleting volumes or the VM:

```bash
bash cleanup.sh
```

Then stop the VM cleanly from your hypervisor host (without deleting the VM or its virtual disk):

```powershell
Stop-VM -Name semaphore-gui-demo-vm
```
