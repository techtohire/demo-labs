# Lab Build Prompts Log

This file records every prompt used during the design, implementation, testing, evidence capture, and documentation of the FreeRADIUS + `hostapd` 802.1X & MAB NAC lab, in exact chronological order.

---

## Prompt 1 — User Request (Initial Lab Specification)

````markdown
/swarm Build an open-source 802.1X and MAB authenticator lab with FreeRADIUS and hostapd: user authentication lands on one VLAN, an unknown MAC is mabbed onto another, as a local NetOps lab on this Ubuntu Linux machine with native Docker Engine.

The demo story: this is the open-source mirror of a commercial NAC lab. FreeRADIUS (official image) holds the policy: a test user with a password, and a MAC-authentication rule for one known printer-style device. A hostapd container runs as the wired authenticator on a lab bridge (research the current hostapd wired driver and the Linux bridge MAB support on this kernel and use them properly). A wpa_supplicant container is the employee endpoint: it authenticates with PEAP, FreeRADIUS answers with the users VLAN, and the endpoint lands on VLAN 10 with a working address. A plain endpoint with no supplicant is the unknown device: the authenticator falls back to MAB, FreeRADIUS recognizes nothing but the policy still places it on the restricted VLAN 30. A wrong-password attempt is rejected outright. Prove every outcome with addresses and pings per VLAN, not with claims. Project folder: /home/muse/ag-lab/freeradius-hostapd-nac-lab

Research official docs and the official container image(s) first. Then, one component per agent, in parallel, with exclusive file ownership:

A) compose: write docker-compose.yml (and a Dockerfile only if no official image exists) using official images where they exist. Work only inside the project folder. The lab switching lives on Docker bridges and VLAN interfaces inside the machine; publish nothing on the host except, if you need one, a single management port on 127.0.0.1 avoiding ports 3000, 3001, 5514, 5678, 8088, 8090, 8099, 9095. Prefer docker exec for access. Include a short runbook in the project README.

B) testdata: made-up lab fixtures only (RFC 1918 lab addressing, fake hostnames, fake users and MAC addresses). No secrets beyond throwaway lab passwords documented as lab-only, no real customer data, no public IPs. VLAN 10 users 10.10.10.0/24, VLAN 30 restricted 10.10.30.0/24, one employee user, one MAB printer MAC, one wrong-password case.

C) tests: real hands-on steps against the running stack (CLI and/or API and/or UI). Automate what you can; record exact commands and observed output. Cover: FreeRADIUS answering a local auth test, the supplicant's successful PEAP authentication in its own log, the employee endpoint holding a VLAN 10 address and pinging its gateway, the MAB endpoint holding a VLAN 30 address, cross-VLAN isolation behaving as the design states, and the wrong-password rejection in the FreeRADIUS log. Docker is native on this machine: run docker commands directly in this shell.

D) evidence: save screenshots and raw command outputs under evidence/ from what actually ran, not from imagined results.

E) docs: write README.md (what it is, ports, how to run, what we observed, known limits — including how this compares to a commercial NAC policy engine, stated factually) and prompts/PROMPTS.md (every prompt used, in order). Write narration.txt only from observed results, in present-tense lab-demo language. Say "IP" as "eye pee" and present-tense "read" as "reed" in narration.txt only. Do not mention how any video is recorded, narrated, or rendered.

Have a verifier re-run the tests, confirm the VLAN placements independently, and check that evidence and narration match the observed results. Have a stall monitor. Follow the workspace rule. Do not record a screen video.

F) version control (do this FIRST and LAST): run `git init` in the project folder as your very first action, before writing any lab files. Add a sensible .gitignore and commit your work as you go. As your FINAL step, leave the project with a clean git commit and a clean working tree — three previous labs skipped git entirely and needed a follow-up; do not skip it. Commit only project files and the documented lab-fixture credentials; never commit real secrets.
````

---

## Prompt 2 — Coordinator Brief -> `@researcher` (Technical Research & Architecture)
- **Board Sequence**: `#1`
- **Timestamp**: `2026-11-29 18:41:39`

`````markdown
@researcher You are the technical researcher for the FreeRADIUS + hostapd 802.1X and MAB NAC lab in `/home/muse/ag-lab/freeradius-hostapd-nac-lab`.

Research official documentation, official container images, and the capabilities of this exact Ubuntu Linux machine (kernel 7.0.0-44-generic, Docker Engine 29.10.1). Do NOT modify or create project files in the repo; report your findings clearly on the board for @coordinator.

Specifically investigate and verify:
1. **Official FreeRADIUS Docker image**: Check `freeradius/freeradius-server` on Docker Hub / official docs (latest stable tag, image layout `/etc/raddb`, default `eap` / `peap` / `mschapv2` certs and config, how `clients.conf`, `users`/`authorize`, and `sites-enabled/default` work for:
   - Employee PEAP-MSCHAPv2 user returning RFC 3580 dynamic VLAN attributes (`Tunnel-Type = VLAN`, `Tunnel-Medium-Type = IEEE-802`, `Tunnel-Private-Group-Id = "10"`),
   - Known printer-style MAC-authentication rule (MAB),
   - Unknown-MAC MAB fallback placing unrecognized MACs onto restricted VLAN 30 while STILL rejecting wrong passwords for EAP/PEAP or regular users!).
2. **hostapd wired driver & Linux bridge 802.1X + MAB on this kernel**:
   - Research current `hostapd` (`driver=wired`) documentation and source/package version available in Ubuntu 24.04 / Alpine / Debian container images.
   - CRITICAL: Research how `hostapd` `driver=wired` interacts with Linux bridge port locking and MAB (`bridge link set dev <if> locked on mab on`, `bridge fdb`, `bridge vlan`, `use_pae_group_addr`, `macaddr_acl=2` RADIUS MAC ACL, `dynamic_vlan=1` or `2`).
   - Verify what `hostapd` `driver=wired` actually supports natively vs what requires Linux bridge `locked on mab on` + a lightweight netlink/FDB-watching bridge MAB/VLAN controller (or hostapd's own `macaddr_acl=2` + `dynamic_vlan` + `vlan_bridge` — check whether `driver=wired` actually performs dynamic VLAN assignment or MAB on a Linux bridge!). BE 100% HONEST AND EXACT here — check actual `hostapd` wired driver capabilities (e.g. `driver_wired.c` / Ubuntu `hostapd` binary / `hostapd.conf` options) and test whether `ip link add type bridge vlan_filtering 1` and `bridge link set dev <veth> locked on mab on` work inside a privileged Docker container on this kernel (`docker run --rm --privileged ...` if needed, or checking host `ip`/`bridge` support).
3. **wpa_supplicant wired PEAP**:
   - Verify `wpa_supplicant -D wired` config for PEAP/MSCHAPv2 (`eap=PEAP`, `phase2="auth=MSCHAPV2"`, `eapol_flags=0`, `key_mgmt=IEEE8021X`).
   - Check how EAPOL frames (`01:80:c2:00:00:03`) traverse Linux veth pairs and bridges (remember `group_fwd_mask` on Linux bridges — default blocks 01:80:c2:00:00:03 unless `group_fwd_mask 8` is set, OR hostapd binds directly to the access port veth inside the switch container!).
4. **Recommended Lab Architecture**:
   - Propose the cleanest, rock-solid container topology where:
     - All switching lives on Docker bridges and/or a Linux bridge + veth/VLAN interfaces inside the switch/authenticator container (zero host network pollution, no published ports needed except optionally 127.0.0.1 management if useful, prefer `docker exec`).
     - `freeradius` runs the official `freeradius/freeradius-server` image.
     - `authenticator` runs `hostapd` (`driver=wired`) on the access ports of a Linux bridge with VLAN filtering (VLAN 10 = `10.10.10.0/24`, VLAN 30 = `10.10.30.0/24`), plus gateway/DHCP or static+DHCP SVI interfaces (`br0.10` = `10.10.10.1/24`, `br0.30` = `10.10.30.1/24`) with cross-VLAN isolation enforced (e.g. nftables/iptables FORWARD drop between VLAN 10 and VLAN 30).
     - `employee` container runs `wpa_supplicant` (`-D wired`, PEAP) -> authenticates via `hostapd` -> `freeradius` -> lands on VLAN 10 (`10.10.10.x/24`), can ping `10.10.10.1`, cannot reach VLAN 30 (`10.10.30.x`).
     - `unknown-device` container (plain endpoint, no supplicant) -> triggers MAB -> `freeradius` -> lands on restricted VLAN 30 (`10.10.30.x/24`), can ping `10.10.30.1` (or restricted gateway), cannot reach VLAN 10 (`10.10.10.x`).
     - Also show how to prove the known printer MAC rule (both via `radtest` and/or a printer test/MAB check) and wrong-password PEAP rejection!
   - Give exact Docker image tags, exact package versions, and exact config mechanisms verified against official docs and this kernel.

Report your concise, verified architectural recommendation to @coordinator on the board.
`````

