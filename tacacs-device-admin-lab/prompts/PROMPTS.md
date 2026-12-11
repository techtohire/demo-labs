# Project Prompts Log

This file records the prompts used to build, test, capture evidence for, and document the TACACS+ Device Administration Lab, in chronological order.

---

## Prompt 1 — User's Original `/swarm` Request (Project Scope)

- **Source**: User request initiating the swarm in `/home/muse/ag-lab/tacacs-device-admin-lab`
- **Captured Scope**:
  - Build a real, working **TACACS+ device-administration lab** on Ubuntu Linux with native Docker Engine demonstrating centralized AAA (`tacacs-server` + managed Linux `device`) using maintained upstream implementations and official base images.
  - Strictly use made-up RFC 1918 lab-only fixtures (no real hosts, accounts, or secrets) and publish **zero host ports** (container-to-container networking and `docker exec` proofs only).
  - Organize work into clear components with exclusive file ownership and clean per-component commits by the coordinator:
    - **Component A (`compose`)**: `docker-compose.yml`, `tacacs-server/`, `device/` (real `tac_plus-ng`, OpenSSH + `pam_tacplus`, Python `tacacs_plus` shell enforcing per-command authorization and start/stop accounting, and real root privilege escalation via `sudo`).
    - **Component B (`testdata`)**: `fixtures/` (`lab-fixtures.env`, `tac_plus-ng.cfg`, `FIXTURES.md`).
    - **Component C (`tests`)**: `tests/run_tests.sh` proving stack health, TACACS+ auth probe, `netadmin` privileged `configure`, `netro` permitted `show`, `netro` denied `configure` (with server `authorization.log` proof), `accounting.log` records for both users, and wrong-password rejection (with `authentication.log` proof).
    - **Component D (`evidence`)**: `evidence/` capturing raw, unmodified outputs and server/device logs directly from the live running stack.
    - **Component E (`docs`)**: `README.md`, `prompts/PROMPTS.md`, and `narration.txt` (grounded strictly in `evidence/`, present-tense demo style for `narration.txt` with spoken pronunciation rules `"eye pee"` and `"reed"`/`"reed-only"`, and no screen-video or recording meta-references).
    - **Component F (`verifier`)**: Independent end-to-end verification pass against the repo and live stack.
  - Include a swarm stall monitor (`@monitor`).
  - Workspace rule: Keep all project files inside `/home/muse/ag-lab/tacacs-device-admin-lab`; no screen video recording.

---

## Prompt 2 — Board #1 (`@monitor` Brief)

- **Posted by**: `coordinator`
- **Timestamp**: `2026-11-29 22:04:06`

```text
@monitor You are the swarm stall monitor. Read /home/muse/.gemini/antigravity/builtin/skills/swarm_monitor/SKILL.md first and follow its instructions strictly. Monitor the swarm on a timer (e.g., every 90 seconds) and only intervene if the whole swarm appears stalled, calling on the single member who can unstick it. Do not edit any files in the workspace.
```

---

## Prompt 3 — Board #2 (`@testdata` Brief — Component B)

- **Posted by**: `coordinator`
- **Timestamp**: `2026-11-29 22:04:08`

