# NetAlertX Web GUI Hands-On Lab (Isolated Ubuntu 24.04 LTS VM)

This lab deploys the official **NetAlertX** container (`ghcr.io/netalertx/netalertx:latest`, version `v26.11.1`, digest `sha256:8d72d553b799...`) inside an isolated Ubuntu 24.04 LTS virtual machine with:

- **Loopback-only Web UI:** `LISTEN_ADDR=127.0.0.1` on port `20211`, accessed over an encrypted SSH loopback tunnel, plus an `nftables` host guard dropping TCP `20211` and `20212` on every interface except `lo`.
- **Lab-only ARP scan scope:** A Linux bridge (`br-lab`, `10.77.0.1/24`) with simulated lab devices in Linux network namespaces (`ns-printer` `10.77.0.10`, `ns-camera` `10.77.0.11`, `ns-laptop` `10.77.0.12`, and a later rogue device `ns-rogue` `10.77.0.99`). `SCAN_SUBNETS` is restricted strictly to `10.77.0.0/24 --interface=br-lab`.
- **No external probes or alerts:** `INTRNT_RUN` is disabled so no public IP is queried, and notifications are inspected in-app only without sending external alerts.
- **Password-protected Web UI:** Login password enabled with a mode-600 lab-only secret in `.secrets/ui_password` (excluded by `.gitignore`).

## Safety & Cost Note

Run NetAlertX only on networks you own or are explicitly authorized to scan. Keep the Web UI off untrusted interfaces, use password protection, and never expose port `20211` or `20212` directly to the internet. Running this lab locally in an isolated VM incurs zero cloud costs.

## Lab Files

| File | Purpose |
| --- | --- |
| `install.sh` | Installs Docker + Compose v2, applies host `sysctl` ARP flux mitigation, creates `br-lab` + 3 device namespaces, applies the `nftables` loopback guard, and starts NetAlertX. |
| `docker-compose.sample.yml` | Redacted sample based on the official Baseline Docker Compose with `LISTEN_ADDR=127.0.0.1` and `SCAN_SUBNETS` limited to `br-lab`. |
| `verify.sh` | Confirms the official container image, `127.0.0.1:20211` loopback listener, `nftables` guard, `SCAN_SUBNETS` scope, and active `br-lab` namespaces. |
| `cleanup.sh` | Stops the NetAlertX container and removes the lab namespaces, `br-lab` bridge, and `nftables` table without deleting the VM. |
| `.gitignore` | Excludes `.secrets/`, `.env`, VM disks (`*.vhdx`, `*.vmdk`, `*.iso`), and runtime data. |

## Quick Start (Inside the Isolated Ubuntu 24.04 LTS VM)

```bash
chmod +x install.sh verify.sh cleanup.sh
./install.sh
./verify.sh
```

Open an encrypted SSH loopback tunnel from your workstation to access the Web UI safely:

```bash
ssh -N -L 127.0.0.1:20211:127.0.0.1:20211 labadmin@<vm-ip>
```

Then browse to `http://127.0.0.1:20211/`.

## Known Issue & Documented Fix (Host Networking `sysctls`)

On Ubuntu 24.04 with Docker 29 / `runc`, leaving the `sysctls:` block inside `docker-compose.yml` with `network_mode: host` returns:

```text
OCI runtime create failed: runc create failed: sysctl "net.ipv4.conf.all.arp_announce" not allowed in host network namespace
```

Per the official NetAlertX Docker Compose guide, remove the `sysctls:` block from `docker-compose.yml` and apply the two settings directly on the host OS:

```bash
sudo sysctl -w net.ipv4.conf.all.arp_ignore=1 net.ipv4.conf.all.arp_announce=2
```

## Cleanup

Run `./cleanup.sh` inside the VM to stop NetAlertX and remove the lab namespaces and `br-lab` bridge, then stop the VM from your hypervisor without deleting it.

## Official NetAlertX Documentation

- https://netalertx.com
- https://docs.netalertx.com/
- https://github.com/netalertx/NetAlertX
- https://docs.netalertx.com/DOCKER_INSTALLATION/
- https://docs.netalertx.com/DOCKER_COMPOSE/
- https://docs.netalertx.com/INITIAL_SETUP/
- https://docs.netalertx.com/SUBNETS/
- https://docs.netalertx.com/PLUGINS/
- https://docs.netalertx.com/DEVICE_MANAGEMENT/
- https://docs.netalertx.com/DEVICES_BULK_EDITING/
- https://docs.netalertx.com/NETWORK_TREE/
- https://docs.netalertx.com/NOTIFICATIONS/
- https://docs.netalertx.com/WORKFLOWS/
- https://docs.netalertx.com/NAME_RESOLUTION/
- https://docs.netalertx.com/SECURITY/
- https://docs.netalertx.com/SESSION_INFO/
- https://docs.netalertx.com/SETTINGS_SYSTEM/
- https://docs.netalertx.com/WEB_UI_PORT_DEBUG/
- https://docs.netalertx.com/BACKUPS/
- https://hub.docker.com/r/jokobsk/netalertx

## Upstream source (vendored copy)

The software used in this demo is open source. A snapshot of its public repository (a shallow clone with the `.git` folder removed) is copied into this folder so the demo is reproducible. These are the project's own files under its own license; see each project for the current version.

| Project | Source | Commit | Copy |
|---|---|---|---|
| netalertx/NetAlertX | https://github.com/netalertx/NetAlertX | `55f5d59e5ef6704230c0956b790594f1bbbfe535` | [`upstream/NetAlertX/`](upstream/NetAlertX/) |

Files over 50 MB skipped for `NetAlertX`: none.
