# Graylog Web GUI Hands-On Lab (Ubuntu 24.04 LTS, Loopback-Only)

Reusable hands-on lab for installing official **Graylog 7.2 Open** (`graylog-server`), **Graylog Data Node** (`graylog-datanode`), and **MongoDB 8.0** (`mongodb-org`) on an isolated Ubuntu 24.04 LTS Hyper-V virtual machine, with the web interface bound strictly to `127.0.0.1:9000` and accessed over a loopback SSH tunnel.

## Architecture & Safety Boundaries

- **Isolated VM:** Ubuntu 24.04 LTS (`graylog-web-gui-demo-vm`, 4 vCPUs, 8 GB RAM, 32 GB VHDX stored under `E:\antigravity\demo-vms\graylog-web-gui-demo-vm\`).
- **Official Packages (observed in this lab):**
  - `mongodb-org` `8.0.38` (bound to `127.0.0.1:27017`)
  - `graylog-datanode` `7.2.2-2` (`opensearch_heap = 2g`)
  - `graylog-server` `7.2.2-2` (Graylog Open, `-Xms2g -Xmx2g`, bound strictly to `127.0.0.1:9000`)
- **No public exposure:** `http_bind_address` is set to `127.0.0.1:9000` (never `0.0.0.0`), and `http_external_uri` is set to `http://127.0.0.1:19000/`.
- **Loopback SSH tunnel:** Access the web GUI from your workstation via:
  ```powershell
  ssh -N -L 127.0.0.1:19000:127.0.0.1:9000 labadmin@<vm-ip>
  ```
- **Synthetic RFC 5737 fixtures only:** All sample syslog events use RFC 5737 documentation ranges (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) and `.lab.internal` hostnames.
- **Credential hygiene:** Secrets live in a `chmod 600` `.env` file (`~/.graylog-lab.env`) excluded by `.gitignore`. Never commit real credentials or VM disks.

## Files

| File | Purpose |
| --- | --- |
| `install.sh` | Installs MongoDB 8.0, Graylog 7.2 Data Node, and Graylog Open on Ubuntu 24.04 LTS with loopback-only bindings. |
| `verify.sh` | Verifies active services, `vm.max_map_count`, `127.0.0.1:9000` bind, `/api/system/lbstatus` (`ALIVE`), and mode-600 `.env`. |
| `cleanup.sh` | Stops `graylog-server`, `graylog-datanode`, and `mongod` cleanly without deleting VM disks or data. |
| `sample.env` | Safe template for `~/.graylog-lab.env` (no real secrets). |
| `.gitignore` | Excludes `.env`, SSH keys, certificates, logs, and VM disk/config files. |

## Quick Start

1. Copy `install.sh`, `verify.sh`, and `cleanup.sh` to your isolated Ubuntu 24.04 LTS VM.
2. Run the official single-node loopback installer:
   ```bash
   chmod +x install.sh verify.sh cleanup.sh
   ./install.sh
   ```
3. On your workstation, open the loopback SSH tunnel:
   ```powershell
   ssh -N -L 127.0.0.1:19000:127.0.0.1:9000 labadmin@<vm-ip>
   ```
4. Complete the one-time Preflight login using the temporary password printed in `/var/log/graylog-server/server.log` (create CA, renewal policy, provision Data Node certificate, and resume startup).
5. Open `http://127.0.0.1:19000/` and sign in with your configured `admin` password.
6. In **System > Inputs**, launch a **Syslog UDP** input bound to `127.0.0.1` on port `1514`, complete the Input Setup Wizard (**Routing -> Launch -> Diagnosis**), and send RFC 5737 test events to `127.0.0.1:1514`.
7. Validate the environment:
   ```bash
   ./verify.sh
   ```
8. Stop services safely when finished (VM disks are preserved):
   ```bash
   ./cleanup.sh
   ```

## Official Graylog Documentation

- Graylog Documentation: https://go2docs.graylog.org/current/home.htm
- What is Graylog: https://go2docs.graylog.org/current/what_is_graylog/what_is_graylog.htm
- Ubuntu Installation: Single Graylog Node: https://go2docs.graylog.org/current/downloading_and_installing_graylog/ubuntu_installation.htm
- Direct Deployment: https://go2docs.graylog.org/current/downloading_and_installing_graylog/operating_system_packages.htm
- The Web Interface: https://go2docs.graylog.org/current/setting_up_graylog/web_interface.htm
- Inputs: https://go2docs.graylog.org/current/getting_in_log_data/inputs.htm