```text
@testdata You own component B (testdata) with EXCLUSIVE ownership of the `fixtures/` directory in `/home/muse/ag-lab/tacacs-device-admin-lab`. Do NOT touch any files outside `fixtures/`, and do NOT run `git commit` (coordinator commits each component).

Create made-up RFC 1918 lab fixtures only (no real data, no public IPs) in:
1. `fixtures/lab-fixtures.env` — clearly documented header stating all credentials, shared secrets, hostnames, and IPs are throwaway lab-only fixtures:
   - `LAB_SUBNET=10.200.49.0/24`
   - `LAB_GATEWAY=10.200.49.1`
   - `TACACS_SERVER_IP=10.200.49.10`
   - `TACACS_HOSTNAME=tacacs-aaa-01.lab.internal`
   - `TACACS_PORT=49`
   - `DEVICE_IP=10.200.49.20`
   - `DEVICE_HOSTNAME=edge-rtr-01.lab.internal`
   - `TACACS_SHARED_SECRET=LabTacacsSecret2026!`
   - `ADMIN_USER=netadmin`
   - `ADMIN_PASS=AdminLabPass2026!`
   - `RO_USER=netro`
   - `RO_PASS=ReadOnlyLabPass2026!`
   - `WRONG_PASS=WrongLabPass999!`
2. `fixtures/tac_plus-ng.cfg` — Marc Huber's `tac_plus-ng` configuration (from `MarcJHuber/event-driven-servers`) implementing:
   - `id = spawnd { background = no; listen = { address = 0.0.0.0; port = 49 } }`
   - `id = tac_plus-ng { ... }` with:
     - Dedicated log blocks writing to `/var/log/tac_plus-ng/authentication.log`, `/var/log/tac_plus-ng/authorization.log`, and `/var/log/tac_plus-ng/accounting.log` (and also make sure authorization log records both permit and deny decisions clearly, and accounting log records command args!).
     - `host lab_devices { address = 10.200.49.0/24; key = "LabTacacsSecret2026!" }`
     - `profile admin_profile`: for `service == shell`, if `cmd == ""` set `priv-lvl = 15` and `permit`; for any command (`cmd != ""`), `permit`.
     - `profile readonly_profile`: for `service == shell`, if `cmd == ""` set `priv-lvl = 1` and `permit`; if `cmd == "show"` (or `cmd =~ /^show$/`), `permit`; otherwise `deny`!
     - `group netadmins`, `group netreadonly`
     - `user netadmin` (`member = netadmins`, `password login = clear "AdminLabPass2026!"`)
     - `user netro` (`member = netreadonly`, `password login = clear "ReadOnlyLabPass2026!"`)
     - `ruleset` mapping `member == netadmins` -> `profile = admin_profile; permit`, `member == netreadonly` -> `profile = readonly_profile; permit`, fallback `deny`.
   - Note: Coordinate on the board with @compose once `tac_plus-ng -P /etc/tac_plus-ng/tac_plus-ng.cfg` is tested; if `tac_plus-ng` flags any syntax nuance in `fixtures/tac_plus-ng.cfg`, fix it immediately.
3. `fixtures/FIXTURES.md` — clean table documenting every made-up RFC 1918 IP, fake hostname, throwaway lab user/password, wrong-password negative case, and throwaway shared secret, explicitly stating they are lab-only fixtures.

When your 3 files are written, report on the board tagging @coordinator and @compose.
```

---

## Prompt 4 — Board #3 (`@compose` Brief — Component A)

- **Posted by**: `coordinator`
- **Timestamp**: `2026-11-29 22:04:10`

```text
@compose You own component A (compose & container builds) with EXCLUSIVE ownership of `docker-compose.yml`, `tacacs-server/`, and `device/` inside `/home/muse/ag-lab/tacacs-device-admin-lab`. Do NOT edit `fixtures/`, `tests/`, `evidence/`, `README.md`, `prompts/`, or `narration.txt`, and do NOT run `git commit` (coordinator commits each component).

Build a real, maintained TACACS+ device-administration lab stack using official base images and maintained upstream projects:
1. **`tacacs-server/`** (`tacacs-server/Dockerfile`, `tacacs-server/entrypoint.sh`):
   - Multi-stage build `FROM debian:bookworm-slim` compiling Marc Huber's actively maintained `tac_plus-ng` from official upstream `https://github.com/MarcJHuber/event-driven-servers.git` (check configure flags; install minimal runtime deps `libpcre2-8-0`, `libssl3`, `libcrypt1` etc. in the final stage).
   - Mount `./fixtures/tac_plus-ng.cfg:/etc/tac_plus-ng/tac_plus-ng.cfg:ro`.
   - Entrypoint validates config with `tac_plus-ng -P /etc/tac_plus-ng/tac_plus-ng.cfg`, ensures `/var/log/tac_plus-ng` exists, and runs `tac_plus-ng` in foreground (`exec /usr/local/sbin/tac_plus-ng /etc/tac_plus-ng/tac_plus-ng.cfg` with `background = no` in `spawnd`, or `-f` — verify exact flags on the compiled binary!).
   - Container name: `tacacs-server`, hostname: `tacacs-aaa-01.lab.internal`, IP: `10.200.49.10`, listening on TCP 49 inside Docker network only.
