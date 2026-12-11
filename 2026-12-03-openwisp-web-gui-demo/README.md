# OpenWISP Web GUI Hands-On Lab (Ubuntu 24.04 LTS, Loopback-Only)

This lab deploys the official **OpenWISP** network management platform on an isolated **Ubuntu 24.04 LTS** virtual machine using the documented Ansible installer (`openwisp.openwisp2` 26.9.1), binds every OpenWISP service strictly to loopback (`127.0.0.1`), and accesses the official web GUI through an encrypted loopback SSH tunnel.

## Architecture and Isolation

- **Guest OS:** Isolated Ubuntu 24.04.5 LTS VM (Hyper-V Generation 2, 4 vCPU, 6 GB dynamic RAM, 30 GB dynamic VHDX).
- **Zero Cloud Spend:** Runs entirely locally with no public IP exposure.
- **Installed Official OpenWISP Modules (Ansible role `openwisp.openwisp2` 26.9.1):**
  - `openwisp-controller 1.3.3` (Config, PKI, Connection, Geo, Subnet Division)
  - `openwisp-ipam 1.3.1`
  - `openwisp-monitoring 1.3` (with InfluxDB + Celery)
  - `openwisp-network-topology 1.3.1`
  - `openwisp-users 1.3.3`
  - `openwisp-notifications 1.3`, `openwisp-utils 1.3.1`, `netjsonconfig 1.3.2`, `Django 5.2.20`
- **Loopback-Only Bindings:**
  - Nginx HTTPS/HTTP: `127.0.0.1:443`, `127.0.0.1:80`
  - InfluxDB: `127.0.0.1:8086`, `127.0.0.1:8088`
  - Redis: `127.0.0.1:6379` (and `[::1]:6379`)
- **Sample Addressing:** RFC 5737 documentation subnet `192.0.2.0/24` (`192.0.2.10` allocated in OpenWISP IPAM).

## Quick Start

1. Provision a clean Ubuntu 24.04 LTS VM (minimum 2 CPUs, 2 GB RAM; 4 CPUs / 6 GB RAM recommended).
2. Copy `install.sh`, `verify.sh`, and `cleanup.sh` into the Ubuntu VM and run:

```bash
chmod +x install.sh verify.sh cleanup.sh
./install.sh
```

3. Verify official packages, running Supervisor services, loopback-only listeners, and local HTTPS health:

```bash
./verify.sh
```

4. From your workstation, open a loopback-only SSH tunnel to reach the official OpenWISP web GUI:

```bash
ssh -N -L 127.0.0.1:18443:127.0.0.1:443 <user>@<vm-ip>
```

5. Open `https://127.0.0.1:18443/admin/` in your browser and sign in with `admin` and the generated password stored in `~/.openwisp-lab-creds` (mode `600`).

## Known Ubuntu 24.04 LTS Installation Notes

- **NTP package conflict:** Ubuntu 24.04 ships with `systemd-timesyncd`, which conflicts with `ntpsec` during the `Install ntp` task. Setting `openwisp2_install_ntp: false` in `playbook.yml` skips `ntpsec` cleanly while keeping `systemd-timesyncd`.
- **Extra Django settings format:** `openwisp2_extra_django_settings` requires a YAML mapping (key-value dictionary), not a list of strings. See `playbook.example.yml`.

## Cleanup (Preserve VM)

To stop all OpenWISP services cleanly without deleting data or the VM:

```bash
./cleanup.sh
```

Then stop the VM from your hypervisor host without deleting its disk or configuration files:

```powershell
Stop-VM -Name openwisp-web-gui-demo-vm
```

## Official Documentation References

- OpenWISP Home: https://openwisp.org/
- Documentation Index: https://openwisp.io/docs/stable/
- Project Overview: https://openwisp.io/docs/stable/project-overview.html
- Official Installers: https://openwisp.io/docs/stable/installers.html
- Ansible Quickstart: https://openwisp.io/docs/stable/ansible/user/quickstart.html
- System Requirements: https://openwisp.io/docs/stable/ansible/user/system-requirements.html
- Controller Intro: https://openwisp.io/docs/stable/controller/user/intro.html
- Configuration Templates: https://openwisp.io/docs/stable/controller/user/templates.html
- Device Groups: https://openwisp.io/docs/stable/controller/user/device-groups.html
- IPAM Module: https://openwisp.io/docs/stable/ipam/index.html
- Monitoring Module: https://openwisp.io/docs/stable/monitoring/index.html
- Network Topology Module: https://openwisp.io/docs/stable/network-topology/index.html
- OpenWrt Agents Overview: https://openwisp.io/docs/stable/openwrt-agents.html
- Users Module: https://openwisp.io/docs/stable/users/index.html
