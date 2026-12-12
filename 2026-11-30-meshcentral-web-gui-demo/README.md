# MeshCentral Web GUI Hands-On Lab (Isolated Ubuntu 24.04 LTS VM, Loopback-Only)

Hands-on lab for installing official **MeshCentral** from the official Node.js and npm path inside an isolated Hyper-V Generation 2 Ubuntu 24.04 LTS VM, binding its HTTP and HTTPS web listeners strictly to `127.0.0.1`, disabling LAN multicast discovery, touring the live web GUI safely, and stopping the service and VM cleanly.

> **Safety Warning:** By default, MeshCentral starts in LAN-only mode and uses local network multicasting so MeshAgents can discover the server on the local subnet. Running that default on a shared LAN is unsafe. This lab keeps MeshCentral inside an isolated Hyper-V Generation 2 Ubuntu 24.04 LTS VM, binds HTTP (80) and HTTPS (443) strictly to `127.0.0.1`, disables LAN multicast discovery (`"WANonly": true`, `"cert": "127.0.0.1"`, `"mpsPort": 0`), and never installs MeshAgent on the Windows host or any LAN device.

## What MeshCentral Is

Per official MeshCentral documentation, MeshCentral is a free, open-source remote device management web server written in JavaScript and Node.js, installed with npm, providing a browser-based UI for managing computers that have the MeshAgent installed.

## Lab Architecture & Isolation

- **Hypervisor:** Hyper-V Generation 2 VM (`meshcentral-gui-demo-vm`, 4 vCPUs, 4 GB RAM, 20 GB VHDX)
- **Guest OS:** Ubuntu 24.04.5 LTS (`6.8.0-147-generic`)
- **Network Switch:** Isolated Hyper-V `Default Switch` (NAT only — never attached to the bridged physical LAN switch)
- **Web Listeners:** `127.0.0.1:80` (HTTP 302 redirect to HTTPS) and `127.0.0.1:443` (HTTPS 200 OK with expected first-visit self-signed certificate)
- **Service User:** Dedicated non-root `meshcentral` system user with `CAP_NET_BIND_SERVICE` (never run or `npm install` as `root`)
- **Agents:** Zero host or LAN agents enrolled

## Files in This Lab

- `install.sh` — Installs official Node.js 22 LTS + npm, creates the non-root `meshcentral` user and `/opt/meshcentral`, installs `meshcentral` via `npm` without `sudo`, applies `config.sample.json`, and starts `meshcentral.service`.
- `config.sample.json` — Official-style `meshcentral-data/config.json` binding HTTP/HTTPS strictly to `127.0.0.1` (`portBind`, `redirPortBind`, `WANonly: true`, `cert: "127.0.0.1"`, `mpsPort: 0`).
- `verify.sh` — Verifies the official `meshcentral` npm package is installed, confirms `meshcentral.service` is active, confirms TCP 80 and TCP 443 listen strictly on `127.0.0.1` with zero `0.0.0.0` or UDP multicast listeners, and checks the HTTP-to-HTTPS redirect and HTTPS 200 response.
- `cleanup.sh` — Stops and disables `meshcentral.service` cleanly and verifies ports `127.0.0.1:80` and `127.0.0.1:443` are closed without deleting the VM or its VHDX.
- `.gitignore` — Prevents committing `vm/`, `*.vhdx`, `*.iso`, SSH keys, certificates, or `.env` secrets.

## Quick Run Steps (Inside the Isolated Ubuntu 24.04 LTS VM)

```bash
chmod +x install.sh verify.sh cleanup.sh
./install.sh
./verify.sh
```

Then open `http://127.0.0.1/` in a browser **inside the VM**:
1. MeshCentral redirects HTTP to `https://127.0.0.1/`.
2. Accept the expected first-visit self-signed certificate warning.
3. Click **Create one** to create the first lab-only user account (the first user account automatically becomes the server administrator).
4. Tour **My Devices**, **My Account**, **My Events**, **My Files**, **My Users**, and **My Server** (including **Show server configuration** to confirm `portBind: "127.0.0.1"` and `redirPortBind: "127.0.0.1"`).

## Cleanup (Preserve VM and VHDX)

Inside the VM:
```bash
./cleanup.sh
```

On the Windows Hyper-V host (stop without deleting the VM or VHDX):
```powershell
Stop-VM -Name meshcentral-gui-demo-vm
```

## Observed Lab Results

- **Guest OS:** Ubuntu 24.04.5 LTS (`6.8.0-147-generic`)
- **Runtime:** Node.js `v22.23.5`, npm `10.9.9`
- **Package:** `meshcentral` `1.3.2` installed in `/opt/meshcentral/node_modules/meshcentral`
- **Listeners (`ss -tulpn`):** `127.0.0.1:80` and `127.0.0.1:443` (zero `0.0.0.0`, zero `[::]`, zero UDP multicast sockets)
- **HTTP Check:** `http://127.0.0.1/` returned `302 Found` to `https://127.0.0.1:443/`
- **HTTPS Check:** `https://127.0.0.1/` returned `200 OK`
- **GUI State:** 1 site administrator (`labops`), 1 lab device group (`Isolated-Loopback-Lab`), 0 enrolled agents

## Official Sources

- MeshCentral Quickstart Guide: https://docs.meshcentral.com/install/quickstart/
- MeshCentral Official Documentation: https://docs.meshcentral.com/meshcentral/
- MeshCentral Security Guidance: https://docs.meshcentral.com/meshcentral/security/
- MeshCentral GitHub Repository: https://github.com/Ylianst/MeshCentral
- Official npm Package (`meshcentral`): https://www.npmjs.com/package/meshcentral
- Official Node.js Downloads: https://nodejs.org/

## Installation

**Prerequisites:** a disposable Ubuntu 24.04 LTS VM (the demo used an isolated Hyper-V VM with 4 vCPUs, 4 GB RAM and a 20 GB disk), a sudo user, internet access to `deb.nodesource.com` and the npm registry. Do not run this on a machine you care about.

`install.sh` does the installation for you: it installs Node.js 22 LTS from NodeSource (`apt`), `npm`, `jq` and `libcap2-bin`, lets the non-root node binary bind 127.0.0.1:80/443, creates a non-root `meshcentral` user and runs `npm install meshcentral` (latest release at the time you run it), then writes a loopback-only config based on `config.sample.json`.

```bash
git clone https://github.com/techtohire/demo-labs.git
cd demo-labs/2026-11-30-meshcentral-web-gui-demo
chmod +x install.sh verify.sh cleanup.sh
./install.sh
./verify.sh
```

Then open `http://127.0.0.1/` inside the VM, accept the self-signed certificate warning and create the first (administrator) account with a lab-only password.

## Upstream source (vendored copy)

The software used in this demo is open source. A snapshot of its public repository (a shallow clone with the `.git` folder removed) is copied into this folder so the demo is reproducible. These are the project's own files under its own license; see each project for the current version.

| Project | Source | Commit | Copy |
|---|---|---|---|
| Ylianst/MeshCentral | https://github.com/Ylianst/MeshCentral | `d9698175a7357480f0851d2b8ad283bb22b8bd07` | [`upstream/MeshCentral/`](upstream/MeshCentral/) |

Files over 50 MB skipped for `MeshCentral`: none.