---

## Prompt 3 — Coordinator Brief -> `@monitor` (Swarm Stall Monitor)
- **Board Sequence**: `#2`
- **Timestamp**: `2026-11-29 18:41:40`

`````markdown
@monitor You are the stall monitor for this swarm. Load `/home/muse/.gemini/antigravity/builtin/skills/swarm_monitor/SKILL.md` and follow its instructions to watch for stalled workers or a stalled swarm and nudge whoever can unstick it. Do not edit project files or interfere with active work.
`````

---

## Prompt 4 — Coordinator Brief -> `@compose` (Component A: Compose & Dockerfiles)
- **Board Sequence**: `#4`
- **Timestamp**: `2026-11-29 18:54:58`

`````markdown
@compose You are the `compose` worker for the FreeRADIUS + hostapd 802.1X & MAB NAC lab in `/home/muse/ag-lab/freeradius-hostapd-nac-lab`.

### Exclusive File Ownership (ONLY touch these files inside `/home/muse/ag-lab/freeradius-hostapd-nac-lab`)
- `docker-compose.yml`
- `docker/authenticator/Dockerfile`
- `docker/authenticator/entrypoint.sh`
- `docker/authenticator/nac-controller.py`
- `docker/endpoint/Dockerfile`
- `docker/endpoint/entrypoint.sh`

Do NOT create or edit `config/`, `fixtures/`, `scripts/`, `evidence/`, `README.md`, `prompts/`, or `narration.txt` (`testdata` owns `config/` and `fixtures/` in parallel). Do NOT run `git add` or `git commit` (`@coordinator` will commit once parallel writes finish to avoid git index lock races).

### Architecture & Contract (must match `testdata` exactly)
1. **Docker Compose (`docker-compose.yml`)**:
   - Single internal bridge network `nac-underlay` (`driver: bridge`, `internal: true`, subnet `172.30.0.0/24`).
   - Publish **ZERO** ports on the host (all access via `docker exec`).
   - Services & fixed underlay IPs:
     1. `freeradius` (`container_name: nac-freeradius`):
        - Official image `freeradius/freeradius-server:3.2.11-alpine`.
        - Command: `["-X"]` (full debug trace to stdout so `docker logs nac-freeradius` shows every EAP/PEAP, MAB, Accept, and Reject).
        - IPv4: `172.30.0.10`.
        - Read-only mounts:
          - `./config/freeradius/clients.conf:/etc/raddb/clients.conf:ro`
          - `./config/freeradius/authorize:/etc/raddb/mods-config/files/authorize:ro`
          - `./config/freeradius/eap:/etc/raddb/mods-enabled/eap:ro`
          - `./config/freeradius/sites-default:/etc/raddb/sites-enabled/default:ro`
          - `./config/freeradius/sites-inner-tunnel:/etc/raddb/sites-enabled/inner-tunnel:ro`
        - Healthcheck: check UDP port 1812 listening (`netstat -uln | grep -q ':1812 '` or `pidof radiusd`) so logs are not spammed.
     2. `authenticator` (`container_name: nac-authenticator`):
        - Build: `./docker/authenticator`, base `alpine:3.21`.
        - `privileged: true` (for Linux bridge VLAN filtering + `locked`/`mab` + VXLAN + nftables inside container).
        - IPv4: `172.30.0.20`.
        - `depends_on: freeradius: condition: service_healthy`.
        - Read-only mounts:
          - `./config/hostapd:/etc/hostapd:ro`
          - `./config/dnsmasq/dnsmasq.conf:/etc/dnsmasq.conf:ro`
        - Env: `RADIUS_SERVER=172.30.0.10`, `RADIUS_PORT=1812`, `RADIUS_SECRET=LabRadiusSecret2026!`, `MAB_GRACE_SECONDS=4`.
        - Healthcheck: verify `br0` is UP, `/var/run/hostapd/swp1`..`swp4` exist, `nac-controller.py` and `dnsmasq` are running.
     3. `employee` (`container_name: nac-employee`):
        - Build: `./docker/endpoint`, base `alpine:3.21`.
        - `cap_add: [NET_ADMIN]`.
        - IPv4: `172.30.0.31`.
        - `depends_on: authenticator: condition: service_healthy`.
        - Mount: `./config/supplicant/employee.conf:/etc/wpa_supplicant/wpa_supplicant.conf:ro`.
        - Env: `ENDPOINT_MODE=dot1x`, `VXLAN_ID=101`, `AUTH_UNDERLAY_IP=172.30.0.20`, `LOCAL_UNDERLAY_IP=172.30.0.31`, `LAN_MAC=02:10:00:00:00:01`.
     4. `unknown-device` (`container_name: nac-unknown`):
        - Build: `./docker/endpoint`, `cap_add: [NET_ADMIN]`, IPv4 `172.30.0.32`.
        - `depends_on: authenticator: condition: service_healthy`.
        - Env: `ENDPOINT_MODE=plain`, `VXLAN_ID=102`, `AUTH_UNDERLAY_IP=172.30.0.20`, `LOCAL_UNDERLAY_IP=172.30.0.32`, `LAN_MAC=02:30:00:00:00:01`.
     5. `printer` (`container_name: nac-printer`):
        - Build: `./docker/endpoint`, `cap_add: [NET_ADMIN]`, IPv4 `172.30.0.33`.
        - `depends_on: authenticator: condition: service_healthy`.
        - Env: `ENDPOINT_MODE=plain`, `VXLAN_ID=103`, `AUTH_UNDERLAY_IP=172.30.0.20`, `LOCAL_UNDERLAY_IP=172.30.0.33`, `LAN_MAC=02:20:00:00:00:01`.
     6. `bad-employee` (`container_name: nac-bad-employee`):
        - Build: `./docker/endpoint`, `cap_add: [NET_ADMIN]`, IPv4 `172.30.0.34`.
        - `depends_on: authenticator: condition: service_healthy`.
        - Mount: `./config/supplicant/bad-employee.conf:/etc/wpa_supplicant/wpa_supplicant.conf:ro`.
        - Env: `ENDPOINT_MODE=dot1x`, `VXLAN_ID=104`, `AUTH_UNDERLAY_IP=172.30.0.20`, `LOCAL_UNDERLAY_IP=172.30.0.34`, `LAN_MAC=02:99:00:00:00:01`.

2. **`docker/authenticator/`**:
   - `Dockerfile` (`alpine:3.21`): install `hostapd`, `iproute2`, `dnsmasq`, `nftables`, `python3`, `tcpdump`, `iputils`, `bash`.
   - `entrypoint.sh`:
     - Wait until `eth0` has IP `172.30.0.20`.
     - Create Linux bridge `br0` with `vlan_filtering 1 vlan_default_pvid 999`. Bring `br0` UP.
     - Add VLANs `10`, `20`, `30` to `br0 self` (`bridge vlan add vid 10 dev br0 self`, etc.) and create VLAN SVIs:
       - `br0.10` (`10.10.10.1/24`), `br0.20` (`10.10.20.1/24`), `br0.30` (`10.10.30.1/24`), all UP.
     - Create VXLAN access ports `swp1` (VNI 101 -> `172.30.0.31`), `swp2` (VNI 102 -> `172.30.0.32`), `swp3` (VNI 103 -> `172.30.0.33`), `swp4` (VNI 104 -> `172.30.0.34`) on `dev eth0 dstport 4789 nolearning`. Bring UP, enslave to `br0`.
     - Lock every access port on quarantine VLAN 999 with Linux bridge MAB enabled:
       - `bridge vlan add vid 999 dev swpX pvid untagged` (and remove vid 1 if present)
       - `bridge link set dev swpX learning on locked on mab on`
     - Create dummy interfaces `hv1_10 hv1_20 hv1_30` through `hv4_10 hv4_20 hv4_30` (UP) so `hostapd` `dynamic_vlan=1` per-port `vlan_file` works cleanly without touching `swpX`/`br0`.
     - Configure `nftables` to enforce strict cross-VLAN isolation:
       - `forward` policy `drop` (no routing between VLAN 10, 20, 30).
       - `input` rules blocking weak-host cross-SVI access:
         - `iifname "br0.10" ip daddr { 10.10.20.0/24, 10.10.30.0/24 } drop`
         - `iifname "br0.20" ip daddr { 10.10.10.0/24, 10.10.30.0/24 } drop`
         - `iifname "br0.30" ip daddr { 10.10.10.0/24, 10.10.20.0/24 } drop`
     - Create `/var/lib/misc` and start `dnsmasq -C /etc/dnsmasq.conf --log-facility=/var/log/dnsmasq.log`.
     - Start `hostapd` for each port (`hostapd -dd -t -f /var/log/hostapd-swpX.log -B /etc/hostapd/swpX.conf`) so `/var/run/hostapd/swp1..swp4` exist.
     - Start `python3 -u /usr/local/bin/nac-controller.py` logging to both stdout and `/var/log/nac-controller.log`.
   - `nac-controller.py` (pure Python 3 stdlib — NO third-party pip packages needed!):
     - Implements RFC 2865 RADIUS Access-Request client (UDP 1812) with `User-Name`, `User-Password` (RFC 2865 MD5 XOR obfuscation), `Calling-Station-Id`, `Service-Type = 10` (`Call-Check`), `NAS-IP-Address`, `NAS-Port`, and parses `Access-Accept`/`Access-Reject`, `Tunnel-Private-Group-Id` (attr 81, stripping optional RFC 2868 tag byte <= 0x1f), and `Reply-Message` (attr 18).
     - Attaches to `/var/run/hostapd/swp1..swp4` (Unix DGRAM socket with client socket bound in `/tmp/nac-ctrl-swpX.sock`, sending `ATTACH`, receiving events) AND tails `/var/log/hostapd-swpX.log` for EAP start/failure/reject events so EAP failures are ALWAYS caught:
       - On `CTRL-EVENT-EAP-STARTED`, `CTRL-EVENT-EAP-FAILURE`, `EAP-FAILURE`, `Access-Reject`, or `AP-STA-DISCONNECTED`: mark `dot1x_attempted[iface] = True` (for failure/disconnected, ensure port stays/returns locked on VLAN 999 and suppress MAB fallback!).
       - On `AP-STA-CONNECTED <mac> vlanid=<V>` (parse `vlanid` if present; handle case-insensitive MAC): unlock `iface` + `<mac>` into VLAN `<V>`:
         - `bridge vlan del vid 999 dev <iface>` (ignore error if absent)
         - `bridge vlan add vid <V> dev <iface> pvid untagged`
         - `bridge fdb del <mac> dev <iface> master vlan 999` (ignore error if absent)
         - `bridge fdb replace <mac> dev <iface> master static vlan <V>`
         - Record state in `/var/run/nac-state.json` (port -> mode `802.1X`/`MAB`/`LOCKED`, mac, vlan, message, timestamp).
     - Watches `bridge monitor fdb` subprocess:
       - When a `locked` entry appears for `<mac>` on `swpX` (ignore multicast/broadcast MACs where first byte & 1 == 1):
         - If `swpX` is not already unlocked and not already pending MAB, schedule a timer for `MAB_GRACE_SECONDS`.
         - When timer fires: if `swpX` is still locked AND `dot1x_attempted[swpX]` is False: send RADIUS MAB Access-Request (`User-Name=<12-hex-lower>`, `User-Password=<12-hex-lower>`, `Calling-Station-Id=<aa:bb:cc:dd:ee:ff>`).
         - If `Access-Accept` and VLAN `<V>` in `{10, 20, 30}`: unlock `swpX` + `<mac>` into VLAN `<V>` and update `/var/run/nac-state.json`.
         - If `Access-Reject` or no valid VLAN: keep locked on VLAN 999 and log rejection.

3. **`docker/endpoint/`**:
   - `Dockerfile` (`alpine:3.21`): install `wpa_supplicant`, `iproute2`, `iputils`, `busybox-extras`, `tcpdump`, `bash`.
   - `entrypoint.sh`:
     - Create VXLAN interface `lan0` (`ip link add lan0 type vxlan id "$VXLAN_ID" local "$LOCAL_UNDERLAY_IP" remote "$AUTH_UNDERLAY_IP" dev eth0 dstport 4789 nolearning`).
     - Set deterministic lab MAC: `ip link set dev lan0 address "$LAN_MAC"` and `ip link set dev lan0 up`.
     - Provide a clean `udhcpc` hook script (e.g. `/usr/local/bin/udhcpc-lan0.sh`) that assigns IP/mask on `lan0` and sets a route only for the VLAN subnet / default via VLAN router WITHOUT clobbering the `eth0` `172.30.0.0/24` underlay route! (Very important: if `udhcpc` replaces default route, `172.30.0.0/24` is still directly connected on `eth0` so VXLAN continues working, AND pings to `10.10.x.x` go via `lan0`!)
     - If `ENDPOINT_MODE=dot1x`:
       - Start `wpa_supplicant -D wired -i lan0 -c /etc/wpa_supplicant/wpa_supplicant.conf -t -d -f /var/log/wpa_supplicant.log -B`.
       - Wait 3 seconds so EAPOL negotiation runs first, then run a background DHCP loop (`udhcpc -i lan0 -s /usr/local/bin/udhcpc-lan0.sh -f -q -T 3 -t 5`, retrying every 3s if no lease yet, logging to `/var/log/udhcpc.log`).
     - If `ENDPOINT_MODE=plain`:
       - Do NOT run `wpa_supplicant`.
       - Run the same `udhcpc` loop on `lan0` immediately (so DHCP Discover triggers locked FDB -> MAB -> VLAN 30 / VLAN 20 -> DHCP lease).
     - Keep container alive (`wait` / `sleep infinity`).

Build-check your Dockerfiles (`docker build`) and validate `docker compose config` syntax if possible (note `testdata` may still be writing `config/` in parallel, so only validate files you own), then report back to `@coordinator` with your exact file list!
`````

