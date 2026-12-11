# Beszel Web GUI Hands-On Lab (Loopback-Only Ubuntu 24.04 LTS VM)

Hands-on self-hosted monitoring lab deploying the official **Beszel** hub (`henrygd/beszel:latest`) and local agent (`henrygd/beszel-agent:latest`) on an isolated Ubuntu 24.04 LTS virtual machine with every listener locked to loopback (`127.0.0.1:18090`).

## Architecture & Safety Design

- **Hub (`henrygd/beszel:latest`)**: PocketBase-based web dashboard and historical metrics store, published **strictly to loopback** (`127.0.0.1:18090:8090`, never `0.0.0.0:8090`).
- **Agent (`henrygd/beszel-agent:latest`)**: Lightweight Go agent configured with the official local Unix socket pattern (`LISTEN: /beszel_socket/beszel.sock`), `HUB_URL: http://127.0.0.1:18090`, `CAP_NET_RAW` for ICMP network monitors, and credentials loaded from a mode-600 `.env` file excluded by `.gitignore`.
- **Browser access**: Accessed over an encrypted loopback SSH local port forward:
  ```bash
  ssh -N -L 127.0.0.1:18090:127.0.0.1:18090 labuser@<VM_IP>
  ```
  Then open `http://127.0.0.1:18090` in your browser.
- **No external alerts**: Notifications and Heartbeat settings are toured in the official web GUI without sending any external alerts.

## Files in This Lab

| File | Purpose |
| --- | --- |
| `install.sh` | Installs Docker Engine + Compose plugin on Ubuntu 24.04 LTS, creates mode-600 `.env` and loopback-only `docker-compose.yml`, pulls official images, and starts the Beszel hub. |
| `verify.sh` | Verifies official container health, hub/agent versions, `http://127.0.0.1:18090/api/health`, mode-600 `.env`, and confirms zero non-loopback Beszel listeners (`0.0.0.0` or `45876`). |
| `cleanup.sh` | Stops Beszel hub and agent containers (`docker compose stop`) without deleting lab data or the virtual machine. |
| `docker-compose.sample.yml` | Redacted sample Compose configuration matching the official getting-started, network-monitors, and healthchecks guides, hardened to loopback. |
| `.env.example` | Redacted environment placeholder file (copy to `.env`, set `chmod 600 .env`, never commit). |
| `.gitignore` | Excludes `.env`, keys, Beszel runtime data, sockets, and VM disk/state files. |

## Quick Start (Inside an Isolated Ubuntu 24.04 LTS VM)

1. Copy `install.sh`, `verify.sh`, and `cleanup.sh` into `~/beszel-lab/` on the VM and make them executable:
   ```bash
   chmod +x ~/beszel-lab/*.sh
   ```
2. Run the installer to start the loopback-only Beszel hub:
   ```bash
   bash ~/beszel-lab/install.sh
   bash ~/beszel-lab/verify.sh
   ```
3. Open a loopback SSH tunnel from your host to the VM and browse to `http://127.0.0.1:18090`:
   - Create the initial admin account (for example, `admin@beszel.lab.internal`).
   - Click **Add System**, set Name to `beszel-lab-vm` and Host / IP to `/beszel_socket/beszel.sock`.
   - Copy the generated Public Key and Token into `~/beszel-lab/.env` (`chmod 600 ~/beszel-lab/.env`) and submit **Add System**.
4. Start the local agent and verify:
   ```bash
   cd ~/beszel-lab && sudo docker compose up -d beszel-agent
   bash ~/beszel-lab/verify.sh
   ```
5. In the official web GUI, tour:
   - **All Systems** and **System Detail** (host CPU, Memory, Disk, I/O, Network, Load Average, and Docker container metrics)
   - **Containers** (global container overview)
   - **Network Monitors** (ICMP, TCP, HTTP, and DNS probes from the agent; requires agent `>= 0.20.0`)
   - **Alerts**, **Settings -> General**, **Notifications** (Shoutrrr), **Tokens & Fingerprints**, **Alert History**, **Heartbeat**, and **YAML Config**
6. Stop containers cleanly when finished (and power off the VM without deleting it):
   ```bash
   bash ~/beszel-lab/cleanup.sh
   ```

## Observed Lab Results

- **OS**: Ubuntu 24.04.5 LTS (isolated Hyper-V Gen 2 VM)
- **Docker**: Docker Engine 29.10.1, Docker Compose v5.8.1
- **Official Hub Version**: `beszel version 0.21.2` (`henrygd/beszel:latest`)
- **Official Agent Version**: `beszel-agent 0.21.2` (`henrygd/beszel-agent:latest`)
- **Loopback Verification**: `127.0.0.1:18090` listening only (`http://127.0.0.1:18090/api/health` -> `{"message":"API is healthy.","code":200,"data":{}}`), zero `0.0.0.0` or `45876` listeners; agent connected over outbound loopback WebSocket to `127.0.0.1:18090`.
- **Observed Network Monitor Probes** (0% packet loss across all four):
  - `TCP` `127.0.0.1:18090` (10s interval): `265 µs`
  - `ICMP` `127.0.0.1` (10s interval): `105 µs`
  - `HTTP` `http://127.0.0.1:18090/api/health` (10s interval): `2.64 ms`
  - `DNS` `beszel.dev` (15s interval): `102.5 ms`

## Official Beszel Documentation

- https://beszel.dev/
- https://beszel.dev/guide/what-is-beszel
- https://beszel.dev/guide/getting-started
- https://beszel.dev/guide/hub-installation
- https://beszel.dev/guide/agent-installation
- https://beszel.dev/guide/network-monitors
- https://beszel.dev/guide/notifications/
- https://beszel.dev/guide/healthchecks
- https://beszel.dev/guide/advanced-deployment
- https://beszel.dev/guide/common-issues
- https://beszel.dev/guide/environment-variables
- https://beszel.dev/guide/additional-disks
- https://beszel.dev/guide/heartbeat
- https://beszel.dev/guide/security