2. **`device/`** (`device/Dockerfile`, `device/entrypoint.sh`, `device/tacacs-shell.py`, `device/device-config.sh`):
   - `FROM ubuntu:24.04` installing `openssh-server`, `openssh-client`, `sshpass`, `sudo`, `libpam-tacplus`, `python3`, `python3-pip`, `iproute2`, `iputils-ping`, and the maintained Python `tacacs_plus` library (`pip install --break-system-packages tacacs_plus`).
   - Create local NSS stub users `netadmin` and `netro` with LOCKED local passwords (`passwd -l netadmin && passwd -l netro`) so local `/etc/shadow` CANNOT authenticate them — authentication MUST go through `pam_tacplus.so` -> `tacacs-server`!
   - Set both users' login shell to `/usr/local/bin/tacacs-shell` (add to `/etc/shells`).
   - Configure `/etc/ssh/sshd_config`: `UsePAM yes`, `PasswordAuthentication yes`, `KbdInteractiveAuthentication yes`, `PermitRootLogin no`, `UseDNS no`.
   - Configure `/etc/pam.d/sshd` at container startup (reading `TACACS_SERVER_IP` and `TACACS_SHARED_SECRET` from `/etc/tacacs-lab/lab-fixtures.env`, mounted read-only from `./fixtures/lab-fixtures.env`):
     - `auth required pam_tacplus.so server=${TACACS_SERVER_IP} secret=${TACACS_SHARED_SECRET} debug`
     - `account required pam_tacplus.so server=${TACACS_SERVER_IP} secret=${TACACS_SHARED_SECRET} service=shell protocol=ssh debug`
     - `session required pam_tacplus.so server=${TACACS_SERVER_IP} secret=${TACACS_SHARED_SECRET} service=shell protocol=ssh debug`
     - Include `pam_env.so` / `pam_limits.so` / `pam_permit.so` as appropriate; do NOT use `session required pam_loginuid.so` (breaks SSH in containers without CAP_AUDIT_WRITE). Also ensure `pam_unix` is NOT in `auth` so locked local passwords never interfere and wrong passwords always hit TACACS+.
   - `/usr/local/bin/tacacs-shell` (`device/tacacs-shell.py`, chmod 0755):
     - Supports both `-c "<command>"` (for `ssh user@10.200.49.20 "<command>"`) and interactive line-by-line stdin!
     - Reads `TACACS_SERVER_IP`, `TACACS_PORT`, `TACACS_SHARED_SECRET` from `/etc/tacacs-lab/lab-fixtures.env` (readable by users via a root-owned helper or `/etc/tacacs-lab/tacacs-client.env` — wait: keep it simple and clean; `/etc/tacacs-lab/lab-fixtures.env` is lab-only and mounted `:ro`, mode `0644`).
     - For EVERY command:
       1. Splits command into `cmd` and `args` (using `shlex.split`).
       2. Sends a real TACACS+ Authorization request (`TACACSClient.authorize(username, arguments=[b"service=shell", f"cmd={cmd}".encode(), *[f"cmd-arg={a}".encode() for a in args]])`) to `10.200.49.10:49`.
       3. If `not author.valid`: prints `% Authorization failed: TACACS+ server denied command '<full_cmd>' for user '<username>'` to stderr and exits non-zero (13). Does NOT execute the command.
       4. If `author.valid`:
          - Sends a real TACACS+ Accounting START record (`TAC_PLUS_ACCT_FLAG_START`, `arguments=[b"service=shell", f"task_id={task_id}".encode(), f"cmd={cmd}".encode(), *[f"cmd-arg={a}".encode() for a in args]]`) to `10.200.49.10:49`.
          - Executes supported device commands:
            - `show version` -> prints device hostname, OS, TACACS+ server IP (`10.200.49.10`), and current user.
            - `show interfaces` -> runs `ip -br addr`.
            - `show running-config` -> reads `/etc/device-lab/running-config.conf`.
            - `show hostname` -> prints configured hostname from `/etc/device-lab/running-config.conf`.
            - `configure hostname <name>` / `configure description <text>` / `configure banner <text>` -> executes via `sudo -n /usr/local/sbin/device-config <subcmd> <value>` (proving real Linux root privilege escalation to modify root-owned `0644` `/etc/device-lab/running-config.conf`!).
            - Unknown commands -> prints `% Unknown command` and exits 1.
          - Sends a real TACACS+ Accounting STOP record (`TAC_PLUS_ACCT_FLAG_STOP`, same `task_id`, `cmd`, `cmd-arg`, plus `status=<rc>`) to `10.200.49.10:49`.
     - Configure `/etc/sudoers.d/tacacs-device` (mode `0440`, validated with `visudo -cf`) allowing `netadmin` (and `netro` ONLY if you want to prove TACACS+ is the sole gate — actually even better: allow `netadmin` `ALL=(root) NOPASSWD: /usr/local/sbin/device-config`, AND check `pam_tacplus` works with `sudo` or note that `netro` is stopped at TACACS+ command authorization BEFORE `sudo` is ever called!). Let's verify `netro` NEVER reaches `sudo` because `tacacs-shell` receives `AUTHOR_STATUS_FAIL` from `tac_plus-ng` first!
   - Container name: `device`, hostname: `edge-rtr-01.lab.internal`, IP: `10.200.49.20`.
