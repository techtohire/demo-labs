# Checkmk Community Web GUI Hands-On Lab (Loopback-Only Ubuntu VM)

Hands-on network technician lab deploying official **Checkmk Community** (`checkmk/check-mk-community:2.5.0-latest`, resolved to `OMD - Open Monitoring Distribution Version 2.5.0p22.community`) inside an isolated Ubuntu 24.04 LTS VM with all listeners bound strictly to loopback (`127.0.0.1`).

## Official Checkmk Documentation Sources

- User Guide: https://docs.checkmk.com/latest/en/
- Installation as a Docker container: https://docs.checkmk.com/latest/en/introduction_docker.html
- Installation on Debian and Ubuntu: https://docs.checkmk.com/latest/en/install_packages_debian.html
- Setting up Checkmk: https://docs.checkmk.com/latest/en/intro_setup.html
- The Checkmk user interface: https://docs.checkmk.com/latest/en/intro_gui.html

## Safety & Isolation Rules

- Runs inside an isolated **Ubuntu 24.04 LTS VM** (not Docker Desktop on Windows and not WSL2).
- Uses **official Checkmk Community** only (free and open-source; formerly Raw Edition). Does not install Checkmk Pro, Cloud, or Ultimate.
- Web GUI (`127.0.0.1:8080 -> 5000/tcp`) and Agent Receiver (`127.0.0.1:8000 -> 8000/tcp`) are bound strictly to **loopback (`127.0.0.1`)** inside the VM — zero `0.0.0.0` exposure and zero LAN scanning.
- Credentials are generated at runtime into a mode-`600` `.env` file excluded by `.gitignore`. Never commit `.env` or real passwords.

## Files in This Lab

- `docker-compose.yml` — Official Checkmk Community Compose file with loopback-only port bindings and recommended `tmpfs` mount.
- `env.example` — Redacted environment template (no real password).
- `install.sh` — Installs Docker Engine (`docker.io`, `docker-compose-v2`), generates a unique mode-`600` `.env`, pulls `checkmk/check-mk-community:2.5.0-latest`, starts site `cmk`, and waits for HTTP `200` on `http://127.0.0.1:8080/cmk/check_mk/login.py`.
- `verify.sh` — Confirms container health, `omd version`, loopback-only local listeners (`ss -tlnp` column 4), mode-`600` `.env`, and HTTP `200` on the local login page.
- `cleanup.sh` — Runs `sudo docker compose stop` and verifies ports `8080` and `8000` are closed without deleting volumes or the VM.
- `.gitignore` — Excludes `.env`, keys, state files, `vm/`, and virtual disk images.

## Quick Start (Inside Isolated Ubuntu 24.04 LTS VM)

```bash
chmod +x install.sh verify.sh cleanup.sh
./install.sh
./verify.sh
```

Then open Checkmk locally inside the VM browser:

```text
http://127.0.0.1:8080/cmk/
```

Sign in as `cmkadmin` using the password generated in `.env` (never print or commit `.env`), switch to Checkmk's **Light** theme via **User -> Color theme**, and walk through **Main dashboard**, **Setup -> Hosts**, **Changes**, **All hosts**, **Services of host**, **Service search**, **Host & service problems**, **Events**, and **Help**.

## Verified Lab Output

- **Resolved Docker image**: `checkmk/check-mk-community:2.5.0-latest`
- **Image digest**: `sha256:a3317cbbf668c29d4dad08793b204ea8604a0cf2a40ce2e0a209d2deae5b5c6e` (2.89 GB)
- **Resolved OMD version**: `OMD - Open Monitoring Distribution Version 2.5.0p22.community`
- **Loopback listeners verified**:
  - `127.0.0.1:8080` -> container `5000/tcp` (web GUI)
  - `127.0.0.1:8000` -> container `8000/tcp` (Agent Receiver)
- **HTTP check**: `GET http://127.0.0.1:8080/cmk/check_mk/login.py -> HTTP 200`
- **Secret hygiene**: `.env` mode `600`, excluded by `.gitignore`.

## Troubleshooting Notes Observed Live

1. **`ss -tlnp` column parsing in `verify.sh`**: Checking the whole output line for `0.0.0.0:` false-triggers on the **Peer Address** column (`0.0.0.0:*`). Fixed by isolating column 4 (`awk '{print $4}'`) to validate only local listening addresses.
2. **Host DNS resolution in Checkmk 2.5**: When adding a local host (`checkmk-local`) without toggling the explicit **IPv4 address** checkbox, Checkmk attempts DNS lookup and immediately surfaces a `DOWN` Host Problem (`check_icmp: No hosts to check` / `Failed to lookup IPv4 address via DNS`), demonstrating live problem triage and child-service suppression (`On down host`).

## Cleanup

Stop the Checkmk container without deleting the named data volume:

```bash
./cleanup.sh
```

Then stop your isolated Ubuntu VM from your hypervisor without deleting the VM or its virtual disk.
