# Webmin Web GUI Hands-On Lab: Networking and Loopback Ubuntu VM

Install official open-source **Webmin 2.680** on an isolated **Ubuntu 24.04.5 LTS** virtual machine, bind the Webmin listener strictly to loopback (`127.0.0.1:10000`), connect over an encrypted SSH tunnel, and inspect the live networking, firewall, SSH, user, and system log modules in the official light theme.

## Product Scope & Contrasts

- **Webmin**: Web-based system administration tool for Unix-like servers built on a Perl 5 web server (`miniserv.pl`) and modular sub-programs that directly read and update native OS configuration files.
- **Cockpit**: A separate Red Hat-backed Linux admin web console centered on systemd APIs and container/host workflows (not covered in this lab).
- **Virtualmin**: A Webmin-family web hosting control panel built on top of Webmin for multi-domain virtual hosts, mail, and databases (not covered in this lab).
- **Usermin**: A companion Webmin-family interface for regular non-root users to manage their own mail, passwords, and files rather than system-wide administration (not covered in this lab).

## Cost & Safety Warning

- **Zero cloud spend**: Designed for a local, isolated Ubuntu 24.04 LTS VM.
- **Do not expose port 10000 publicly**: By default, Webmin listens on TCP/UDP port `10000` on all IPv4 and IPv6 addresses. This lab hardens `/etc/webmin/miniserv.conf` to `127.0.0.1:10000` only and accesses the UI over a loopback SSH tunnel.
- **Safe defaults**: Every optional create-resource step in `cli-walkthrough.sh` defaults to `EXECUTE=0`.
- **Non-destructive cleanup**: `cleanup.sh` stops the `webmin` service without deleting the VM.

## Lab Files

- `install.sh` — Configures the official Webmin repository via `webmin-setup-repo.sh`, installs `webmin` with recommended packages, and hardens `/etc/webmin/miniserv.conf` (`bind=127.0.0.1`, `ipv6=0`, `allow=127.0.0.1`, removes UDP `listen=10000`).
- `verify.sh` — Confirms `webmin` is active, verifies `127.0.0.1:10000` is listening, fails if any wildcard `0.0.0.0:10000` or `[::]:10000` listener exists, and probes `https://127.0.0.1:10000/` for HTTP `200`.
- `cli-walkthrough.sh` — Read-only inspection of Webmin config, sockets, Netplan/interfaces, `nftables`, OpenSSH forwarding flags, and `journalctl` logs (optional resource creation gated by `EXECUTE=0`).
- `cleanup.sh` — Stops `webmin` cleanly and confirms port `10000` is closed without deleting the VM.
- `sample.env` — Non-secret example environment variables using RFC 5737 documentation addressing (`192.0.2.10`).

## Quick Start

1. Provision an isolated Ubuntu 24.04 LTS VM with SSH key authentication and copy `lab/` onto the VM.
2. Run the official install and loopback hardening script inside the VM:
   ```bash
   chmod +x install.sh verify.sh cli-walkthrough.sh cleanup.sh
   ./install.sh
   ./verify.sh
   ```
3. From your local workstation, open a loopback SSH tunnel (replace `192.0.2.10` with your isolated VM IP):
   ```bash
   ssh -N -L 127.0.0.1:10000:127.0.0.1:10000 webminlab@192.0.2.10
   ```
4. Open `https://127.0.0.1:10000/` in your browser (accept the self-signed lab TLS certificate) and sign in with your Ubuntu sudo user.
5. When finished, run `./cleanup.sh` inside the VM to stop Webmin without deleting the VM.

## Observed Baseline on Ubuntu 24.04.5 LTS

- **Webmin version**: `2.680` (Authentic Theme `26.80`, official light theme)
- **Active listener after hardening**: `tcp LISTEN 127.0.0.1:10000` (`miniserv.pl`); zero wildcard TCP/UDP listeners on port `10000`
- **Active modules toured**: Dashboard, Webmin Configuration (Ports and Addresses, IP Access Control), Webmin Users, Change Language and Theme, Network Configuration (Netplan), Linux Firewall (`nftables 1.0.9`), SSH Server (`OpenSSH_9.6`), Users and Groups, System Logs (`journalctl`), Bootup and Shutdown, Scheduled Cron Jobs, System Time, System and Server Status.
- **Un-used Modules on a standard install**: `BIND DNS Server`, `DHCP Server`, `Kea DHCP Server`, and `FirewallD` are listed under **Un-used Modules** until their respective server packages are installed.

## Official Webmin Documentation

- [Webmin Home](https://webmin.com/)
- [Documentation](https://webmin.com/docs/)
- [Download and Setup](https://webmin.com/download/)
- [Security](https://webmin.com/security/)
- [About](https://webmin.com/about/)
- [Changelog](https://webmin.com/changelog/)
- [Webmin Configuration](https://webmin.com/docs/modules/webmin-configuration/)
- [Webmin Users](https://webmin.com/docs/modules/webmin-users/)
- [Change Language and Theme](https://webmin.com/docs/modules/change-language-and-theme/)
- [Users and Groups](https://webmin.com/docs/modules/users-and-groups/)
- [Network Configuration](https://webmin.com/docs/modules/network-configuration/)
- [Linux Firewall (iptables)](https://webmin.com/docs/modules/linux-firewall/)
- [FirewallD](https://webmin.com/docs/modules/firewalld/)
- [BIND DNS Server](https://webmin.com/docs/modules/bind-dns-server/)
- [DHCP Server](https://webmin.com/docs/modules/dhcp-server/)
- [SSH Server](https://webmin.com/docs/modules/ssh-server/)
- [System and Server Status](https://webmin.com/docs/modules/system-and-server-status/)
- [Software Package Updates](https://webmin.com/docs/modules/software-package-updates/)
- [System Time](https://webmin.com/docs/modules/system-time/)
- [Scheduled Cron Jobs](https://webmin.com/docs/modules/scheduled-cron-jobs/)
- [Bootup and Shutdown](https://webmin.com/docs/modules/bootup-and-shutdown/)
- [System Logs](https://webmin.com/docs/modules/system-logs/)
- [Bandwidth Monitoring](https://webmin.com/docs/modules/bandwidth-monitoring/)
