# Teleport Web GUI Hands-On Lab (Ubuntu 24.04 LTS, Loopback-Only)

This self-hosted lab installs the official **Teleport Community Edition** (`teleport` package) on an isolated **Ubuntu 24.04 LTS** virtual machine, binds the Auth, SSH, and Proxy Web UI listeners strictly to `127.0.0.1`, and accesses the Teleport Web UI over an SSH loopback tunnel (`ssh -L 3080:127.0.0.1:3080`).

## Cost and Safety Notice

- **Zero cloud spend:** Everything runs locally on an isolated Ubuntu 24.04 LTS virtual machine using the free self-hosted Teleport Community Edition package.
- **Loopback-only exposure:** `/etc/teleport.yaml` binds the Auth Service (`127.0.0.1:3025`), SSH Service (`127.0.0.1:3022`), and Proxy Web UI (`127.0.0.1:3080`) exclusively to loopback. Do not expose this lab configuration to a public network.
- **Secrets handling:** Local user invite links and lab credentials are stored in a mode-600 file excluded by `.gitignore`. Never commit secrets, keys, state files, or VM disk images.

## Files in This Lab

- `install.sh` — Configures the official Teleport APT repository, installs `teleport` (Community Edition), generates a lab self-signed TLS certificate for `localhost`, writes `/etc/teleport.yaml` bound to `127.0.0.1`, starts `teleport.service`, and creates a local user (`labuser`) with its registration link saved to a mode-600 file.
- `verify.sh` — Confirms the official `teleport` package and binary version, `systemd` service status, `tctl status`, enrolled nodes (`tctl nodes ls`), strict `127.0.0.1`-only sockets (`ss -tlnp`), and a local HTTPS probe to `/v1/webapi/find`.
- `cleanup.sh` — Cleanly stops `teleport.service` and verifies zero remaining Teleport listeners without deleting the virtual machine or lab files.
- `teleport.sample.yaml` — Redacted sample v3 loopback-only Teleport configuration file.
- `.gitignore` — Excludes lab secrets, keys, certificates, logs, and VM files.

## Quick Start

1. Provision an isolated Ubuntu 24.04 LTS virtual machine with SSH access (`labadmin`).
2. Copy `install.sh`, `verify.sh`, and `cleanup.sh` to the VM and make them executable:
   ```bash
   chmod +x install.sh verify.sh cleanup.sh
   ```
3. Run the official installation and loopback configuration:
   ```bash
   ./install.sh
   ```
4. Verify the installation and loopback-only listeners:
   ```bash
   ./verify.sh
   ```
5. From your workstation, open an SSH loopback tunnel to the VM:
   ```bash
   ssh -i <your-lab-key> -N -L 3080:127.0.0.1:3080 labadmin@<vm-ip>
   ```
6. Open `https://localhost:3080` in your browser (accept the lab self-signed certificate), complete local user registration using the private invite link saved by `install.sh`, and tour the Teleport Web UI (Resources, browser SSH session, Active Sessions, Session Recordings, Audit Log, Users, and Roles).
7. When finished, stop the Teleport service cleanly without deleting the VM:
   ```bash
   ./cleanup.sh
   ```

## Official Teleport Documentation References

- Teleport documentation home: https://goteleport.com/docs/
- Installation: https://goteleport.com/docs/installation/
- Linux installation: https://goteleport.com/docs/installation/linux/
- Get started: https://goteleport.com/docs/get-started/
- Core concepts: https://goteleport.com/docs/core-concepts/
- Deploy a cluster: https://goteleport.com/docs/admin-guides/deploy-a-cluster/
- Server access introduction: https://goteleport.com/docs/enroll-resources/server-access/introduction/
- Server access getting started: https://goteleport.com/docs/enroll-resources/server-access/getting-started/
- Connect your client: https://goteleport.com/docs/connect-your-client/introduction/
- Web UI: https://goteleport.com/docs/connect-your-client/web-ui/
- tsh client: https://goteleport.com/docs/connect-your-client/tsh/
- Config reference: https://goteleport.com/docs/reference/config/
- Deployment config: https://goteleport.com/docs/reference/deployment/config/
- Architecture: https://goteleport.com/docs/reference/architecture/