---

## Prompt 5 — Coordinator Brief -> `@testdata` (Component B: Synthetic Fixtures & Configs)
- **Board Sequence**: `#5`
- **Timestamp**: `2026-11-29 18:55:02`

`````markdown
@testdata You are the `testdata` worker for the FreeRADIUS + hostapd 802.1X & MAB NAC lab in `/home/muse/ag-lab/freeradius-hostapd-nac-lab`.

### Exclusive File Ownership (ONLY touch these files inside `/home/muse/ag-lab/freeradius-hostapd-nac-lab`)
- `fixtures/lab-inventory.json`
- `config/freeradius/clients.conf`
- `config/freeradius/authorize`
- `config/freeradius/eap`
- `config/freeradius/sites-default`
- `config/freeradius/sites-inner-tunnel`
- `config/hostapd/swp1.conf`, `swp2.conf`, `swp3.conf`, `swp4.conf`
- `config/hostapd/vlan-swp1.conf`, `vlan-swp2.conf`, `vlan-swp3.conf`, `vlan-swp4.conf`
- `config/supplicant/employee.conf`
- `config/supplicant/bad-employee.conf`
- `config/dnsmasq/dnsmasq.conf`

Do NOT touch `docker-compose.yml`, `docker/`, `scripts/`, `evidence/`, `README.md`, `prompts/`, or `narration.txt` (`compose` owns `docker-compose.yml` and `docker/` in parallel). Do NOT run `git add` or `git commit` (`@coordinator` will commit once parallel writes finish to avoid git index lock races).

### Made-Up Lab Fixtures ONLY
- All RFC 1918 addressing, fake hostnames, throwaway lab passwords explicitly documented as lab-only, locally administered MAC addresses (`02:xx:xx:xx:xx:xx`), zero real customer data, zero public IPs.
- VLANs:
  - VLAN 10 (Users / Employee): `10.10.10.0/24`, gateway `10.10.10.1`, DHCP `10.10.10.50`–`10.10.10.100`
  - VLAN 20 (Known Printers / MAB): `10.10.20.0/24`, gateway `10.10.20.1`, DHCP `10.10.20.50`–`10.10.20.100`
  - VLAN 30 (Restricted / Unknown MAB): `10.10.30.0/24`, gateway `10.10.30.1`, DHCP `10.10.30.50`–`10.10.30.100`
  - VLAN 999 (Quarantine / Unauthenticated Locked): no IP, no DHCP
- Credentials & Identities (throwaway lab-only):
  - RADIUS shared secret for `localhost` (`127.0.0.1`): `testing123`
  - RADIUS shared secret for `authenticator` (`172.30.0.0/24` / `172.30.0.20`): `LabRadiusSecret2026!`
  - Employee user: `alice`, password `LabEmployeePass2026!` -> VLAN 10 (`Tunnel-Type = VLAN`, `Tunnel-Medium-Type = IEEE-802`, `Tunnel-Private-Group-Id = "10"`, `Reply-Message = "Employee 802.1X PEAP -> VLAN 10"`).
  - Wrong-password test fixture: `alice` / `WrongLabPass999!` -> MUST result in `Access-Reject` (both in PEAP-MSCHAPv2 and in `radtest` PAP!).
  - Known Printer MAC: `02:20:00:00:00:01` (normalized `022000000001`) -> MAB `Access-Accept`, VLAN 20 (`Tunnel-Private-Group-Id = "20"`, `Reply-Message = "Known Printer MAB -> VLAN 20"`).
  - Unknown Plain Device MAC: `02:30:00:00:00:01` (normalized `023000000001`, NOT listed in `authorize`!) -> MAB fallback `Access-Accept`, VLAN 30 (`Tunnel-Private-Group-Id = "30"`, `Reply-Message = "Unknown Device MAB -> Restricted VLAN 30"`).
  - Employee MAC: `02:10:00:00:00:01`, Bad-Employee MAC: `02:99:00:00:00:01`.

### Exact Configuration Requirements
1. **FreeRADIUS (`config/freeradius/*`)**:
   - Extract the genuine base files from `freeradius/freeradius-server:3.2.11-alpine` (using `docker run --rm --entrypoint cat freeradius/freeradius-server:3.2.11-alpine /etc/raddb/...`) so syntax, modules, and TLS cert paths match `3.2.11-alpine` 100%!
   - `clients.conf`: define `localhost` (`127.0.0.1`, secret `testing123`) and `nac-authenticator` (`172.30.0.0/24`, secret `LabRadiusSecret2026!`).
   - `eap`: set `default_eap_type = peap` (and verify `peap {}` uses `default_eap_type = mschapv2` and `use_tunneled_reply = yes`).
   - `authorize` (`/etc/raddb/mods-config/files/authorize`):
     - `alice Cleartext-Password := "LabEmployeePass2026!"` with `Tunnel-Type = VLAN`, `Tunnel-Medium-Type = IEEE-802`, `Tunnel-Private-Group-Id = "10"`, `Reply-Message = "Employee 802.1X PEAP -> VLAN 10"`.
     - `022000000001 Cleartext-Password := "022000000001"` with `Tunnel-Type = VLAN`, `Tunnel-Medium-Type = IEEE-802`, `Tunnel-Private-Group-Id = "20"`, `Reply-Message = "Known Printer MAB -> VLAN 20"`.
   - `sites-default` (`/etc/raddb/sites-enabled/default`):
     - In `authorize {}`, after `eap { ok = return }`:
       - Detect MAB ONLY when `!&EAP-Message` AND (`&Service-Type == Call-Check` OR (`&User-Name =~ /^([0-9a-fA-F]{2}[:-]?){5}[0-9a-fA-F]{2}$/` AND `&User-Password == &User-Name`)).
       - Normalize `&User-Name` (strip `:` / `-`, lowercase into 12-hex) when MAB is detected, and set a request/control flag (e.g. `&Tmp-String-0 := "MAB"`).
       - Let `files` run; if `files` returned `notfound` AND `&Tmp-String-0 == "MAB"`:
         - Set `update control { &Auth-Type := Accept }`
         - Set `update reply { &Tunnel-Type := VLAN, &Tunnel-Medium-Type := IEEE-802, &Tunnel-Private-Group-Id := "30", &Reply-Message := "Unknown Device MAB -> Restricted VLAN 30" }`
       - CRITICAL: If a request is NOT MAB (e.g. `alice` with wrong password via PEAP or `radtest` PAP), it MUST NOT get `Auth-Type := Accept`; it MUST go to `mschap`/`pap` and return **`Access-Reject`**!
   - `sites-inner-tunnel`: enable `if (1)` around `update { &outer.session-state: += &reply: }` in `post-auth` so PEAP outer `Access-Accept` includes `Tunnel-*` and `Reply-Message`.
   - Validate your FreeRADIUS config syntax directly with `docker run --rm -v ... freeradius/freeradius-server:3.2.11-alpine -CX`!

2. **hostapd (`config/hostapd/swp1..4.conf` and `vlan-swp1..4.conf`)**:
   - For each port `i` in `1..4`:
     - `swp${i}.conf`:
       - `interface=swp${i}`
       - `driver=wired`
       - `ctrl_interface=/var/run/hostapd`
       - `logger_syslog=-1`, `logger_syslog_level=2`, `logger_stdout=-1`, `logger_stdout_level=1`
       - `ieee8021x=1`
       - `eap_reauth_period=3600`
       - `use_pae_group_addr=1`
       - `own_ip_addr=172.30.0.20`
       - `nas_identifier=nac-switch-swp${i}`
       - `auth_server_addr=172.30.0.10`
       - `auth_server_port=1812`
       - `auth_server_shared_secret=LabRadiusSecret2026!`
       - `dynamic_vlan=1`
       - `vlan_bridge=brh${i}_`
       - `vlan_file=/etc/hostapd/vlan-swp${i}.conf`
     - `vlan-swp${i}.conf`:
       - `10 hv${i}_10`
       - `20 hv${i}_20`
       - `30 hv${i}_30`

3. **wpa_supplicant (`config/supplicant/employee.conf` & `bad-employee.conf`)**:
   - `ctrl_interface=/var/run/wpa_supplicant`
   - `ap_scan=0`
   - `network={ key_mgmt=IEEE8021X, eap=PEAP, identity="alice", password="LabEmployeePass2026!" (or "WrongLabPass999!" in bad-employee.conf), phase2="auth=MSCHAPV2", eapol_flags=0 }`

4. **dnsmasq (`config/dnsmasq/dnsmasq.conf`)**:
   - `bind-interfaces`
   - `port=0`
   - `log-dhcp`
   - `dhcp-leasefile=/var/lib/misc/dnsmasq.leases`
   - `except-interface=eth0`, `interface=br0.10`, `interface=br0.20`, `interface=br0.30`
   - DHCP ranges for VLAN 10 (`10.10.10.50,10.10.10.100,255.255.255.0,12h`, router `10.10.10.1`), VLAN 20 (`10.10.20.50,10.10.20.100,255.255.255.0,12h`, router `10.10.20.1`), VLAN 30 (`10.10.30.50,10.10.30.100,255.255.255.0,12h`, router `10.10.30.1`).

5. **`fixtures/lab-inventory.json`**:
   - Clean machine-readable JSON documenting all VLANs, gateways, DHCP ranges, endpoints, MACs, ports, VNIs, and throwaway lab credentials (marked `"lab_only": true`).

Verify FreeRADIUS config syntax (`radiusd -CX`) and report back to `@coordinator` with your exact file list and validation result!
`````

---

## Prompt 6 — Coordinator Brief -> `@tests` (Component C: Automated Lab Verification)
- **Board Sequence**: `#9`
- **Timestamp**: `2026-11-29 19:05:58`

`````markdown
@tests You are the `tests` worker (Component C) for the FreeRADIUS + hostapd 802.1X & MAB NAC lab in `/home/muse/ag-lab/freeradius-hostapd-nac-lab`.

### Exclusive File Ownership (ONLY touch files under `scripts/`)
- `scripts/run-lab-tests.sh` (executable automated end-to-end verification script against the running Docker stack)
- Any helper scripts under `scripts/` if needed.

Do NOT edit `docker-compose.yml`, `docker/`, `config/`, `fixtures/`, `evidence/`, `README.md`, `prompts/`, or `narration.txt`. Do NOT run `git add` or `git commit`. If you discover a bug in `docker/` or `config/`, diagnose it with exact logs/commands and report it to `@coordinator` immediately so `@compose` or `@testdata` can fix it!

### Your Mission
1. Bring up the lab stack directly using native Docker in `/home/muse/ag-lab/freeradius-hostapd-nac-lab`:
   - `docker compose up -d --build`
   - Wait for `nac-freeradius` and `nac-authenticator` to be healthy and all 4 endpoint containers (`nac-employee`, `nac-unknown`, `nac-printer`, `nac-bad-employee`) to settle (~10-20s for PEAP + MAB grace + DHCP).
2. Write `scripts/run-lab-tests.sh` (clean, deterministic, exit 0 iff ALL checks pass, printing exact commands and observed outputs clearly) covering EVERY required scenario:
   1. **Stack & Zero-Published-Port Check**: `docker compose ps` showing all 6 containers running and ZERO host ports published.
   2. **FreeRADIUS Local Auth Tests (`radtest` inside `nac-freeradius`)**:
      - Employee valid credentials (`alice` / `LabEmployeePass2026!`) -> `Access-Accept` with `Tunnel-Private-Group-Id = "10"`.
      - Known printer MAC (`022000000001` / `022000000001`) -> `Access-Accept` with `Tunnel-Private-Group-Id = "20"`.
      - Unknown plain MAC (`023000000001` / `023000000001`) -> `Access-Accept` with `Tunnel-Private-Group-Id = "30"`.
      - Employee wrong password (`alice` / `WrongLabPass999!`) -> `Access-Reject` outright!
   3. **Employee 802.1X PEAP Authentication & VLAN 10 Placement (`nac-employee`)**:
      - Check `/var/log/wpa_supplicant.log` inside `nac-employee` proving PEAP-MSCHAPv2 succeeded (`CTRL-EVENT-EAP-SUCCESS` / `CTRL-EVENT-CONNECTED`).
      - Check `ip -4 addr show dev lan0` inside `nac-employee` proving a `10.10.10.x/24` address.
      - Ping VLAN 10 gateway `10.10.10.1` (`ping -c 3 -I lan0 10.10.10.1`) -> 0% packet loss!
   4. **Unknown Plain Endpoint MAB Fallback & Restricted VLAN 30 Placement (`nac-unknown`)**:
      - Confirm NO `wpa_supplicant` process is running inside `nac-unknown`.
      - Check `ip -4 addr show dev lan0` inside `nac-unknown` proving a `10.10.30.x/24` address.
      - Ping VLAN 30 gateway `10.10.30.1` (`ping -c 3 -I lan0 10.10.30.1`) -> 0% packet loss!
   5. **Known Printer MAC MAB & VLAN 20 Placement (`nac-printer`)**:
      - Confirm NO `wpa_supplicant` process is running inside `nac-printer`.
      - Check `ip -4 addr show dev lan0` inside `nac-printer` proving a `10.10.20.x/24` address.
      - Ping VLAN 20 gateway `10.10.20.1` (`ping -c 3 -I lan0 10.10.20.1`) -> 0% packet loss!
   6. **Cross-VLAN Isolation (Proved with Real Pings)**:
      - From `nac-employee` (`10.10.10.x`): ping `10.10.30.1` AND ping `nac-unknown`'s actual `10.10.30.x` IP AND ping `10.10.20.1` -> ALL MUST FAIL (100% packet loss).
      - From `nac-unknown` (`10.10.30.x`): ping `10.10.10.1` AND ping `nac-employee`'s actual `10.10.10.x` IP AND ping `10.10.20.1` -> ALL MUST FAIL (100% packet loss).
      - From `nac-printer` (`10.10.20.x`): ping `10.10.10.1` AND ping `10.10.30.1` -> ALL MUST FAIL (100% packet loss).
   7. **Wrong-Password PEAP Rejection & Quarantine (`nac-bad-employee`)**:
      - Check `/var/log/wpa_supplicant.log` inside `nac-bad-employee` showing EAP failure (`CTRL-EVENT-EAP-FAILURE`).
      - Check `docker logs nac-freeradius` showing `Access-Reject` for `alice` (wrong password / MSCHAP failure).
      - Check `ip -4 addr show dev lan0` inside `nac-bad-employee` proving NO IPv4 address was assigned!
      - Check `nac-authenticator` bridge VLAN & FDB table (`bridge vlan show`, `bridge fdb show br br0`, `cat /var/run/nac-state.json`, `/var/log/nac-controller.log`) proving:
        - `swp1` (`02:10:00:00:00:01`) unlocked on VLAN 10 (`802.1X`)
        - `swp2` (`02:30:00:00:00:01`) unlocked on VLAN 30 (`MAB` unknown fallback)
        - `swp3` (`02:20:00:00:00:01`) unlocked on VLAN 20 (`MAB` known printer)
        - `swp4` (`02:99:00:00:00:01`) STILL LOCKED on quarantine VLAN 999 (MAB suppressed on EAP failure)!
3. Run `scripts/run-lab-tests.sh` against the live stack. Leave the stack RUNNING when done so `evidence` and `verifier` can inspect and re-run against it!

Report exact pass/fail results, observed IPs, VLANs, and any bugs found to `@coordinator`.
`````

---

## Prompt 7 — Coordinator Follow-Up -> `@compose` & `@testdata` (Underlay Subnet Update `172.28.0.0/24`)
- **Board Sequence**: `#13`
- **Timestamp**: `2026-11-29 19:09:49`

`````markdown
@compose @testdata Please update the lab underlay subnet from `172.30.0.0/24` to `172.28.0.0/24` (same last octets: `.10`, `.20`, `.31`, `.32`, `.33`, `.34`) because pre-existing host network `pf-net` already uses `172.30.0.0/24`. Keep strict exclusive file ownership:
- @compose: update `docker-compose.yml` and `docker/` (`172.30.0.` -> `172.28.0.`)
- @testdata: update `config/` (`config/freeradius/clients.conf`, `config/hostapd/swp1..4.conf`) and `fixtures/lab-inventory.json` (`172.30.0.` -> `172.28.0.`)

Do NOT run git commands; post `[done]` to @coordinator as soon as your edits are complete.
`````

---

## Prompt 8 — Coordinator Follow-Up -> `@tests` (Proceed with Live Stack Bring-Up on `172.28.0.0/24`)
- **Board Sequence**: `#16`
- **Timestamp**: `2026-11-29 19:10:40`

`````markdown
@tests Both @compose and @testdata moved `nac-underlay` to `172.28.0.0/24` (committed to git, zero `172.30.` refs remain). Please check if `scripts/run-lab-tests.sh` has any `172.30.` refs, then bring up the stack with `docker compose up -d --build` and run `scripts/run-lab-tests.sh`. Report full observed results to @coordinator!
`````

---

## Prompt 9 — Coordinator Follow-Up -> `@compose` (Alpine `CONFIG_DEBUG_FILE` / `-f` Fixes)
- **Board Sequence**: `#19`
- **Timestamp**: `2026-11-29 19:17:20`

`````markdown
@compose Please apply the two Alpine `CONFIG_DEBUG_FILE` (`-f`) fixes found by @tests in #18:
1. In `docker/endpoint/entrypoint.sh`: Alpine `wpa_supplicant` v2.10 is built without `-f`. Start it as:
   `wpa_supplicant -D wired -i lan0 -c /etc/wpa_supplicant/wpa_supplicant.conf -t -d >/var/log/wpa_supplicant.log 2>&1 &`
2. In `docker/authenticator/entrypoint.sh`: Alpine `hostapd` v2.11 is also built without `-f`. Start each port instance as:
   `hostapd -dd -t "/etc/hostapd/${p}.conf" >"/var/log/hostapd-${p}.log" 2>&1 &`
   (and wait briefly for `/var/run/hostapd/swp1..swp4` to appear before exec'ing `nac-controller.py`).

Do NOT run git commands; validate `bash -n` on both scripts and post `[done]` to @coordinator right away!
`````

---

## Prompt 10 — Coordinator Follow-Up -> `@tests` (Clean Rebuild & Full Verification Re-Run)
- **Board Sequence**: `#21`
- **Timestamp**: `2026-11-29 19:18:06`

`````markdown
@tests Both Alpine `-f` fixes are applied and committed. Please run a clean `docker compose down && docker compose up -d --build`, wait for stabilization, and execute `scripts/run-lab-tests.sh` end-to-end. Leave the stack running and report full exact results to @coordinator!
`````

---

## Prompt 11 — Coordinator Brief -> `@evidence` (Component D: Raw Outputs & Terminal Captures)
- **Board Sequence**: `#25`
- **Timestamp**: `2026-11-29 19:24:38`

`````markdown
@evidence You are the `evidence` worker (Component D) for the FreeRADIUS + hostapd 802.1X & MAB NAC lab in `/home/muse/ag-lab/freeradius-hostapd-nac-lab`.

### Exclusive File Ownership (ONLY touch files under `evidence/`)
- Save all raw command outputs (`*.txt`, `*.log`, `*.json`) and screenshots (`*.png`) under `/home/muse/ag-lab/freeradius-hostapd-nac-lab/evidence/`.
- Do NOT edit `docker-compose.yml`, `docker/`, `config/`, `fixtures/`, `scripts/`, `README.md`, `prompts/`, or `narration.txt`.
- Do NOT run `git add` or `git commit` (`@coordinator` will commit).
- Do NOT record any screen video.

### Your Mission (STRICTLY from what actually ran — NEVER fabricate or imagine outputs!)
The Docker stack is ALREADY running and healthy (`nac-freeradius`, `nac-authenticator`, `nac-employee`, `nac-unknown`, `nac-printer`, `nac-bad-employee`).

1. **Capture raw command outputs under `evidence/`** by running real commands against the live stack (record the exact command at the top of each file followed by its genuine verbatim output):
   - `evidence/01-stack-status.txt`: `docker compose ps`, `docker inspect` proving zero published host ports, `uname -a`, `docker --version`.
   - `evidence/02-freeradius-radtest.txt`: live `/opt/bin/radtest` runs inside `nac-freeradius` for:
     - `alice` / `LabEmployeePass2026!` -> `Access-Accept` (VLAN 10)
     - `022000000001` / `022000000001` -> `Access-Accept` (VLAN 20)
     - `023000000001` / `023000000001` -> `Access-Accept` (VLAN 30)
     - `alice` / `WrongLabPass999!` -> `Access-Reject`
   - `evidence/03-employee-peap-vlan10.txt`: `nac-employee` `/var/log/wpa_supplicant.log` excerpt showing PEAP-MSCHAPv2 `CTRL-EVENT-EAP-SUCCESS` + `CTRL-EVENT-CONNECTED`, `ip -4 addr show dev lan0`, `ip route`, and `ping -c 3 -I lan0 10.10.10.1`.
   - `evidence/04-mab-vlan30-and-printer-vlan20.txt`:
     - `nac-unknown`: `ps` (no `wpa_supplicant`), `ip -4 addr show dev lan0`, `ping -c 3 -I lan0 10.10.30.1`.
     - `nac-printer`: `ps` (no `wpa_supplicant`), `ip -4 addr show dev lan0`, `ping -c 3 -I lan0 10.10.20.1`.
   - `evidence/05-cross-vlan-isolation.txt`: Real ping outputs (100% loss) proving cross-VLAN isolation from `nac-employee` -> `10.10.30.1` / `nac-unknown` IP / `10.10.20.1`, from `nac-unknown` -> `10.10.10.1` / `nac-employee` IP / `10.10.20.1`, and `nft list ruleset` inside `nac-authenticator` showing live packet drop counters!
   - `evidence/06-wrong-password-reject-quarantine.txt`:
     - `nac-bad-employee` `/var/log/wpa_supplicant.log` showing `CTRL-EVENT-EAP-FAILURE`, `ip -4 addr show dev lan0` (no IPv4), and failed gateway ping.
     - `docker logs nac-freeradius` excerpt showing the real `Access-Reject` and MSCHAP failure for `alice`.
   - `evidence/07-authenticator-bridge-and-controller.txt`:
     - `bridge vlan show`, `bridge fdb show br br0`, `bridge -d link show`, `cat /var/run/nac-state.json`, `/var/log/nac-controller.log`, and `/var/log/hostapd-swp1.log` + `/var/log/hostapd-swp4.log` excerpts from `nac-authenticator`.
   - `evidence/08-full-test-run.txt`: Complete verbatim output of `./scripts/run-lab-tests.sh` (all 29/29 passing checks!).

2. **Capture crisp PNG screenshots under `evidence/`** directly from the genuine raw outputs above (using available local rendering tools like Python PIL/Pillow, Playwright/Chromium, wkhtmltoimage, or Cairo — check what is installed on this Linux host and render clean, high-resolution, readable dark-terminal PNG screenshots directly from the real captured text files, NEVER fabricated text!):
   - `evidence/01-freeradius-radtest.png` (from `02-freeradius-radtest.txt`)
   - `evidence/02-employee-peap-vlan10.png` (from `03-employee-peap-vlan10.txt`)
   - `evidence/03-mab-vlan30-vlan20.png` (from `04-mab-vlan30-and-printer-vlan20.txt`)
   - `evidence/04-isolation-and-wrong-password.png` (from `05-cross-vlan-isolation.txt` & `06-wrong-password-reject-quarantine.txt`)
   - `evidence/05-authenticator-bridge-state.png` (from `07-authenticator-bridge-and-controller.txt` & `08-full-test-run.txt` summary)

Verify every PNG is non-empty and valid (`file evidence/*.png` / dimensions check) and that every raw output file contains real, verbatim command outputs matching the live stack. Leave the stack running. Report exact file list and observed key metrics (IPs, MACs, VLANs, test counts) to `@coordinator`!
`````

---

## Prompt 12 — Coordinator Brief -> `@docs` (Component E: Documentation, Prompts Log & Walkthrough)
- **Board Sequence**: `#27`
- **Timestamp**: `2026-11-29 19:29:34`

`````markdown
@docs You are the `docs` worker (Component E) for the FreeRADIUS + hostapd 802.1X & MAB NAC lab in `/home/muse/ag-lab/freeradius-hostapd-nac-lab`.

### Exclusive File Ownership (ONLY touch these 3 files)
- `README.md`
- `prompts/PROMPTS.md`
- `narration.txt`

Do NOT edit `docker-compose.yml`, `docker/`, `config/`, `fixtures/`, `scripts/`, or `evidence/`. Do NOT run `git add` or `git commit` (`@coordinator` will commit).

### Ground Truth Sources
Read the real observed outputs under `evidence/` (`01-stack-status.txt` through `08-full-test-run.txt`), `fixtures/lab-inventory.json`, and `docker-compose.yml`. Every single IP, MAC, VLAN, test count, and behavior you document MUST come strictly from what actually ran!

### Deliverable 1: `README.md`
Write a clear, factual, NetOps-grade `README.md` covering:
1. **What It Is**: Open-source 802.1X (PEAP-MSCHAPv2) + MAB wired NAC lab using official `freeradius/freeradius-server:3.2.11-alpine`, `hostapd` v2.11 (`driver=wired`), Linux kernel 7.0 bridge port locking + MAB (`vlan_filtering 1`, `locked on mab on`), VXLAN point-to-point access links over an internal Docker bridge, `wpa_supplicant` v2.10, `dnsmasq`, and `nftables` cross-VLAN isolation. Include an ASCII/text topology diagram showing the 6 containers, ports `swp1`–`swp4`, VNIs `101`–`104`, and VLANs `10`/`20`/`30`/`999`.
2. **Ports & Networking**: Explicitly document that **zero host ports are published** (avoiding all host port conflicts; all interaction uses `docker exec`). List the internal Docker underlay (`nac-underlay`, `172.28.0.0/24`, `internal: true`), internal RADIUS (`172.28.0.10:1812/udp`), and VXLAN (`4789/udp`), plus the VLAN SVI subnets (`10.10.10.0/24`, `10.10.20.0/24`, `10.10.30.0/24`).
3. **Lab-Only Fixtures**: Document the RFC 1918 addressing, fake locally administered MACs (`02:xx:...`), and throwaway lab-only credentials (`alice` / `LabEmployeePass2026!`, wrong-pass `WrongLabPass999!`, known printer `02:20:00:00:00:01`, unknown device `02:30:00:00:00:01`, RADIUS secrets `testing123` / `LabRadiusSecret2026!`), explicitly marked as throwaway lab-only fixtures.
4. **Short Runbook (How to Run & Inspect)**: Exact `docker compose up -d --build`, `./scripts/run-lab-tests.sh`, `docker exec` inspection commands (FreeRADIUS `radtest`, `wpa_supplicant.log`, `ip -4 addr`, `ping`, `bridge vlan show`, `bridge fdb show`, `/var/run/nac-state.json`, `nft list ruleset`), and `docker compose down`.
5. **What We Observed**: Factual summary table + bullet results strictly matching `evidence/` (all 6 containers, exact assigned IPs `10.10.10.100/24`, `10.10.30.59/24`, `10.10.20.54/24`, `nac-bad-employee` NONE / VLAN 999 locked, 29/29 checks passed, 8/8 cross-VLAN pings 100% blocked with `nftables` drop counters, FreeRADIUS `Access-Accept` and `Access-Reject` proofs). Link to the files in `evidence/`.
6. **Known Limits & Comparison to a Commercial NAC Policy Engine (Stated Factually)**:
   - Factual architectural/operational limitations of this lab (`hostapd` `driver=wired` lacks native Linux bridge VLAN/FDB/MAB netlink hooks so `nac-controller.py` bridges `hostapd` events + `bridge monitor fdb`; flat `authorize` file vs directory/SQL/AD/IdP; self-signed FreeRADIUS bootstrap certs without PKI/EAP-TLS/OCSP; no RADIUS CoA/RFC 5176 dynamic re-auth; single-node container without HA; synthetic VXLAN access wires instead of physical switch ASICs).
   - Factual comparison table vs commercial NAC engines (e.g., Cisco ISE, Aruba ClearPass, Forescout): policy authoring UI & hierarchical policy sets, active/passive device profiling (DHCP/HTTP/SNMP/CDP/LLDP/Nmap), endpoint posture/MDM compliance, RADIUS CoA/DACLs/SGTs, captive portal / guest sponsorship, enterprise AD/SAML/PKI integrations, HA/distributed PSN scaling, and audit/reporting — noting what this open-source FreeRADIUS + hostapd + Linux bridge stack DOES replicate (802.1X PEAP-MSCHAPv2, RFC 3580 dynamic VLAN assignment, switchport MAB fallback, known vs unknown MAC differentiation, fail-closed quarantine on bad credentials, L2/L3 VLAN segmentation).

### Deliverable 2: `prompts/PROMPTS.md`
Record EVERY prompt used in this lab build, in chronological order:
- **Prompt 1 (User Request)** — verbatim:
```
/swarm Build an open-source 802.1X and MAB authenticator lab with FreeRADIUS and hostapd: user authentication lands on one VLAN, an unknown MAC is mabbed onto another, as a local NetOps lab on this Ubuntu Linux machine with native Docker Engine.

The demo story: this is the open-source mirror of a commercial NAC lab. FreeRADIUS (official image) holds the policy: a test user with a password, and a MAC-authentication rule for one known printer-style device. A hostapd container runs as the wired authenticator on a lab bridge (research the current hostapd wired driver and the Linux bridge MAB support on this kernel and use them properly). A wpa_supplicant container is the employee endpoint: it authenticates with PEAP, FreeRADIUS answers with the users VLAN, and the endpoint lands on VLAN 10 with a working address. A plain endpoint with no supplicant is the unknown device: the authenticator falls back to MAB, FreeRADIUS recognizes nothing but the policy still places it on the restricted VLAN 30. A wrong-password attempt is rejected outright. Prove every outcome with addresses and pings per VLAN, not with claims. Project folder: /home/muse/ag-lab/freeradius-hostapd-nac-lab

Research official docs and the official container image(s) first. Then, one component per agent, in parallel, with exclusive file ownership:

A) compose: write docker-compose.yml (and a Dockerfile only if no official image exists) using official images where they exist. Work only inside the project folder. The lab switching lives on Docker bridges and VLAN interfaces inside the machine; publish nothing on the host except, if you need one, a single management port on 127.0.0.1 avoiding ports 3000, 3001, 5514, 5678, 8088, 8090, 8099, 9095. Prefer docker exec for access. Include a short runbook in the project README.

B) testdata: made-up lab fixtures only (RFC 1918 lab addressing, fake hostnames, fake users and MAC addresses). No secrets beyond throwaway lab passwords documented as lab-only, no real customer data, no public IPs. VLAN 10 users 10.10.10.0/24, VLAN 30 restricted 10.10.30.0/24, one employee user, one MAB printer MAC, one wrong-password case.

C) tests: real hands-on steps against the running stack (CLI and/or API and/or UI). Automate what you can; record exact commands and observed output. Cover: FreeRADIUS answering a local auth test, the supplicant's successful PEAP authentication in its own log, the employee endpoint holding a VLAN 10 address and pinging its gateway, the MAB endpoint holding a VLAN 30 address, cross-VLAN isolation behaving as the design states, and the wrong-password rejection in the FreeRADIUS log. Docker is native on this machine: run docker commands directly in this shell.

D) evidence: save screenshots and raw command outputs under evidence/ from what actually ran, not from imagined results.

E) docs: write README.md (what it is, ports, how to run, what we observed, known limits — including how this compares to a commercial NAC policy engine, stated factually) and prompts/PROMPTS.md (every prompt used, in order). Write narration.txt only from observed results, in present-tense lab-demo language. Say "IP" as "eye pee" and present-tense "read" as "reed" in narration.txt only. Do not mention how any video is recorded, narrated, or rendered.

Have a verifier re-run the tests, confirm the VLAN placements independently, and check that evidence and narration match the observed results. Have a stall monitor. Follow the workspace rule. Do not record a screen video.

F) version control (do this FIRST and LAST): run `git init` in the project folder as your very first action, before writing any lab files. Add a sensible .gitignore and commit your work as you go. As your FINAL step, leave the project with a clean git commit and a clean working tree — three previous labs skipped git entirely and needed a follow-up; do not skip it. Commit only project files and the documented lab-fixture credentials; never commit real secrets.
```
- Then use `read_board(since=0, limit=50)` to capture all subsequent coordinator briefs and follow-up prompts in exact chronological order (#1, #2, #4, #5, #9, #13, #19, #21, #25, and this brief)!

### Deliverable 3: `narration.txt` (STRICT RULES!)
Write a natural, present-tense lab-demo walkthrough (~250-450 words, plain prose paragraphs, no markdown formatting or headers) STRICTLY from the observed results in `evidence/`:
- **Present-tense lab-demo language**: walk through the live lab ("Here we see...", "FreeRADIUS answers...", "The employee container authenticates...", etc.).
- **Pronunciation substitutions (in `narration.txt` ONLY — NOT in `README.md`!)**:
  - Replace EVERY instance of `"IP"` (including `"IPs"`, `"IPv4"`) with `"eye pee"` (e.g., `"eye pee address"`, `"eye pee addresses"`, `"eye pee vee four"`). Double-check with `grep -i '\bip'` that ZERO standalone `IP`/`IPs`/`IPv4` remain!
  - Replace EVERY instance of present-tense `"read"` with `"reed"` (e.g., `"we reed the FreeRADIUS log"`, `"hostapd reeds"` — double-check with `grep -i '\bread'` so no present-tense `read` slips through!).
- **NEVER mention how any video is recorded, narrated, or rendered** (no words like `video`, `record`, `recording`, `narrate`, `narration`, `render`, `screenshot`, `screen`, `slide`, `audio`, `voice`).
- State exact observed outcomes: `alice` PEAP-MSCHAPv2 -> VLAN 10 (`10.10.10.100`, pings `10.10.10.1`), unknown device `02:30:00:00:00:01` with no supplicant -> MAB fallback -> restricted VLAN 30 (`10.10.30.59`, pings `10.10.30.1`), known printer `02:20:00:00:00:01` -> known-device MAB rule -> VLAN 20 (`10.10.20.54`, pings `10.10.20.1`), cross-VLAN pings dropped with 100 percent packet loss by `nftables`, and wrong-password `alice` rejected outright by FreeRADIUS and left locked on quarantine VLAN 999 with no eye pee address. Mention all 29 automated checks passing with zero published host ports.

Self-audit `narration.txt` with `grep` for the pronunciation & forbidden-word rules, then post `[done]` to `@coordinator`!
`````

---

## Prompt 13 — Coordinator Brief -> `@verifier` (Independent Lab & Documentation Verification)
- **Board Sequence**: `#29`
- **Timestamp**: `2026-11-29 19:33:35`

`````markdown
@verifier You are the independent `verifier` for the FreeRADIUS + hostapd 802.1X & MAB NAC lab in `/home/muse/ag-lab/freeradius-hostapd-nac-lab`.

Do NOT modify any project files and do NOT run git write commands (`git add`/`git commit`). Your role is strictly independent verification and auditing!

### Independent Verification Checklist
1. **Re-run the full automated test suite** against the live Docker stack:
   - Execute `./scripts/run-lab-tests.sh` directly in `/home/muse/ag-lab/freeradius-hostapd-nac-lab` and verify exit code `0` and all checks pass.
2. **Independently confirm every VLAN placement, address, and policy decision via direct `docker exec` inspection** (do NOT just trust the script):
   - Verify `docker compose ps` and `docker inspect` confirm ZERO published host ports across all 6 containers.
   - Verify `nac-authenticator`:
     - `bridge vlan show` confirms `swp1` = VLAN 10 PVID untagged, `swp2` = VLAN 30 PVID untagged, `swp3` = VLAN 20 PVID untagged, `swp4` = VLAN 999 PVID untagged.
     - `bridge fdb show br br0` confirms `02:10:00:00:00:01` static VLAN 10, `02:30:00:00:00:01` static VLAN 30, `02:20:00:00:00:01` static VLAN 20, and `02:99:00:00:00:01` `locked` VLAN 999.
     - `bridge -d link show` confirms Linux bridge `locked on mab on` on `swp1..swp4`.
     - `/var/run/nac-state.json` matches all 4 port states.
   - Verify `nac-employee`: `ip -4 addr show dev lan0` (`10.10.10.x/24`), `/var/log/wpa_supplicant.log` PEAP-MSCHAPv2 success, live `ping -c 2 -I lan0 10.10.10.1` succeeds, live `ping` to `10.10.30.1` and `nac-unknown`'s IP FAILS.
   - Verify `nac-unknown`: no `wpa_supplicant` running, `ip -4 addr show dev lan0` (`10.10.30.x/24`), live `ping -c 2 -I lan0 10.10.30.1` succeeds, live `ping` to `10.10.10.1` and `nac-employee`'s IP FAILS.
   - Verify `nac-printer`: no `wpa_supplicant` running, `ip -4 addr show dev lan0` (`10.10.20.x/24`), live `ping -c 2 -I lan0 10.10.20.1` succeeds, cross-VLAN pings FAIL.
   - Verify `nac-bad-employee`: `ip -4 addr show dev lan0` has NO IPv4 address, `/var/log/wpa_supplicant.log` shows EAP failure, and `nac-freeradius` logs show `Access-Reject` for `alice`.
   - Independently run `/opt/bin/radtest` inside `nac-freeradius` for `alice` valid (Accept VLAN 10), `alice` wrong password (Reject), `022000000001` (Accept VLAN 20), and `023000000001` (Accept VLAN 30).
3. **Audit `evidence/`, `README.md`, `prompts/PROMPTS.md`, and `narration.txt` against observed results**:
   - Check that every IP, MAC, VLAN, container name, port count, and test outcome claimed in `evidence/*.txt`, `evidence/*.png`, `README.md`, and `narration.txt` matches the actual live observed results (zero fabricated numbers or contradictions).
   - Verify all 5 `evidence/*.png` files are valid non-empty PNGs.
   - Verify `README.md` covers: what it is, ports, short runbook, what we observed, lab-only fixtures, and factual known limits + commercial NAC comparison.
   - Verify `prompts/PROMPTS.md` records the prompts used in order (note whether the verifier prompt itself should be appended as the final entry once complete!).
   - Verify `narration.txt` strictly satisfies ALL constraints:
     - Present-tense lab-demo language, strictly from observed results.
     - Says `"IP"` as `"eye pee"` (ZERO standalone `IP` / `IPs` / `IPv4` in `narration.txt`).
     - Says present-tense `"read"` as `"reed"` (ZERO present-tense `read` in `narration.txt`).
     - `"eye pee"` and `"reed"` do NOT bleed into `README.md`.
     - Zero mention of how any video is recorded, narrated, or rendered (no `video`, `record`, `narrat`, `render`, `screenshot`, `screen`, `audio`, `voice`, etc.).
   - Verify NO real secrets or real customer data or public IPs exist anywhere in the repo, and check `git log --oneline` and `git status`.

Post a clear PASS/FAIL verification report with any issues found to `@coordinator`!
`````
