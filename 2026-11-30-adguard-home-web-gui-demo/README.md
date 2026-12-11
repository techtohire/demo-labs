# AdGuard Home Web GUI Hands-On Lab (Loopback-Only Ubuntu 24.04 VM)

Hands-on lab for installing official **AdGuard Home `v1.0.0`** inside an isolated Ubuntu 24.04 LTS virtual machine, locking both the Web UI (`127.0.0.1:8080`) and DNS server (`127.0.0.1:53`) strictly to loopback, and testing the Dashboard, Query Log, official DNS Blocklists, DNS Rewrites, Custom Rules, and Settings views using safe example and documentation domains only.

## Official Sources

- Official Project Repository: https://github.com/AdguardTeam/AdGuardHome
- Official Getting Started Wiki: https://github.com/AdguardTeam/AdGuardHome/wiki/Getting-Started
- Official Release Verified: `v1.0.0` (`AdGuardHome_linux_amd64.tar.gz` + `checksums.txt`)

## Lab Safety & Isolation Design

- **Isolated VM**: Ubuntu 24.04.5 LTS (Hyper-V Generation 2, 2 vCPU, 4 GB RAM, `Default Switch` internal NAT).
- **Loopback-Only Listeners**: After the first-run wizard, AdGuard Home listens **only** on:
  - Web UI: `http://127.0.0.1:8080` (TCP)
  - DNS Server: `127.0.0.1:53` (UDP & TCP)
- **Zero LAN/Host Exposure**: No `0.0.0.0` listeners, no bridged interface, and neither the Windows host nor LAN clients are pointed at this VM.
- **Coexistence with `systemd-resolved`**: Ubuntu's `systemd-resolved` remains untouched on `127.0.0.53:53` and `127.0.0.54:53`; binding AdGuard Home explicitly to `127.0.0.1:53` avoids any port conflict.
- **Safe Test Data Only**: Uses RFC 2606 example domains (`example.com`, `example.org`, `example.net`, `blocked-demo.example`), IANA documentation domains (`iana.org`, `rfc-editor.org`), and RFC 5737 documentation IP (`198.51.100.10` for `app.lab.internal`).
- **Secret Hygiene**: The lab admin password is generated into `~/.adguard-lab-secret` (`chmod 600`) and excluded by `.gitignore`. `AdGuardHome.sample.yaml` has its bcrypt password hash redacted (`REDACTED_BCRYPT_HASH`).

## Files in This Lab

- `install.sh` — Downloads official AdGuard Home `v1.0.0`, verifies SHA-256 checksum, extracts to `/opt/AdGuardHome`, generates a mode-600 lab secret, and installs the systemd service.
- `verify.sh` — Confirms the official `v1.0.0` binary, service status, strictly loopback-only `ss -tulnp` bindings (fails if any non-`127.0.0.1` listener is found), and live `dig @127.0.0.1` resolution/rewrite/block behavior.
- `cleanup.sh` — Stops the `AdGuardHome` service cleanly and verifies ports `8080` and `127.0.0.1:53` are closed without deleting the VM or its virtual disk.
- `AdGuardHome.sample.yaml` — Redacted sample configuration exported from the lab (no passwords or hashes).
- `.gitignore` — Excludes secrets, private keys, live config, VM images, and temporary files.

## Quick Start

1. Inside your isolated Ubuntu 24.04 LTS VM:
   ```bash
   chmod +x install.sh verify.sh cleanup.sh
   ./install.sh
   ```
2. Open `http://127.0.0.1:3000` in a browser **inside the VM** and complete the 5-step First-Run Wizard:
   - **Step 2 (Credentials)**: Set username `labadmin` and paste the password from `~/.adguard-lab-secret`.
   - **Step 3 (Web UI)**: Select `lo – 127.0.0.1` and set Port to **`8080`**.
     - *Observed v1.0.0 note*: Attempting to keep port `3000` triggers a real pre-flight error (`control/install/configure | checking address 127.0.0.1:3000: listen tcp 127.0.0.1:3000: bind: address already in use | 400`) because the setup wizard itself holds port `3000` during validation. Using port `8080` resolves this cleanly.
   - **Step 4 (DNS Server)**: Select `lo – 127.0.0.1` and keep Port `53`.
   - **Step 5 (Devices)**: Do not apply to host or LAN devices; click **Next**, then **Open dashboard** and sign in at `http://127.0.0.1:8080`.
3. Add the lab test rules in the Web GUI:
   - **Filters -> Blocklists**: Inspect `AdGuard DNS filter` (198,809 rules) and enable `AdGuard DNS Popup Hosts filter` (1,042 rules).
   - **Filters -> DNS rewrites**: Add `app.lab.internal` -> `198.51.100.10`.
   - **Filters -> Custom rules**: Add `||blocked-demo.example^` and click **Save**.
4. Verify loopback listeners and live DNS behavior:
   ```bash
   ./verify.sh
   ```
5. Stop the service cleanly when finished (and stop the VM in Hyper-V without deleting it):
   ```bash
   ./cleanup.sh
   ```

## Observed Lab Results

- **Version**: `AdGuard Home, version v1.0.0` (SHA-256 verified `OK`).
- **v1.0.0 Install Warning**: Passing `-h 127.0.0.1` to `-s install` emits `WARNING: ADGUARD HOME OPTION --host/-h USED AS HOSTNAME IS A NO-OP AND TO BE REMOVED`; interface binding is configured in the First-Run Wizard and stored in `/opt/AdGuardHome/AdGuardHome.yaml`.
- **Loopback Sockets (`ss -tulnp`)**:
  - `udp 127.0.0.1:53` (`AdGuardHome`)
  - `tcp 127.0.0.1:53` (`AdGuardHome`)
  - `tcp 127.0.0.1:8080` (`AdGuardHome`)
- **Cache Hit**: `dig @127.0.0.1 example.com` dropped from `8 msec` (TTL 167) on first query to `1 msec` (TTL 133, `0.10 ms` in Query Log) on repeat query.
- **DNS Rewrite**: `dig @127.0.0.1 app.lab.internal` returned `198.51.100.10` (`Rewritten`, `0.44 ms` in Query Log).
- **Custom Blocking Rule**: Both `blocked-demo.example` and `sub.blocked-demo.example` returned `0.0.0.0` (`Blocked` by `Custom filtering rules`).
- **Dashboard Summary**: `9` DNS queries, `2` blocked (`22.2%`), `21 ms` average processing time, `100.0%` from `127.0.0.1`.

## Upstream source (vendored copy)

The software used in this demo is open source. A snapshot of its public repository (a shallow clone with the `.git` folder removed) is copied into this folder so the demo is reproducible. These are the project's own files under its own license; see each project for the current version.

| Project | Source | Commit | Copy |
|---|---|---|---|
| AdguardTeam/AdGuardHome | https://github.com/AdguardTeam/AdGuardHome | `9b0e2cc755c3bcb9aa88a4ee2ee228bdb2407d49` | [`upstream/AdGuardHome/`](upstream/AdGuardHome/) |

Files over 50 MB skipped for `AdGuardHome`: none.
