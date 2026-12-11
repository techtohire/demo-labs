# Icinga 2 & Icinga Web GUI Hands-On Lab (Isolated Ubuntu 24.04 LTS VM)

This lab installs official **Icinga 2**, **Icinga DB**, **Icinga DB Redis**, **MariaDB**, **Apache**, and **Icinga Web** (`icingaweb2` + `icingadb-web`) from the official Icinga Ubuntu package repository (`packages.icinga.com`) inside an isolated Ubuntu 24.04 LTS virtual machine, with every listener bound strictly to loopback (`127.0.0.1` / `::1`).

## Safety Warning

This is a local, isolated lab. **Never** expose an unhardened Icinga Web listener, Icinga 2 API (`5665`), Redis (`6380`), or MariaDB (`3306`) to a LAN or public network. Access the web GUI only through a local SSH loopback tunnel (`ssh -L 127.0.0.1:18080:127.0.0.1:80`).

## Verified Versions (Ubuntu 24.04.5 LTS)

- **Icinga 2:** `r2.16.6-1`
- **Icinga DB:** `v1.6.0`
- **Icinga DB Redis:** `8.2.11-1+ubuntu24.04`
- **Icinga Web 2:** `2.14.1-1+ubuntu24.04`
- **Icinga DB Web:** `1.5.0-1+ubuntu24.04`
- **Apache2:** `2.4.58-1ubuntu8.20`
- **MariaDB:** `1:10.11.14-0ubuntu0.24.04.1`
- **PHP:** `8.3.6`

## Quick Start

1. Provision a clean, isolated Ubuntu 24.04 LTS VM (2 vCPU, 4 GB RAM, 24 GB disk).
2. Copy `install.sh`, `verify.sh`, and `cleanup.sh` into the VM.
3. Run the official installer as root:
   ```bash
   sudo bash install.sh
   ```
   Lab-only credentials are generated into `/etc/icinga-lab/secrets.env` (`chmod 600`) and are never printed to stdout.
4. Forward the loopback web listener over SSH from your workstation:
   ```bash
   ssh -N -L 127.0.0.1:18080:127.0.0.1:80 ubuntu@<vm-ip>
   ```
5. Open `http://127.0.0.1:18080/icingaweb2/setup` in your browser and complete the Icinga Web setup wizard using the token and database credentials stored in `/etc/icinga-lab/secrets.env`.
6. Verify versions, service health, and loopback-only bindings:
   ```bash
   bash verify.sh
   ```
7. Perform non-destructive cleanup (stops services while preserving config, databases, and the VM):
   ```bash
   bash cleanup.sh
   ```

## Official Documentation References

- Icinga 2 Documentation: https://icinga.com/docs/icinga-2/latest/
- Icinga 2 Installation on Ubuntu: https://icinga.com/docs/icinga-2/latest/doc/02-installation/02-Ubuntu/
- Icinga Web Documentation: https://icinga.com/docs/icinga-web/latest/
- Icinga Web Installation: https://icinga.com/docs/icinga-web/latest/doc/02-Installation/
