# Cacti Web GUI Hands-On Lab (Loopback-Only Ubuntu 24.04 VM)

Build and walk through **official Cacti 1.2.31** — the open-source RRDtool-based network graphing and SNMP monitoring web application — inside an isolated Ubuntu 24.04 LTS virtual machine with **strict loopback-only listeners** (`127.0.0.1` only).

## Official Sources

- Cacti Project Home: https://www.cacti.net/
- Installing Cacti 1.2 on Ubuntu / Debian with Apache: https://docs.cacti.net/Installing-Under-Ubuntu-Debian.md
- General Installing Instructions: https://docs.cacti.net/General-Installing-Instructions.md

## Safety & Isolation Architecture

- **Isolated VM:** Runs inside a dedicated Ubuntu 24.04 LTS Hyper-V Gen 2 VM (`cacti-gui-demo-vm`), not WSL2 and not Docker Desktop.
- **Loopback-Only Web UI:** Apache listens strictly on `127.0.0.1:80` (`http://127.0.0.1/cacti/`). Never bound to `0.0.0.0`.
- **Loopback-Only Database:** MariaDB listens strictly on `127.0.0.1:3306`.
- **Loopback-Only SNMP:** `snmpd` listens strictly on `127.0.0.1:161` and only serves read-only SNMPv2c queries from `127.0.0.1`. No LAN devices or host machines are polled.
- **Secret Hygiene:** Generated lab-only passwords and the loopback SNMP community string are written to `/root/.cacti-lab.secret` (`chmod 600`) and excluded by `.gitignore`. No real credentials appear in this repository.

## Files in This Lab

- `install.sh` — Installs official Ubuntu 24.04 packages (`apache2`, `libapache2-mod-php`, `mariadb-server`, `rrdtool`, `snmp`, `snmpd`, `git`, `cron`, and required PHP 8.3 extensions), clones official Cacti `release/1.2.31`, configures PHP and MariaDB per Cacti 1.2 requirements, locks Apache and `snmpd` to `127.0.0.1`, imports the timezone tables and `cacti.sql` schema, and schedules the 5-minute poller cron job.
- `verify.sh` — Confirms the installed Cacti version, official package versions, active services, loopback-only TCP/UDP listeners (`127.0.0.1:80`, `127.0.0.1:3306`, `127.0.0.1:161`), HTTP response at `http://127.0.0.1/cacti/`, loopback `snmpget`, and generated `.rrd` files.
- `cleanup.sh` — Stops `apache2`, `snmpd`, and `mariadb` cleanly without deleting lab data or the VM.
- `config.sample.php` — Redacted sample `include/config.php`.
- `snmpd.sample.conf` — Redacted sample loopback-only `/etc/snmp/snmpd.conf`.
- `apache-loopback.sample.conf` — Sample loopback-only Apache configuration.
- `.gitignore` — Excludes secrets, keys, state files, VM images, and runtime logs.

## Quick Start (Inside the Isolated Ubuntu 24.04 VM)

```bash
# 1. Install official Cacti 1.2.31 with loopback-only Apache and snmpd
sudo bash install.sh

# 2. Verify loopback-only listeners and local SNMP
sudo bash verify.sh

# 3. Open Cacti inside the VM browser at:
#    http://127.0.0.1/cacti/
#    Complete the first-run password change and web installer wizard.

# 4. Add a safe loopback SNMP device (127.0.0.1), create graphs, and run a poll:
sudo -u www-data /usr/bin/php /var/www/html/cacti/poller.php --force

# 5. Stop services cleanly when finished (does not delete data or the VM):
sudo bash cleanup.sh
```

On the Windows host, stop the VM cleanly without deleting it or its VHDX:

```powershell
Stop-VM -Name cacti-gui-demo-vm
```

## Observed Lab Results

- **OS:** Ubuntu 24.04 LTS (`Linux cacti-lab 6.8.0-147-generic x86_64`)
- **Resolved Cacti Version:** `1.2.31` (`release/1.2.31`, commit `1e8eaca` from `https://github.com/Cacti/cacti.git`)
- **Official Ubuntu Packages:**
  - `apache2` `2.4.58-1ubuntu8.20`
  - `mariadb-server` `1:10.11.14-0ubuntu0.24.04.1`
  - `php-cli` `2:8.3+93ubuntu2` (PHP 8.3)
  - `rrdtool` `1.7.2-4.1ubuntu3`
  - `snmp` / `snmpd` `5.9.4+dfsg-1.1ubuntu3.3`
- **Verified Loopback Listeners (`ss -tulnp`):**
  - `tcp LISTEN 127.0.0.1:80` (`apache2`)
  - `tcp LISTEN 127.0.0.1:3306` (`mariadbd`)
  - `udp UNCONN 127.0.0.1:161` (`snmpd`)
- **Monitored Loopback Host:** `Local Loopback Lab VM` (`127.0.0.1`, SNMPv2c, `Net-SNMP Device` template)
- **Poller & Graphs:** 3 completed `cmd.php` poller runs processing **20 Data Sources** across **19 RRD files**, rendering **12 live graphs** (including Load Average, Memory Usage, Polling Time, Uptime, Processes, Logged in Users, and loopback interface `lo` counters) in both Tree Mode and Preview Mode.
- **Note on Ubuntu 24.04 SNMP MIBs:** Ubuntu 24.04 does not ship non-free MIB text files by default, so `verify.sh` queries numeric OID `.1.3.6.1.2.1.1.1.0` (`sysDescr.0`) directly without needing third-party MIB downloads.

## Upstream source (vendored copy)

The software used in this demo is open source. A snapshot of its public repository (a shallow clone with the `.git` folder removed) is copied into this folder so the demo is reproducible. These are the project's own files under its own license; see each project for the current version.

| Project | Source | Commit | Copy |
|---|---|---|---|
| Cacti/cacti | https://github.com/Cacti/cacti | `7905036b489f21906114091519c5066903ab9cab` | [`upstream/cacti/`](upstream/cacti/) |

Files over 50 MB skipped for `cacti`: none.