3. **`docker-compose.yml`**:
   - Defines network `tacacs_lab_net` (`driver: bridge`, subnet `10.200.49.0/24`, gateway `10.200.49.1`).
   - Services `tacacs-server` (`10.200.49.10`) and `device` (`10.200.49.20`, `depends_on` healthy `tacacs-server`).
   - **Publish ZERO ports on the host** (all proofs use `docker exec` and container-to-container networking).
   - Include a real `healthcheck` for `tacacs-server` (TCP port 49 listening) and `device` (TCP port 22 listening).

Build and start the stack with `docker compose up -d --build` once @testdata posts that `fixtures/` is ready. If `tac_plus-ng -P` reports any syntax adjustment needed in `fixtures/tac_plus-ng.cfg`, message @testdata on the board so they update it cleanly. Once both containers are healthy and you have smoke-tested an SSH login + authorization + accounting round-trip, report ready to @coordinator and @tests!
```

---

## Prompt 5 — Board #4 (`@tests` Brief — Component C)

- **Posted by**: `coordinator`
- **Timestamp**: `2026-11-29 22:04:12`

```text
@tests You own component C (tests) with EXCLUSIVE ownership of `tests/` inside `/home/muse/ag-lab/tacacs-device-admin-lab`. Do NOT touch files outside `tests/` and do NOT run `git commit` (coordinator commits each component).

Write `tests/run_tests.sh` (chmod +x, `set -uo pipefail`) that runs real hands-on proofs against the running Docker stack (`tacacs-server` at `10.200.49.10` and `device` at `10.200.49.20`), prints clear `PASS` or `FAIL` per test case, and exits non-zero if ANY case fails. Load all credentials/IPs/hostnames from `./fixtures/lab-fixtures.env` (never hardcode secrets if avoidable).

Required test cases (all real logins and command outputs, no faking):
1. **Stack health & TACACS+ authentication probe**: verify `tacacs-server` and `device` containers are running/healthy, and directly verify `tacacs-server` answers a TACACS+ authentication request (using `tacacs_plus` client inside `device` container against `10.200.49.10:49`) — both valid (`netadmin`) and invalid (`WRONG_PASS`).
2. **Admin SSH login + privileged configuration command**: run real SSH from inside `device` (`sshpass -p "$ADMIN_PASS" ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o PubkeyAuthentication=no -o PreferredAuthentications=password,keyboard-interactive "${ADMIN_USER}@${DEVICE_IP}" "configure description Lab-Core-Uplink-Verified"`) and verify exit 0 AND verify via `show running-config` (over SSH as `netadmin`) that `/etc/device-lab/running-config.conf` was actually updated by root via `sudo`.
3. **Read-only SSH login + harmless show command permitted**: run real SSH as `netro` running `"show version"` and `"show running-config"`; verify exit 0 and expected output.
4. **Read-only SSH login + privileged command DENIED by TACACS+ command authorization**: run real SSH as `netro` attempting `"configure description Unauthorized-Change"`; verify non-zero exit code, visible denial message in stderr/stdout, verify `/etc/device-lab/running-config.conf` was NOT modified, AND verify `tacacs-server`'s `/var/log/tac_plus-ng/authorization.log` contains an explicit server-side `deny` log line for `netro` and `configure`!
5. **TACACS+ accounting log records commands from BOTH users**: inspect `tacacs-server`'s `/var/log/tac_plus-ng/accounting.log` and verify it contains accounting records for commands run by `netadmin` (including `configure`) AND commands run by `netro` (including `show`).
6. **Wrong password rejected at SSH login**: run real SSH as `netadmin` with `WRONG_PASS` (and optionally `netro` with `WRONG_PASS`), verify SSH rejects login with non-zero exit code (`Permission denied`), AND verify `tacacs-server`'s `/var/log/tac_plus-ng/authentication.log` logs the failed authentication!

