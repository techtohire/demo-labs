# phpIPAM Web GUI Hands-On Lab (Loopback-Only Ubuntu 24.04 LTS VM)

Hands-on lab for **official phpIPAM** (`v1.9.2`), the open-source web IP address management (IPAM) application, installed inside an isolated Ubuntu 24.04 LTS virtual machine with loopback-only (`127.0.0.1`) web and database listeners.

## Official Sources

- Official website: https://phpipam.net/
- Official installation documentation: https://phpipam.net/documents/installation/
- Official GitHub repository: https://github.com/phpipam/phpipam

## What phpIPAM Is

phpIPAM is an open-source, PHP- and MariaDB/MySQL-backed web IPAM platform used by network technicians to replace ad-hoc spreadsheets with a structured inventory of sections, subnets, host IP assignments, VLANs, VRFs, utilization charts, and global search. Compared to full DCIM platforms like NetBox, phpIPAM is lighter and focused squarely on IP address space, VLANs, and routing domains rather than rack elevations and cabling.

## Resolved Lab Versions (Observed)

| Component | Observed Version |
|---|---|
| OS | Ubuntu 24.04.5 LTS (`6.8.0-147-generic`) |
| phpIPAM | `v1.9.2` (official GitHub release, published `2026-11-29T15:03:28Z`) |
| PHP | `PHP 8.3.6` |
| Apache | `Apache/2.4.58 (Ubuntu)` |
| MariaDB | `10.11.14-MariaDB` |

## Safety & Isolation Controls

- **Isolated VM:** Run inside a dedicated Ubuntu 24.04 LTS VM (for example `phpipam-gui-demo-vm`), not on your host OS.
- **Loopback-only listeners:** Apache2 binds only to `127.0.0.1:80` (`/etc/apache2/ports.conf` + `<VirtualHost 127.0.0.1:80>` with `Require local`) and MariaDB binds only to `127.0.0.1:3306` (`/etc/mysql/mariadb.conf.d/99-loopback-only.cnf`). Nothing listens on `0.0.0.0` or `[::]`.
- **Safe lab ranges only:** Uses RFC 5737 documentation prefixes (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) and `.lab.internal` hostnames.
- **No active network scanning:** Ping checks, host discovery, and scan cron jobs remain disabled (`Last access: Never`). Never enable scanning against a production or home LAN.
- **Local secrets hygiene:** `install.sh` generates random lab-only credentials into `~/.phpipam-lab-secrets` with mode `600` (`umask 077`). `.gitignore` excludes all secret files, `config.php`, SSH keys, and VM images.

## Files in This Lab

- `install.sh` — Installs Apache2, MariaDB, PHP 8.3 extensions, Git, Composer, and official phpIPAM (`v1.9.2`) configured strictly on `127.0.0.1`.
- `verify.sh` — Verifies loopback-only sockets (`127.0.0.1:80` and `127.0.0.1:3306`), official GitHub origin, HTTP loopback response, disabled scanning cron jobs, and resolved versions.
- `cleanup.sh` — Stops `apache2` and `mariadb` cleanly inside the VM and confirms ports 80 and 3306 are closed without deleting the VM or its VHDX.
- `config.php.sample` — Redacted phpIPAM configuration reference (no real passwords).
- `.gitignore` — Excludes local secret files, `config.php`, keys, and VM disk artifacts.

## Quick Start Inside Your Isolated Ubuntu 24.04 LTS VM

```bash
chmod +x install.sh verify.sh cleanup.sh
bash ./install.sh
bash ./verify.sh
```

Expected verification summary:

```text
[PASS] Apache2 listens on 127.0.0.1:80
[PASS] Apache2 does NOT listen on 0.0.0.0:80 or [::]:80
[PASS] MariaDB listens on 127.0.0.1:3306
[PASS] MariaDB does NOT listen on 0.0.0.0:3306 or [::]:3306
[PASS] Official phpIPAM GitHub remote configured
[PASS] HTTP loopback endpoint responds (200/302)
[PASS] No phpIPAM network-scanning cron jobs enabled
Summary: 7 passed, 0 failed.
```

## Web GUI Walkthrough (Inside the VM at `http://127.0.0.1/`)

1. Open `http://127.0.0.1/` in a browser inside the VM.
2. Complete the official phpIPAM installation wizard:
   - Choose **New phpipam installation** and **Automatic database installation**.
   - Enter the `phpipam` database user and generated password from `~/.phpipam-lab-secrets`.
   - Expand **Show advanced options** and uncheck **Create new database** and **Set permissions to tables** (least-privilege user already has grants on `phpipam`).
   - Set the Admin password from `~/.phpipam-lab-secrets`, title `phpIPAM Lab (RFC 5737)`, and site URL `http://127.0.0.1/`.
3. Log in as `Admin`, open **Administration -> phpIPAM settings**, set **Default theme** to `white` (light appearance), enable the **VRF** module, and save.
4. Open **Administration -> Scan agents** and verify `localhost` shows `Last access: Never` (scanning disabled).
5. Create Section `Lab-RFC5737` (`RFC 5737 Documentation Ranges Lab`).
6. Create VLANs `100` (`LAB-EDGE`) and `200` (`LAB-SERVERS`), and VRF `LAB-CORE` (RD `65000:100`).
7. Add RFC 5737 subnets inside `Lab-RFC5737` (with host checks and discovery left OFF):
   - `192.0.2.0/24` (`TEST-NET-1 Edge Transit`, VLAN `100`, VRF `LAB-CORE`)
   - `198.51.100.0/24` (`TEST-NET-2 Lab Servers`, VLAN `200`, VRF `LAB-CORE`)
   - `203.0.113.0/24` (`TEST-NET-3 Management Lab`, VRF `LAB-CORE`)
8. Assign sample addresses (`192.0.2.1`, `192.0.2.2`, `192.0.2.10` and `198.51.100.1`, `198.51.100.10`, `198.51.100.20`), inspect the Subnet Usage pie chart and Visual subnet display grid, and test global search for `192.0.2.2` and `web-01`.

## Real Issues Observed & Fixed

1. **Git `dubious ownership` on `/var/www/phpipam`:** Because Apache owns `/var/www/phpipam` as `www-data`, running `git -C /var/www/phpipam` as a non-root user failed until `safe.directory` was configured. `verify.sh` now passes `-c safe.directory=/var/www/phpipam`.
2. **Legacy tag sorting (`v1.19.008` vs `v1.9.2`):** `git ls-remote --sort=-v:refname` sorted a 2015 zero-padded tag (`v1.19.008`) ahead of `v1.9.2` because `19 > 9`. `install.sh` now resolves the current official release tag via `https://api.github.com/repos/phpipam/phpipam/releases/latest` (with `v1.9.2` fallback) and sets Apache's `DocumentRoot` to `/var/www/phpipam/public`.

## Cleanup

Stop the services inside the VM:

```bash
bash ./cleanup.sh
```

Then stop the VM cleanly from your hypervisor without deleting the VM or its virtual disk so you can resume the lab later.

## Upstream source (vendored copy)

The software used in this demo is open source. A snapshot of its public repository (a shallow clone with the `.git` folder removed) is copied into this folder so the demo is reproducible. These are the project's own files under its own license; see each project for the current version.

| Project | Source | Commit | Copy |
|---|---|---|---|
| phpipam/phpipam | https://github.com/phpipam/phpipam | `967178c4e4a50b7cc82f838d5d320e65b3a06f70` | [`upstream/phpipam/`](upstream/phpipam/) |

Files over 50 MB skipped for `phpipam`: none.
