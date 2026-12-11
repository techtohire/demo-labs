# Cockpit Web GUI Hands-On Lab (Ubuntu 24.04 LTS, Loopback-Only Listener)

This lab installs the official **Cockpit** Linux web console from Ubuntu 24.04 LTS packages inside an isolated Hyper-V Generation 2 Ubuntu 24.04 LTS VM, overrides `cockpit.socket` with the official systemd drop-in so it listens **only on `127.0.0.1:9090`**, verifies the loopback-only binding and TLS response, and provides a safe cleanup script to stop Cockpit without deleting the VM.

> **Security notice:** By default, `cockpit.socket` listens on TCP port `9090` on all addresses (`*:9090`). Do **not** expose Cockpit directly on a public or bridged network interface in this lab. Keep it bound to `127.0.0.1:9090` inside an isolated VM and access it locally (or over an authenticated SSH local port forward).

## Official Sources

- Cockpit Project: https://cockpit-project.org/
- Cockpit Guide — TCP Port and Address (`listen.conf`): https://docs.cockpit-project.org/cockpit-guide/latest/guide/listen.html
- Cockpit Manual Pages (`cockpit(1)`, `cockpit-ws(8)`, `cockpit.conf(5)`): https://cockpit-project.org/guide/latest/man.html
- Ubuntu 24.04 LTS (`noble`) `cockpit` package: https://packages.ubuntu.com/noble/cockpit
- Ubuntu 24.04 LTS (`noble`) `cockpit-networkmanager` package: https://packages.ubuntu.com/noble/cockpit-networkmanager

## Lab Files

| File | Purpose |
| --- | --- |
| `listen.conf` | Official systemd drop-in for `/etc/systemd/system/cockpit.socket.d/listen.conf` |
| `install.sh` | Installs official Ubuntu `cockpit` packages, deploys `listen.conf`, reloads systemd, and restarts `cockpit.socket` |
| `verify.sh` | Confirms official packages are installed, `ss -tlnp` shows only `127.0.0.1:9090`, and local HTTPS returns HTTP 200 |
| `cleanup.sh` | Stops `cockpit.socket` and `cockpit.service` cleanly without deleting the VM |
| `.gitignore` | Prevents committing `vm/`, `.vhdx`, `.iso`, SSH keys, credentials, or `.env` files |

## Prerequisites

- An isolated Ubuntu 24.04 LTS VM (for example, a Hyper-V Generation 2 VM attached to Hyper-V `Default Switch`, 2 vCPU, 2 GiB RAM, 20 GiB disk).
- A local Linux user account with `sudo` privileges and a local password (Cockpit authenticates via PAM using standard system credentials).

## Quick Start (Inside the Ubuntu 24.04 VM)

```bash
chmod +x install.sh verify.sh cleanup.sh
./install.sh
./verify.sh
```

### What `listen.conf` Does

```ini
[Socket]
ListenStream=
ListenStream=127.0.0.1:9090
FreeBind=yes
```

1. The empty `ListenStream=` line is required by systemd to reset and clear the default `ListenStream=9090` inherited from `/usr/lib/systemd/system/cockpit.socket`.
2. `ListenStream=127.0.0.1:9090` binds Cockpit strictly to the IPv4 loopback address on TCP port `9090`.
3. `FreeBind=yes` follows the official Cockpit guide recommendation when binding to a specific IP address.

Apply changes with:

```bash
sudo systemctl daemon-reload
sudo systemctl restart cockpit.socket
```

## Observed Results (Ubuntu 24.04.5 LTS, Kernel 6.8.0-147-generic)

- **Official Ubuntu packages installed:**
  - `cockpit` `314-1`
  - `cockpit-ws` `314-1`
  - `cockpit-bridge` `314-1`
  - `cockpit-system` `314-1`
  - `cockpit-networkmanager` `314-1`
  - `cockpit-storaged` `314-1`
  - `cockpit-packagekit` `314-1`
  - `network-manager` `1.46.0-1ubuntu2.9`

- **Before `listen.conf` (`sudo ss -tlnp | grep 9090`):**
  ```text
  LISTEN 0      4096               *:9090            *:*    users:(("systemd",pid=1,fd=73))
  ```

- **After `listen.conf` (`sudo ss -tlnp | grep 9090`):**
  ```text
  LISTEN 0      4096       127.0.0.1:9090      0.0.0.0:*    users:(("systemd",pid=1,fd=67))
  ```

- **TLS behavior:**
  - `cockpit-tls` serves HTTPS on `https://127.0.0.1:9090` with a self-signed certificate generated for the host (`CN = cockpit-demo`).
  - A browser certificate warning (`NET::ERR_CERT_AUTHORITY_INVALID`) on the first visit is expected for the default self-signed certificate; do not disable TLS.

- **Optional NetworkManager test interface (RFC 5737):**
  On Ubuntu 24.04 cloud images, `eth0` is managed by `systemd-networkd` by default. To inspect a NetworkManager-managed interface inside Cockpit's Networking page without modifying `eth0`, you can create a local dummy interface using an RFC 5737 documentation address:
  ```bash
  sudo ip link add lab0 type dummy
  sudo nmcli dev set lab0 managed yes
  sudo nmcli con add type dummy ifname lab0 con-name lab-mgmt ipv4.method manual ipv4.addresses 198.51.100.10/24 ipv6.method disabled
  sudo nmcli con up lab-mgmt
  ```

## Accessing Cockpit Locally

- Inside the VM (or over an SSH local port forward `ssh -L 127.0.0.1:9090:127.0.0.1:9090 <user>@<vm-ip>`):
  - Open `https://127.0.0.1:9090`
  - Review and accept the expected self-signed TLS warning in your lab browser
  - Sign in with your local Ubuntu user account credentials

## Cleanup

Inside the VM:

```bash
./cleanup.sh
```

On the Hyper-V host (stop the VM cleanly; do not delete the VM or VHDX if you plan to reuse it):

```powershell
Stop-VM -Name 'cockpit-gui-demo-vm'
```