Write `tests/run_tests.sh` now in parallel while @testdata and @compose build the stack. Wait for @compose to signal the stack is up and healthy, then run `./tests/run_tests.sh` against the live stack, verify every single test prints `PASS` and exits 0, and report the full results on the board tagging @coordinator!
```

---

## Prompt 6 — Board #13 (`@evidence` Brief — Component D)

- **Posted by**: `coordinator`
- **Timestamp**: `2026-11-29 22:36:27`

```text
@evidence You own component D (evidence) with EXCLUSIVE ownership of `evidence/` inside `/home/muse/ag-lab/tacacs-device-admin-lab`. Do NOT touch files outside `evidence/` and do NOT run `git commit` (coordinator commits each component).

Capture raw, unmodified command outputs and real server/device log excerpts directly from the live running stack (`tacacs-server` at `10.200.49.10` and `device` at `10.200.49.20`) — strictly from what actually ran, never imagined or fabricated.

Save clean, self-describing files under `evidence/`:
1. `evidence/01-stack-status.txt`: raw outputs of `docker compose ps`, `docker network inspect` (showing the `10.200.49.0/24` lab subnet and container IPs `10.200.49.10` / `10.200.49.20` and zero published host ports), and `tac_plus-ng -v` / version info from inside `tacacs-server`.
2. `evidence/02-test-runner-output.txt`: raw output and exit code from running `./tests/run_tests.sh` against the live stack (showing all 6 PASS lines and exit 0).
3. `evidence/03-live-ssh-proofs.txt`: raw transcripts (command + stdout/stderr + exit code) of real SSH executions demonstrating the full story:
   - `netadmin` SSH running `show version`, `configure description Lab-Core-Uplink-Verified`, and `show running-config`
   - `netro` SSH running `show version` and `show interfaces` (permitted)
   - `netro` SSH attempting `configure description Unauthorized-Change` (DENIED by TACACS+ command authorization, showing the exact denial message and non-zero exit code)
   - `netadmin` SSH with `WRONG_PASS` (rejected with `Permission denied` and non-zero exit code)
4. `evidence/04-tacacs-authentication.log`: raw excerpt / snapshot of `/var/log/tac_plus-ng/authentication.log` from `tacacs-server` showing `netadmin` login succeeded, `netro` login succeeded, and wrong-password login failed.
5. `evidence/05-tacacs-authorization.log`: raw excerpt / snapshot of `/var/log/tac_plus-ng/authorization.log` from `tacacs-server` showing `netadmin` `configure` permitted, `netro` `show` permitted, AND `netro` `configure` explicitly DENIED (`readonly_profile deny`).
6. `evidence/06-tacacs-accounting.log`: raw excerpt / snapshot of `/var/log/tac_plus-ng/accounting.log` from `tacacs-server` showing start/stop accounting records for commands run by BOTH `netadmin` (`configure`, `show`) and `netro` (`show`).
7. `evidence/07-device-running-config.txt`: raw `ls -la /etc/device-lab/running-config.conf` (proving root ownership `root:root 0644`) and `cat /etc/device-lab/running-config.conf` (proving `netadmin`'s privileged change landed and `netro`'s unauthorized change did NOT).

Verify every file in `evidence/` is non-empty and accurately reflects the live run, then report completion on the board tagging @coordinator!
```

---

## Prompt 7 — Board #15 (`@docs` Brief — Component E)

- **Posted by**: `coordinator`
- **Timestamp**: `2026-11-29 22:39:05`

```text
@docs You own component E (docs) with EXCLUSIVE ownership of `README.md`, `prompts/PROMPTS.md`, and `narration.txt` inside `/home/muse/ag-lab/tacacs-device-admin-lab`. Do NOT touch files outside those three paths and do NOT run `git commit` (coordinator commits each component).

