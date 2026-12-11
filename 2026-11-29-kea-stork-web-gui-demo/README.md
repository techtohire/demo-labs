# ISC Stork Web GUI Hands-On Lab (with ISC Kea DHCPv4)

Hands-on isolated lab demonstrating the official **ISC Stork 2.6.0** web console monitoring **ISC Kea 3.0.5 DHCPv4** on Ubuntu 24.04.5 LTS inside a Hyper-V Generation 2 VM (`kea-stork-gui-demo-vm`).

## Official Architecture & Resolved Versions

| Component | Package / Source | Verified Version | Listen Address |
| --- | --- | --- | --- |
| OS | Ubuntu 24.04.5 LTS | `6.8.0-147-generic` | Isolated Hyper-V Gen 2 VM |
| Stork Server | `isc-stork-server` (`isc/stork` Cloudsmith) | `2.6.0.261009212753` | `127.0.0.1:8080` (loopback only) |
| Stork Agent | `isc-stork-agent` (`isc/stork` Cloudsmith) | `2.6.0.261009212745` | `127.0.0.1:8081` (gRPC + mTLS) |
| Kea DHCPv4 | `isc-kea-dhcp4` (`isc/kea-3-0` Cloudsmith) | `3.0.5-isc20261026134027` | `192.0.2.1:67`, `198.51.100.1:67` (`veth-srv` only) |
| Kea Control Agent | `isc-kea-ctrl-agent` (`isc/kea-3-0` Cloudsmith) | `3.0.5-isc20261026134027` | `127.0.0.1:8000` (loopback only) |
| Kea Hooks | `isc-kea-hooks` (`isc/kea-3-0` Cloudsmith) | `3.0.5-isc20261026134027` | `libdhcp_stat_cmds.so`, `libdhcp_lease_cmds.so` |
| Database | `postgresql` (Ubuntu 24.04 repo) | `16+257build1.1` | `127.0.0.1:5432` / `[::1]:5432` |

## Safety & Isolation Rules

- **Loopback-only web UI:** `STORK_REST_HOST=127.0.0.1` and `STORK_REST_PORT=8080`. Do not bind Stork to `0.0.0.0` over plain HTTP; official ISC docs recommend HTTPS/TLS whenever Stork is reachable beyond a trusted loopback interface.
- **Isolated DHCP traffic:** Kea DHCPv4 binds strictly to `veth-srv` (`192.0.2.0/24` and `198.51.100.0/24`, RFC 5737 documentation space) paired with a private Linux network namespace `labclient`. DHCP port 67 is never bound to `eth0` or exposed to the Windows host or LAN.
- **Secrets hygiene:** `/etc/stork/server.env` is generated locally with `chmod 600` owned by `stork-server` and is excluded by `.gitignore`. Never commit passwords, `.env` files, or agent tokens. Change the default Stork `admin` password on first login (Stork 2.6.0 enforces this automatically).

## Quick Start (Inside Isolated Ubuntu 24.04 VM)

```bash
chmod +x install.sh verify.sh cleanup.sh
./install.sh
./verify.sh
```

Then open `http://127.0.0.1:8080` in a browser inside the VM:
1. Sign in with the initial `admin` account and immediately complete Stork's mandatory password change dialog.
2. Navigate to **Services -> Machines -> Unauthorized** and authorize the registered `127.0.0.1:8081` agent.
3. Explore **DHCP Dashboard**, **Services -> Machines**, **Services -> Daemons**, **DHCP -> Subnets**, **DHCP -> Host Reservations**, **DHCP -> Lease Search**, and **Configuration Review Reports**.

## Observed Results

- **Subnets discovered:** `192.0.2.0/24` (Kea Subnet ID `10`, 102 total addresses, 4 assigned, `3.9%` used) and `198.51.100.0/24` (Kea Subnet ID `20`, 51 total addresses, 0 assigned, `0%` used).
- **Active test leases:** `192.0.2.100`, `192.0.2.101`, `192.0.2.102`, `192.0.2.104` (searchable by IP or MAC in **DHCP -> Lease Search**).
- **Static reservations:** `sw-access-01.lab.internal` (`192.0.2.10`), `ap-floor1-01.lab.internal` (`192.0.2.20`), and `fw-edge-01.lab.internal` (`198.51.100.10`).
- **Configuration Review Reports:** 13 automated checks ran; 1 real recommendation surfaced (`out_of_pool_reservation` for both subnets).
- **HA Status:** Honestly reported as `not configured` (single-node lab).

## Cleanup & Stop VM

Inside the VM:
```bash
./cleanup.sh
```

On the Windows Hyper-V host (PowerShell):
```powershell
Stop-VM -Name "kea-stork-gui-demo-vm"
Get-VM -Name "kea-stork-gui-demo-vm" | Select-Object Name, State, Generation
```

## Official Sources

- ISC Stork product page: https://www.isc.org/stork/
- ISC Stork Administrator Reference Manual (Overview): https://stork.readthedocs.io/en/stable/overview.html
- ISC Stork Installation & Security: https://stork.readthedocs.io/en/stable/install.html
- ISC Kea 3.0 Administrator Reference Manual: https://kea.readthedocs.io/en/kea-3.0.0/
- Official ISC Cloudsmith APT repositories: https://dl.cloudsmith.io/public/isc/stork/ and https://dl.cloudsmith.io/public/isc/kea-3-0/
