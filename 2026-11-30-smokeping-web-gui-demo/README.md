# SmokePing Web GUI Hands-On Lab (Isolated Ubuntu 24.04 LTS VM)

This lab installs the official **SmokePing** latency-logging and graphing system from official Ubuntu 24.04 LTS packages inside an isolated Hyper-V Generation 2 Ubuntu 24.04 LTS virtual machine, binds the Apache web interface strictly to loopback (`127.0.0.1:80`), probes only safe local and RFC 5737 documentation targets inside isolated Linux network namespaces, and lets you inspect live latency, jitter ("smoke"), and packet-loss graphs in the official `smokeping_cgi` web UI.

> **Safety Notice:** Run this lab only inside an isolated virtual machine. Never expose `smokeping.cgi` on `0.0.0.0` or a production interface, and never probe public internet hosts or a production LAN without explicit authorization. All probe targets in this lab stay strictly inside the VM (`127.0.0.1` and RFC 5737 documentation prefixes `192.0.2.0/24`, `198.51.100.0/24`, and `203.0.113.0/24`).

## Official Sources

- SmokePing Official Project: https://www.smokeping.org/ (https://oss.oetiker.ch/smokeping/)
- Official SmokePing Installation Guide (`smokeping_install`): https://oss.oetiker.ch/smokeping/doc/smokeping_install.en.html
- Official `smokeping_cgi` Documentation: https://oss.oetiker.ch/smokeping/doc/smokeping_cgi.en.html
- Ubuntu 24.04 LTS (`noble`) `smokeping` Package: https://packages.ubuntu.com/noble/smokeping
- Ubuntu 24.04 LTS (`noble`) `rrdtool` Package: https://packages.ubuntu.com/noble/rrdtool
- Ubuntu 24.04 LTS (`noble`) `fping` Package: https://packages.ubuntu.com/noble/fping
- Ubuntu 24.04 LTS (`noble`) `apache2` Package: https://packages.ubuntu.com/noble/apache2

SmokePing is free open-source software packaged directly in Ubuntu's `universe` repository.

## Observed Package Versions (Ubuntu 24.04.5 LTS)

| Package | Version | Role |
|---|---|---|
| `smokeping` | `2.8.2+ds-1` | Probe scheduler, RRD writer, and `smokeping_cgi` web interface |
| `rrdtool` | `1.7.2-4.1ubuntu3` | Round-robin database storage and latency/loss graph rendering |
| `fping` | `5.1-1` | High-speed ICMP echo probe used by SmokePing's `FPing` probe |
| `apache2` | `2.4.58-1ubuntu8.20` | HTTP server bound strictly to `127.0.0.1:80` |
| `libapache2-mod-fcgid` | `1:2.3.9-4` | FastCGI module for Apache |

## Architecture & Security Design

1. **Wrapper CGI / FastCGI Safety:** Official SmokePing documentation warns that passing `ARGV` directly from a web server is a security vulnerability and recommends the wrapper or FastCGI setup. Ubuntu's official `smokeping` package ships `/usr/lib/cgi-bin/smokeping.cgi` as a wrapper (`exec /usr/share/smokeping/smokeping.cgi /etc/smokeping/config`).
2. **Loopback-Only Web Bind:** `/etc/apache2/ports.conf` is restricted to `Listen 127.0.0.1:80`, `/etc/apache2/sites-available/000-default.conf` uses `<VirtualHost 127.0.0.1:80>`, and `/etc/apache2/conf-available/smokeping.conf` enforces `Require local`. Open the UI only from inside the VM at `http://127.0.0.1/smokeping/smokeping.cgi`.
3. **Isolated Safe Probe Targets:**
   - `127.0.0.1` — Local loopback baseline (sub-millisecond, 0% loss).
   - `192.0.2.1` (`TEST-NET-1`, RFC 5737) — Clean local `veth` pair in namespace `ns_clean` (sub-millisecond, 0% loss).
   - `198.51.100.1` (`TEST-NET-2`, RFC 5737) — Local `veth` pair in namespace `ns_jitter` with `tc netem delay 22ms 6ms distribution normal` (visible latency + jitter "smoke" band, 0% loss).
   - `203.0.113.1` (`TEST-NET-3`, RFC 5737) — Local `veth` pair in namespace `ns_loss` with `tc netem delay 45ms 12ms loss 15%` (elevated latency, wide jitter band, and colored packet-loss indicators).
4. **Polling Cadence:** Ubuntu's default `/etc/smokeping/config.d/Database` uses `step = 300` (5-minute intervals) with `pings = 20`. For faster lab visibility, `install.sh` sets `step = 60` and `pings = 20` so the first graphs populate within 2 to 3 minutes.

## Files in This Lab

- `install.sh` — Installs official Ubuntu packages, creates isolated RFC 5737 network namespaces, binds Apache to `127.0.0.1:80`, applies the safe SmokePing config, and starts the services.
- `verify.sh` — Verifies official packages, active services, loopback-only listener (`127.0.0.1:80`), HTTP `200` from `smokeping.cgi`, `fping` reachability to all four safe targets, and RRD files.
- `cleanup.sh` — Stops `smokeping` and `apache2`, removes the temporary RFC 5737 network namespaces, and confirms port 80 is closed (without deleting the VM or its VHDX).
- `smokeping-targets.sample.conf` — Sample official-style SmokePing `Targets` configuration using only loopback and RFC 5737 targets.
- `.gitignore` — Prevents committing `vm/`, `.vhdx`, `.iso`, SSH keys, secrets, or `.env` files.

## Quick Start (Inside Isolated Ubuntu 24.04 LTS VM)

```bash
chmod +x install.sh verify.sh cleanup.sh
./install.sh
./verify.sh
```

Wait 2 to 3 minutes for the first RRDtool data points to populate, then open the web UI **inside the VM**:

```text
http://127.0.0.1/smokeping/smokeping.cgi
```

## Cleanup

Inside the VM:

```bash
./cleanup.sh
```

On the Hyper-V host (stop the VM cleanly without deleting the VM or its VHDX):

```powershell
Stop-VM -Name smokeping-gui-demo-vm
```
