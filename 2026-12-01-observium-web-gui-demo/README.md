# Observium Web GUI Hands-On Lab (Isolated Ubuntu 24.04 LTS VM)

Reusable scripts and documentation for installing and exploring **Observium Community Edition** inside an isolated **Ubuntu 24.04 LTS** virtual machine with Apache and SNMPd bound strictly to loopback (`127.0.0.1`).

> **Cost and Safety Warning:** This is a local, isolated lab using free Community Edition software. Never expose an unhardened Observium web listener or SNMP community string to a LAN or public network.

## Observed Lab Versions

| Component | Version Observed |
|---|---|
| Guest OS | Ubuntu 24.04.5 LTS (kernel `6.8.0-147-generic`) |
| Observium | Observium CE `26.1.14545` (`Observium CE 26.1`) |
| PHP | PHP `8.3.6` (CLI + `libapache2-mod-php8.3`) |
| Web Server | Apache `2.4.58` (Ubuntu), bound strictly to `127.0.0.1:80` |
| Database | MySQL `8.0.46-0ubuntu0.24.04.5` |
| Graphing | RRDtool `1.7.2` (74 RRD files generated for `localhost`) |

## Files in This Lab

- `install.sh` — Installs official Ubuntu 24.04 LTS packages (PHP 8.3, MySQL 8, Apache 2, RRDtool, SNMP), downloads and initializes Observium Community Edition, binds Apache strictly to `127.0.0.1:80`, configures loopback-only `snmpd` on `127.0.0.1:161`, adds the initial level-10 admin user and `localhost` device, runs initial discovery/poller, and installs `/etc/cron.d/observium`.
- `verify.sh` — Checks software versions, systemd service health, strict loopback-only listeners (`127.0.0.1:80` and `127.0.0.1:161`, failing if port 80 binds to `0.0.0.0` or `[::]`), HTTP 200 on `http://127.0.0.1/`, RRD file count, and MySQL device inventory.
- `cleanup.sh` — Non-destructive cleanup that disables `/etc/cron.d/observium` and stops `apache2`, `snmpd`, and `mysql` while leaving the VM, virtual disks, and lab data intact.
- `sample.env` — Redacted template for lab-only credentials (copy to `~/.observium-lab.env` with `chmod 600`).
- `.gitignore` — Excludes `.env`, keys, tokens, `vm/`, `*.vhdx`, `*.iso`, and temporary artifacts.

## Quick Start

1. Provision an isolated Ubuntu 24.04 LTS VM (for example, Hyper-V Gen 2 or VMware with at least 2–4 GB RAM and 30 GB disk).
2. Copy `sample.env` to `~/.observium-lab.env` on the VM, set your own lab-only passwords, and lock permissions to mode `600`:
   ```bash
   cp sample.env ~/.observium-lab.env
   chmod 600 ~/.observium-lab.env
   ```
3. Run the official installer script:
   ```bash
   chmod +x install.sh verify.sh cleanup.sh
   ./install.sh ~/.observium-lab.env
   ```
4. Verify loopback-only binding and HTTP/SNMP health:
   ```bash
   ./verify.sh
   ```
5. Access the Observium Web GUI from your host through a loopback-only SSH tunnel:
   ```bash
   ssh -i <your_vm_key> -N -L 127.0.0.1:18080:127.0.0.1:80 ubuntu@<vm_ip>
   ```
   Then browse to `http://127.0.0.1:18080/` and sign in with the level-10 admin account from `~/.observium-lab.env`.
6. When finished, run non-destructive cleanup inside the VM and stop (do not delete) the VM:
   ```bash
   ./cleanup.sh
   ```

## Official Documentation References

- Introduction: https://docs.observium.org/
- Ubuntu/Debian Install: https://docs.observium.org/install_debian/
- Configuration: https://docs.observium.org/configuration/
- Web-based Configuration: https://docs.observium.org/web_config/
- Authentication: https://docs.observium.org/authentication/
- Adding Devices: https://docs.observium.org/add_device/
- User Levels: https://docs.observium.org/user_levels/
- Poller Operation: https://docs.observium.org/poller/
- Creating Alert Checkers: https://docs.observium.org/alert_checker/