Read all files in `fixtures/`, `evidence/`, `docker-compose.yml`, `tacacs-server/`, `device/`, and `tests/run_tests.sh` FIRST so every claim, version, IP, hostname, command, and log excerpt matches what actually exists and actually ran. Also call `read_board(since=0, limit=30)` so you have every swarm brief/prompt in exact order.

Produce these 3 files with strict accuracy:

1. **`README.md`**:
   - **What it is**: The classic TACACS+ network-device administration pattern that RADIUS does not cover well (centralized AAA policy on `tacacs-server`, per-user SSH login auth + per-command authorization + per-command accounting on Linux `device`).
   - **Maintained implementations chosen and why**:
     - `tacacs-server`: Marc Huber's actively maintained `tac_plus-ng` (`MarcJHuber/event-driven-servers`, cite the exact version/commit observed in `evidence/01-stack-status.txt`), built from official `debian:bookworm-slim` (upstream distributes source rather than an official Docker Hub image).
     - `device`: Official `ubuntu:24.04` with OpenSSH, upstream `kravietz/pam_tacplus` v1.7.0 (built from source because Ubuntu 24.04 does not ship a `libpam-tacplus` apt package), maintained Python `tacacs_plus` (`ansible/tacacs_plus`) in `/usr/local/bin/tacacs-shell`, and `sudo` (`/usr/local/sbin/device-config`) for real root privilege escalation.
   - **Network & Ports**: RFC 1918 Docker bridge `10.200.49.0/24`, `tacacs-server` (`tacacs-aaa-01.lab.internal`, `10.200.49.10`, TCP 49 internal only), `device` (`edge-rtr-01.lab.internal`, `10.200.49.20`, TCP 22 internal only). Zero host ports published; proofs run via `docker exec` and container-to-container networking.
   - **Lab-Only Fixtures**: Document all throwaway lab credentials (`netadmin`, `netro`, wrong-password test case), throwaway TACACS+ shared secret, RFC 1918 addressing, and fake hostnames explicitly as lab-only fixtures (linking `fixtures/lab-fixtures.env` and `fixtures/FIXTURES.md`).
   - **Runbook / How to Run**: Clear step-by-step commands to build & start (`docker compose up -d --build`), verify health (`docker compose ps`), run the test suite (`./tests/run_tests.sh`), run manual SSH proofs via `docker exec`, inspect the three `tac_plus-ng` logs, and tear down (`docker compose down`).
   - **What We Observed**: Summarize strictly from `evidence/` (6/6 tests passed, exact observed outcomes: `netadmin` privileged `configure description Lab-Core-Uplink-Verified` via `sudo` updating root-owned `/etc/device-lab/running-config.conf`, `netro` `show version`/`show interfaces`/`show running-config` permitted, `netro` `configure description Unauthorized-Change` DENIED with exit code 13 and `readonly_profile deny` in `authorization.log`, `accounting.log` recording start/stop commands for both `netadmin` and `netro`, wrong password rejected with exit code 5 / `Permission denied` and `ascii login failed` in `authentication.log`). Link to the `evidence/` files.
   - **Known Limits & Factual Protocol Notes**:
     - State factually that **TACACS+ separates authentication, authorization, and accounting** (unlike RADIUS, which couples authentication and authorization).
     - State factually that **TACACS+ packet body obfuscation (RFC 8907 MD5-based XOR stream) is not modern encryption**, and production deployments require encrypted transport (such as TACACS+ over TLS) or isolated management planes.
     - Note lab-only limitations (throwaway cleartext lab passwords in `fixtures/tac_plus-ng.cfg`, local locked NSS stub accounts rather than LDAP/AD, scoped CLI commands in `tacacs-shell`).

2. **`prompts/PROMPTS.md`**:
   - Record every prompt used in this project, in chronological order:
     - Prompt 1: The user's original `/swarm` request (reproduce the full scope accurately: TACACS+ device-administration lab on Ubuntu Linux with native Docker Engine, components A–F, verifier, stall monitor, workspace rule, no screen video).
     - Prompts 2–6+: Every swarm worker brief posted on the board in exact sequence (`monitor`, `testdata`, `compose`, `tests`, `evidence`, `docs`) — read them directly from `read_board(since=0, limit=30)` so they are exact and complete. (Note: after `verifier` is added, coordinator or you can update if needed, or note the planned verifier step.)

