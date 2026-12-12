# Official Wazuh Web GUI Hands-On Lab (Isolated Ubuntu 24.04 LTS VM)

Deploy official **Wazuh 4.14.11** on an isolated **Ubuntu 24.04 LTS** virtual machine using the documented installation assistant, lock every Wazuh listener strictly to `127.0.0.1`, reach the official Wazuh Dashboard over an encrypted loopback SSH tunnel, verify the installation, and stop the lab cleanly without deleting the VM.

> **Safety & Isolation Notice:** This lab is designed strictly for a local isolated virtual machine. Never expose `0.0.0.0`, a bridged LAN interface, or lab credentials to an untrusted network. Keep lab-only passwords in a mode-`600` file excluded by `.gitignore`.

## Architecture & Hardware Sizing (Per Official Docs)

Per the [Wazuh Quickstart](https://documentation.wazuh.com/current/quickstart.html), an all-in-one deployment (Wazuh Indexer, Wazuh Server, and Wazuh Dashboard on one host) for 1–25 agents recommends:

| Resource | Official Quickstart (1–25 Agents) | Verified Lab VM |
| :--- | :--- | :--- |
| Operating System | Ubuntu 24.04 LTS (64-bit x86_64) | Ubuntu 24.04.5 LTS (`6.8.0-147-generic`) |
| CPU | 4 vCPU | 4 vCPU |
| RAM | 8 GiB | 8 GiB static (`DynamicMemoryEnabled = False`) |
| Storage | 50 GB (90 days alert data) | 55 GB VHDX (53 GB root partition) |

### Central Components & Loopback-Only Bindings

Per the [Wazuh Components Overview](https://documentation.wazuh.com/current/getting-started/components/index.html):

- **Wazuh Dashboard** (`127.0.0.1:443`, HTTPS): Web interface for visualizing alerts, endpoints, Threat Hunting, File Integrity Monitoring (FIM), Security Configuration Assessment (SCA), Vulnerability Detection, rules, and RBAC.
- **Wazuh Indexer** (`127.0.0.1:9200` / `9300`): Full-text search and analytics engine that indexes and stores alerts.
- **Wazuh Server / Manager** (`127.0.0.1:55000` API, `127.0.0.1:1514` remote): Analyzes event data through decoders and rules (`4,519` built-in rules observed in Wazuh `4.14.11`), manages agents, and evaluates threat intelligence.
- **Wazuh Agent** (optional endpoint deployment): Multi-platform agent (Linux, Windows, macOS, Solaris, AIX, HP-UX; ~35 MB RAM average per official docs). Agentless monitoring is also supported for firewalls, switches, routers, and network IDS via Syslog, SSH, or API.

## Files in This Lab

- `install.sh` — Downloads and runs the official Wazuh 4.14 installation assistant (`wazuh-install.sh -a`), disables the Wazuh APT repository per official post-install guidance, saves the lab admin password to mode-`600` `~/.wazuh-lab.env`, and locks all listeners to `127.0.0.1`.
- `verify.sh` — Confirms official `wazuh-indexer`, `wazuh-manager`, and `wazuh-dashboard` packages, active systemd states, loopback-only listening sockets, mode-`600` credential file, and a local HTTPS `200` response from `https://127.0.0.1/app/login`.
- `cleanup.sh` — Stops `wazuh-dashboard`, `wazuh-manager`, and `wazuh-indexer` cleanly without deleting the VM or its disks.
- `sample-loopback.conf` — Redacted sample configuration showing the loopback-only overrides (no real passwords or keys).
- `.gitignore` — Excludes `.wazuh-lab.env`, `wazuh-install-files.tar`, password files, SSH keys, and VM disk/state files.

## Quick Steps

1. **Create an isolated Ubuntu 24.04 LTS VM** with **4 vCPU**, **static 8 GiB RAM** (disable Hyper-V Dynamic Memory so the guest does not balloon below 4 GiB), and at least **50 GB disk**.
2. **Install & lock to loopback** inside the VM:
   ```bash
   chmod +x install.sh verify.sh cleanup.sh
   ./install.sh
   ./verify.sh
   ```
3. **Open the encrypted loopback SSH tunnel** from your workstation:
   ```bash
   ssh -i <path-to-key> -N -L 127.0.0.1:18443:127.0.0.1:443 labadmin@<VM_IP>
   ```
4. **Open the official Wazuh Dashboard** in your browser at `https://127.0.0.1:18443`, accept the self-signed lab certificate, and sign in with `admin` and the password stored in `~/.wazuh-lab.env`.
5. **Clean up and stop the VM** when finished (without deleting the VM):
   ```bash
   ./cleanup.sh
   ```
   Then stop the VM from your hypervisor (`Stop-VM -Name wazuh-web-gui-demo-vm`).

## Real-World Gotchas Observed & Fixed

1. **Hyper-V Dynamic Memory Ballooning:** With Dynamic Memory enabled, Hyper-V ballooned the idle guest down to `924 MiB`, causing `wazuh-install.sh` to abort on its minimum hardware check. Disabling Dynamic Memory (`Set-VMMemory -DynamicMemoryEnabled $false -StartupBytes 8GB`) resolved the error cleanly.
2. **Wazuh 4.14 `api.yaml` Array Syntax:** Setting `host: 127.0.0.1` as a bare string caused `wazuh-apid` to exit with `APIError 2000: '127.0.0.1' is not of type 'array'`. Using `host: ['127.0.0.1']` satisfies the Wazuh 4.14 schema.
3. **`wazuh-authd` `<local_ip>` Validation:** `<remote>` accepts `<local_ip>127.0.0.1</local_ip>`, whereas `<auth>` rejects `<local_ip>` with `ERROR (1230)`. In a loopback-only single-host lab, setting `<disabled>yes</disabled>` in `<auth>` prevents port `1515` from binding on `0.0.0.0`.

## Official Documentation Sources

- Wazuh Documentation Home: https://documentation.wazuh.com/current/index.html
- Quickstart: https://documentation.wazuh.com/current/quickstart.html
- Installation Guide: https://documentation.wazuh.com/current/installation-guide/index.html
- Wazuh Server: https://documentation.wazuh.com/current/installation-guide/wazuh-server/index.html
- Wazuh Indexer: https://documentation.wazuh.com/current/installation-guide/wazuh-indexer/index.html
- Wazuh Dashboard: https://documentation.wazuh.com/current/installation-guide/wazuh-dashboard/index.html
- Wazuh Agent: https://documentation.wazuh.com/current/installation-guide/wazuh-agent/index.html
- Wazuh Dashboard User Manual: https://documentation.wazuh.com/current/user-manual/wazuh-dashboard/index.html
- Components Overview: https://documentation.wazuh.com/current/getting-started/components/index.html
- RBAC: https://documentation.wazuh.com/current/user-manual/user-administration/rbac.html

## Installation

**Prerequisites:** a disposable Ubuntu 24.04 LTS VM with 4 vCPU, 8 GiB RAM (static) and at least 50 GB disk, a sudo user, and internet access to `packages.wazuh.com`. The all-in-one install is not meant for a shared workstation.

`install.sh` installs **Wazuh 4.14** with the official all-in-one installer (it downloads `https://packages.wazuh.com/4.14/wazuh-install.sh`, `WAZUH_MINOR="4.14"`), then pins the services to loopback and disables the apt source so the version doesn't drift.

```bash
git clone https://github.com/techtohire/demo-labs.git
cd demo-labs/2026-12-03-wazuh-web-gui-demo
chmod +x install.sh verify.sh cleanup.sh
./install.sh            # generated admin password is stored in ~/.wazuh-lab.env inside the VM
./verify.sh
```

To reach the dashboard from your workstation, use the SSH tunnel from the Quick Steps (`ssh -i <path-to-key> -N -L 127.0.0.1:18443:127.0.0.1:443 <user>@<VM address>`) and open `https://127.0.0.1:18443`.