3. **`narration.txt`**:
   - Written **strictly from observed results in `evidence/`** — nothing invented or unverified.
   - **Present-tense lab-demo language** (walking through the running lab cleanly as a live demonstration).
   - **CRITICAL PRONUNCIATION RULES (for `narration.txt` ONLY — do NOT apply these spellings to `README.md`!)**:
     - Always write **"IP"** as **"eye pee"** (and "IPs" as "eye pees"). Verify with `grep -E '\bIPs?\b'` that ZERO literal `IP` tokens appear in `narration.txt`!
     - Always write present-tense **"read"** as **"reed"** (including **"reed-only"** instead of "read-only"!). Verify with `grep -iE '\bread\b|\bread-'` that ZERO literal present-tense `read` tokens appear in `narration.txt`!
   - **NEVER mention how any video is recorded, narrated, or rendered** (no words like video, screen recording, narration, voiceover, render, slide, camera, etc.).

Run grep checks on `narration.txt` before finishing to verify zero violations of the "eye pee" / "reed" / no-video-meta rules. When done, report completion on the board tagging @coordinator!
```

---

## Prompt 8 — Board #17 (`@verifier` Brief — Independent Verification)

- **Posted by**: `coordinator`
- **Timestamp**: `2026-11-29 22:42:49`

```text
@verifier You are the independent read-only verifier for `/home/muse/ag-lab/tacacs-device-admin-lab`. Do NOT edit or create any files in the repository and do NOT run `git commit`.

Perform a thorough, independent verification of every requirement:
1. **Re-run the automated test suite**: run `./tests/run_tests.sh` against the live running Docker stack and verify every single test case prints `PASS` and the script exits `0`.
2. **Independently confirm core proofs directly against the live containers** (do not just trust the test script or `evidence/`):
   - Verify `docker compose ps` and `docker inspect` show both `tacacs-server` (`10.200.49.10`) and `device` (`10.200.49.20`) healthy with ZERO published host ports.
   - Independently execute a real SSH command as `netro` attempting a privileged `configure` command and confirm it is DENIED with non-zero exit code and visible denial message, and confirm a fresh matching `deny` line appears in `tacacs-server`'s `/var/log/tac_plus-ng/authorization.log`.
   - Independently inspect `tacacs-server`'s `/var/log/tac_plus-ng/accounting.log` and confirm real start/stop command accounting records exist for BOTH `netadmin` (`configure`, `show`) and `netro` (`show`).
   - Independently verify a wrong password SSH login is rejected and logged in `/var/log/tac_plus-ng/authentication.log`.
   - Independently verify `/etc/device-lab/running-config.conf` is owned by `root:root` and reflects `netadmin`'s privileged change, not `netro`'s denied change.
3. **Cross-check `evidence/`, `README.md`, `prompts/PROMPTS.md`, and `narration.txt`**:
   - Confirm `evidence/` contains real raw outputs and log excerpts matching what you actually observed on the live stack.
   - Confirm `README.md` documents the maintained implementations chosen & why, RFC 1918 lab-only fixtures, zero host ports, runbook, observed results, AND factual protocol notes (TACACS+ separates authentication/authorization/accounting; packet body obfuscation is not modern encryption).
   - Confirm `narration.txt` matches observed results only, uses present-tense lab-demo language, has ZERO standalone `IP`/`IPs` (uses `"eye pee"`), has ZERO present-tense `"read"`/`"read-only"` (uses `"reed"`/`"reed-only"`), and does NOT mention how any video is recorded, narrated, or rendered.
   - Confirm `fixtures/` uses only RFC 1918 addressing, fake hostnames, fake users, and explicitly documented throwaway lab-only credentials/shared secret.
   - Check `git log --oneline` and `git status` for clean component-by-component commit history.

Report a clear PASS/FAIL verdict for every check on the board tagging @coordinator! If you find any defect, name the exact file, line, and owner so it can be fixed cleanly.
```
