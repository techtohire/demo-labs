# FreeRADIUS + hostapd Wired 802.1X & MAB NAC Lab

An open-source, container-native wired Network Access Control (NAC) lab on Linux that mirrors a commercial switch + RADIUS policy workflow using official FreeRADIUS (`freeradius/freeradius-server:3.2.11-alpine`), `hostapd` v2.11 (`driver=wired`), Linux kernel 7.0 bridge port locking and MAB (`vlan_filtering 1`, `locked on mab on`), `wpa_supplicant` v2.10, `dnsmasq` v2.90, and `nftables` v1.1.1.

## 1. What It Is

This lab demonstrates four wired NAC outcomes end-to-end with real EAPOL frames, RADIUS exchanges, dynamic Linux bridge VLAN placement, DHCP leases, and L3 cross-VLAN isolation:

1. **Authenticated Employee (`nac-employee` / `swp1`)**: Runs `wpa_supplicant` v2.10 (`-D wired`) with **802.1X PEAP-MSCHAPv2** (`alice`). `hostapd` v2.11 proxies EAP to FreeRADIUS, which returns `Access-Accept` with RFC 3580 attributes (`Tunnel-Private-Group-Id = "10"`). The port unlocks onto **VLAN 10 (`10.10.10.0/24`)**.
2. **Unknown Plain Endpoint (`nac-unknown` / `swp2`)**: Runs **no supplicant**. Traffic hits the locked bridge port (`locked on mab on`), generating a locked FDB entry. After a 4-second EAP grace window, `nac-controller.py` performs **MAB** against FreeRADIUS. FreeRADIUS recognizes no entry for `02:30:00:00:00:01` and applies its unknown-MAB fallback rule, returning `Access-Accept` with `Tunnel-Private-Group-Id = "30"`. The port unlocks onto **Restricted VLAN 30 (`10.10.30.0/24`)**.
3. **Known Printer (`nac-printer` / `swp3`)**: Runs **no supplicant**. After MAB fallback, FreeRADIUS matches the known printer MAC (`02:20:00:00:00:01`) and returns `Access-Accept` with `Tunnel-Private-Group-Id = "20"`. The port unlocks onto **Printer VLAN 20 (`10.10.20.0/24`)**.
4. **Wrong-Password Employee (`nac-bad-employee` / `swp4`)**: Runs `wpa_supplicant` with valid user `alice` and an invalid password. FreeRADIUS rejects MS-CHAPv2 outright with `Access-Reject`. Because 802.1X EAP started and failed, MAB fallback is suppressed and the port stays **locked on Quarantine VLAN 999** with **no IPv4 address**.

### Lab Topology

All switching runs inside the `nac-authenticator` container over a VLAN-aware Linux bridge (`br0`) connected to each endpoint via dedicated point-to-point VXLAN links (`swp1`–`swp4`) over an internal Docker bridge (`nac-underlay`).

```text
                       nac-underlay (Docker internal bridge: 172.28.0.0/24)
                                      [ZERO host ports published]
                                                   |
           +---------------------------------------+---------------------------------------+
           |                                                                               |
           v                                                                               v
+-------------------------------------+                          +-------------------------------------------------+
| nac-freeradius (172.28.0.10)        |  RADIUS Auth/Acct        | nac-authenticator (172.28.0.20)                 |
| freeradius/freeradius-server:       | <------ 1812/udp ------> | Alpine 3.21 | hostapd v2.11 (driver=wired)      |
|   3.2.11-alpine                     |   (1813/udp internal)    | nac-controller.py | dnsmasq v2.90 | nftables    |
| Policy:                             |                          |                                                 |
|  - alice (PEAP)    -> VLAN 10       |                          |  SVIs (cross-VLAN dropped via nftables):        |
|  - 022000000001    -> VLAN 20 (MAB) |                          |   br0.10 = 10.10.10.1/24 (Users)                |
|  - unknown MAC     -> VLAN 30 (MAB) |                          |   br0.20 = 10.10.20.1/24 (Known Printers)       |
|  - bad password    -> Access-Reject |                          |   br0.30 = 10.10.30.1/24 (Restricted MAB)       |
+-------------------------------------+                          |   VLAN 999 = Quarantine (no SVI, no DHCP)       |
                                                                 |                                                 |
                                                                 |  Linux Bridge br0 (vlan_filtering 1, pvid 999)  |
                                                                 |   all swp* ports: learning on locked on mab on  |
                                                                 |   swp1       swp2        swp3       swp4        |
                                                                 |  VNI 101    VNI 102     VNI 103    VNI 104      |
                                                                 +----+----------+-----------+----------+----------+
                                                                      |          |           |          |
                                                       VXLAN 4789/udp |          |           |          |
                                            +-------------------------+   +------+     +-----+          +--------------------+
                                            |                             |            |                                     |
                                            v                             v            v                                     v
                              +---------------------------+ +-----------------------+ +-------------------------+ +--------------------------+
                              | nac-employee              | | nac-unknown           | | nac-printer             | | nac-bad-employee         |
                              | Underlay: 172.28.0.31     | | Underlay: 172.28.0.32 | | Underlay: 172.28.0.33   | | Underlay: 172.28.0.34    |
                              | lan0: 02:10:00:00:00:01   | | lan0: 02:30:00:00:00:01| lan0: 02:20:00:00:00:01  | | lan0: 02:99:00:00:00:01  |
                              | wpa_supplicant v2.10      | | No supplicant (plain) | | No supplicant (plain)   | | wpa_supplicant v2.10     |
                              | PEAP (alice / valid pass) | | Unknown MAC -> MAB    | | Known printer -> MAB    | | PEAP (alice / bad pass)  |
                              | -> VLAN 10                | | -> VLAN 30            | | -> VLAN 20              | | -> VLAN 999 (LOCKED)     |
                              | Observed: 10.10.10.100/24 | | Observed: 10.10.30.59 | | Observed: 10.10.20.54   | | Observed: NO IPv4        |
                              +---------------------------+ +-----------------------+ +-------------------------+ +--------------------------+
```

## 2. Ports & Networking

**Zero host ports are published** across all 6 containers (`docker inspect` confirms empty host port bindings on every container, avoiding any host port conflicts). All inspection and testing is performed via `docker exec`.

| Network / Interface | CIDR / Address | Protocol / Port | Purpose |
| --- | --- | --- | --- |
| `nac-underlay` (Docker `internal: true`) | `172.28.0.0/24` | Internal Docker bridge | Container underlay for RADIUS and VXLAN encapsulation (no host port exposure, no external egress) |
| `nac-freeradius` (`eth0`) | `172.28.0.10` | `1812/udp`, `1813/udp` (internal only) | RADIUS authentication and accounting listener |
| `nac-authenticator` (`eth0`) | `172.28.0.20` | `4789/udp` (internal only) | VXLAN endpoints for `swp1` (VNI `101`), `swp2` (VNI `102`), `swp3` (VNI `103`), `swp4` (VNI `104`) |
| `br0.10` (VLAN 10 SVI) | `10.10.10.0/24` (GW `10.10.10.1`) | DHCP `.50`–`.100` (12h) | Authenticated 802.1X employee VLAN |
| `br0.20` (VLAN 20 SVI) | `10.10.20.0/24` (GW `10.10.20.1`) | DHCP `.50`–`.100` (12h) | Known printer MAB VLAN |
| `br0.30` (VLAN 30 SVI) | `10.10.30.0/24` (GW `10.10.30.1`) | DHCP `.50`–`.100` (12h) | Unknown-device restricted MAB fallback VLAN |
| VLAN 999 (Quarantine) | None (no SVI, no DHCP) | Locked bridge port | Default PVID before auth and fail-closed state after `Access-Reject` |

Cross-VLAN isolation is enforced inside `nac-authenticator` by `nftables` (`table inet nac_isolation`):
- `forward` chain default policy is `drop` (all routed cross-VLAN traffic dropped).
- `input` chain explicitly drops traffic arriving on `br0.10`, `br0.20`, or `br0.30` destined to any other VLAN subnet's SVI address.

## 3. Lab-Only Fixtures

> **Throwaway Lab-Only Fixtures**: Every IP address (RFC 1918), locally administered MAC address (`02:xx:xx:xx:xx:xx`), username, password, and RADIUS shared secret in this repository is a synthetic throwaway fixture for local lab testing only. Do not reuse any credential or certificate in production. See [`fixtures/lab-inventory.json`](fixtures/lab-inventory.json) for the canonical machine-readable inventory.

| Fixture Type | Identifier | Credential / Value | Expected NAC Policy Outcome |
| --- | --- | --- | --- |
| Employee 802.1X User | `alice` | `LabEmployeePass2026!` | `Access-Accept` -> VLAN `10` (`10.10.10.0/24`) |
| Wrong-Password Test | `alice` | `WrongLabPass999!` | `Access-Reject` -> Locked on Quarantine VLAN `999` |
| Known Printer MAB | `02:20:00:00:00:01` (`022000000001`) | `022000000001` | `Access-Accept` -> VLAN `20` (`10.10.20.0/24`) |
| Unknown Device MAB | `02:30:00:00:00:01` (`023000000001`) | Unregistered MAC (MAB fallback) | `Access-Accept` -> Restricted VLAN `30` (`10.10.30.0/24`) |
| Employee Endpoint MAC | `nac-employee` (`swp1`, VNI `101`) | `02:10:00:00:00:01` | 802.1X PEAP-MSCHAPv2 |
| Bad-Employee Endpoint MAC | `nac-bad-employee` (`swp4`, VNI `104`) | `02:99:00:00:00:01` | 802.1X PEAP-MSCHAPv2 (fails -> MAB suppressed) |
| RADIUS Client (Localhost) | `127.0.0.1` | `testing123` | Used for local `radtest` inside `nac-freeradius` |
| RADIUS Client (Switch) | `172.28.0.0/24` (`nac-authenticator`) | `LabRadiusSecret2026!` | Used by `hostapd` and `nac-controller.py` |

## 4. Short Runbook (How to Run & Inspect)

### Prerequisites
- Linux host with native Docker Engine and Compose v2 (tested on Ubuntu 24.04, kernel `7.0.0-44-generic`, Docker `29.10.1`) supporting bridge VLAN filtering and port locking/MAB (`locked on mab on`).

### Start the Lab

```bash
cd /home/muse/ag-lab/freeradius-hostapd-nac-lab
docker compose up -d --build
```

### Run the Full Automated Verification Suite

```bash
./scripts/run-lab-tests.sh
```

The script waits for services and endpoints to settle, verifies zero published host ports, runs FreeRADIUS `radtest` checks, inspects `wpa_supplicant` logs, verifies IPv4 leases and gateway pings per VLAN, tests 8 cross-VLAN isolation ping pairs, confirms wrong-password rejection and quarantine, and checks Linux bridge VLAN/FDB state.

### Manual Inspection via `docker exec`

```bash
# 1. Check container status and confirm zero published host ports
docker compose ps
docker inspect -f '{{.Name}} -> {{json .NetworkSettings.Ports}}' \
  nac-freeradius nac-authenticator nac-employee nac-unknown nac-printer nac-bad-employee

# 2. Run local FreeRADIUS authentication tests (valid employee, known printer, unknown MAB, wrong password)
docker exec nac-freeradius /opt/bin/radtest alice LabEmployeePass2026! 127.0.0.1 0 testing123
docker exec nac-freeradius /opt/bin/radtest 022000000001 022000000001 127.0.0.1 0 testing123
docker exec nac-freeradius /opt/bin/radtest 023000000001 023000000001 127.0.0.1 0 testing123
docker exec nac-freeradius /opt/bin/radtest alice WrongLabPass999! 127.0.0.1 0 testing123

# 3. Inspect employee PEAP-MSCHAPv2 success, VLAN 10 IP, and gateway reachability
docker exec nac-employee grep -E 'CTRL-EVENT-EAP|PEAP|MSCHAPV2|CTRL-EVENT-CONNECTED' /var/log/wpa_supplicant.log | tail -n 20
docker exec nac-employee ip -4 addr show dev lan0
docker exec nac-employee ping -c 3 -I lan0 10.10.10.1

# 4. Inspect MAB endpoints (unknown -> VLAN 30, known printer -> VLAN 20)
docker exec nac-unknown ip -4 addr show dev lan0
docker exec nac-unknown ping -c 3 -I lan0 10.10.30.1
docker exec nac-printer ip -4 addr show dev lan0
docker exec nac-printer ping -c 3 -I lan0 10.10.20.1

# 5. Inspect wrong-password rejection & quarantine (no IPv4 on lan0)
docker exec nac-bad-employee grep -E 'CTRL-EVENT-EAP-FAILURE|MSCHAPV2' /var/log/wpa_supplicant.log | tail -n 15
docker exec nac-bad-employee ip -4 addr show dev lan0
docker logs nac-freeradius 2>&1 | grep -E 'Sent Access-Reject|MS-CHAP2-Response is incorrect' | tail -n 15

# 6. Inspect Linux bridge VLAN table, FDB entries, port flags, controller state, and nftables counters
docker exec nac-authenticator bridge vlan show
docker exec nac-authenticator bridge fdb show br br0
docker exec nac-authenticator bridge -d link show
docker exec nac-authenticator cat /var/run/nac-state.json
docker exec nac-authenticator nft list ruleset
```

### Tear Down the Lab

```bash
docker compose down
```

## 5. What We Observed

Every result below was captured directly from the live stack on Linux kernel `7.0.0-44-generic` with Docker `29.10.1`. All **29 of 29** automated checks in `./scripts/run-lab-tests.sh` passed (`0` failures).

### Observed Endpoint & Container Outcomes

| Container | Role / Port | Underlay IP | `lan0` MAC | Auth Method & Result | Bridge VLAN & FDB State | Observed `lan0` IPv4 | Own-VLAN Gateway Ping |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `nac-freeradius` | RADIUS Policy Server | `172.28.0.10` | — | Healthy; `1812/udp` internal only (0 host ports) | — | — | — |
| `nac-authenticator` | Switch / `hostapd` / Bridge / DHCP / `nft` | `172.28.0.20` | — | Healthy; `swp1`–`swp4` all `locked on mab on` | `br0` (`10`,`20`,`30`,`999`) | SVIs `.10.1`, `.20.1`, `.30.1` | — |
| `nac-employee` | Employee (`swp1`, VNI `101`) | `172.28.0.31` | `02:10:00:00:00:01` | 802.1X PEAP-MSCHAPv2 (`alice`) -> `Access-Accept` | VLAN `10` (`static` FDB) | `10.10.10.100/24` | `10.10.10.1` — 3/3 (0% loss) |
| `nac-unknown` | Unknown Plain Device (`swp2`, VNI `102`) | `172.28.0.32` | `02:30:00:00:00:01` | No supplicant -> MAB fallback -> `Access-Accept` | VLAN `30` (`static` FDB) | `10.10.30.59/24` | `10.10.30.1` — 3/3 (0% loss) |
| `nac-printer` | Known Printer (`swp3`, VNI `103`) | `172.28.0.33` | `02:20:00:00:00:01` | No supplicant -> Known-printer MAB -> `Access-Accept` | VLAN `20` (`static` FDB) | `10.10.20.54/24` | `10.10.20.1` — 3/3 (0% loss) |
| `nac-bad-employee` | Wrong-Password Employee (`swp4`, VNI `104`) | `172.28.0.34` | `02:99:00:00:00:01` | 802.1X PEAP (`alice` / bad pass) -> `Access-Reject` | VLAN `999` (`locked` FDB, MAB suppressed) | **NONE** | `10.10.10.1` — 0/2 (100% loss) |

### Key Verified Proofs

- **Zero Published Host Ports**: `docker inspect` confirmed `{"1812/udp":null,"1813/udp":null}` on `nac-freeradius` and `{}` on the other five containers.
- **FreeRADIUS Local `radtest` Proofs**:
  - `alice` + `LabEmployeePass2026!` -> `Access-Accept`, `Tunnel-Type:0 = VLAN`, `Tunnel-Medium-Type:0 = IEEE-802`, `Tunnel-Private-Group-Id:0 = "10"`, `Reply-Message = "Employee 802.1X PEAP -> VLAN 10"`.
  - `022000000001` -> `Access-Accept`, `Tunnel-Private-Group-Id:0 = "20"`, `Reply-Message = "Known Printer MAB -> VLAN 20"`.
  - `023000000001` -> `Access-Accept`, `Tunnel-Private-Group-Id:0 = "30"`, `Reply-Message = "Unknown Device MAB -> Restricted VLAN 30"`.
  - `alice` + `WrongLabPass999!` -> `Access-Reject` (`exit_code=1`).
- **Supplicant & Authenticator PEAP Logs**:
  - `nac-employee` `/var/log/wpa_supplicant.log` recorded `EAP-MSCHAPV2: Authentication succeeded`, `CTRL-EVENT-EAP-SUCCESS`, and `CTRL-EVENT-CONNECTED - Connection to 01:80:c2:00:00:03 completed`.
  - `nac-authenticator` `/var/log/hostapd-swp1.log` recorded `RADIUS message: code=2 (Access-Accept)`, `Attribute 81 (Tunnel-Private-Group-Id)`, `RADIUS: VLAN ID 10`, and `IEEE 802.1X: authorizing port`.
- **Cross-VLAN Isolation (8/8 Blocked)**:
  - All 8 cross-VLAN ping tests failed with **100% packet loss**: VLAN 10 -> VLAN 30 GW (`10.10.30.1`), VLAN 10 -> `nac-unknown` (`10.10.30.59`), VLAN 10 -> VLAN 20 GW (`10.10.20.1`), VLAN 30 -> VLAN 10 GW (`10.10.10.1`), VLAN 30 -> `nac-employee` (`10.10.10.100`), VLAN 30 -> VLAN 20 GW (`10.10.20.1`), VLAN 20 -> VLAN 10 GW (`10.10.10.1`), and VLAN 20 -> VLAN 30 GW (`10.10.30.1`).
  - `nft list ruleset` confirmed active drop counters on `table inet nac_isolation` (`input` rules for `br0.10`/`br0.20`/`br0.30` and `forward` chain policy `drop`).
- **Wrong-Password Rejection & Quarantine**:
  - `nac-freeradius` logs showed `mschap: ERROR: MS-CHAP2-Response is incorrect` and `Sent Access-Reject` to `172.28.0.20`.
  - `nac-bad-employee` `/var/log/wpa_supplicant.log` showed `CTRL-EVENT-EAP-FAILURE EAP authentication failed` and `ip -4 addr show dev lan0` returned empty (no IPv4 lease).
  - `bridge fdb show br br0` confirmed `02:99:00:00:00:01 dev swp4 vlan 999 locked master br0` and `/var/run/nac-state.json` recorded `"mode": "LOCKED"`, `"vlan": 999`, MAB suppressed.

### Recorded Evidence Files

- **Raw Command Outputs**:
  - [`evidence/01-stack-status.txt`](evidence/01-stack-status.txt) — kernel, Docker version, `docker compose ps`, zero-published-port inspection
  - [`evidence/02-freeradius-radtest.txt`](evidence/02-freeradius-radtest.txt) — all 4 `radtest` policy cases (`Access-Accept` VLAN 10/20/30 and `Access-Reject`)
  - [`evidence/03-employee-peap-vlan10.txt`](evidence/03-employee-peap-vlan10.txt) — `nac-employee` `wpa_supplicant.log`, `lan0` IPv4 `10.10.10.100/24`, routes, and gateway ping
  - [`evidence/04-mab-vlan30-and-printer-vlan20.txt`](evidence/04-mab-vlan30-and-printer-vlan20.txt) — `nac-unknown` (no supplicant, `10.10.30.59/24`) and `nac-printer` (no supplicant, `10.10.20.54/24`) with gateway pings
  - [`evidence/05-cross-vlan-isolation.txt`](evidence/05-cross-vlan-isolation.txt) — blocked cross-VLAN pings (100% loss) and `nft list ruleset` drop counters
  - [`evidence/06-wrong-password-reject-quarantine.txt`](evidence/06-wrong-password-reject-quarantine.txt) — `nac-bad-employee` `CTRL-EVENT-EAP-FAILURE`, empty `lan0` IPv4, failed ping, and FreeRADIUS `Access-Reject` log
  - [`evidence/07-authenticator-bridge-and-controller.txt`](evidence/07-authenticator-bridge-and-controller.txt) — `bridge vlan show`, `bridge fdb show br br0`, `bridge -d link show`, `/var/run/nac-state.json`, `/var/log/nac-controller.log`, and `hostapd` logs
  - [`evidence/08-full-test-run.txt`](evidence/08-full-test-run.txt) — complete `./scripts/run-lab-tests.sh` transcript (29 passed, 0 failed)
- **Captured Terminal Views**:
  - [`evidence/01-freeradius-radtest.png`](evidence/01-freeradius-radtest.png)
  - [`evidence/02-employee-peap-vlan10.png`](evidence/02-employee-peap-vlan10.png)
  - [`evidence/03-mab-vlan30-vlan20.png`](evidence/03-mab-vlan30-vlan20.png)
  - [`evidence/04-isolation-and-wrong-password.png`](evidence/04-isolation-and-wrong-password.png)
  - [`evidence/05-authenticator-bridge-state.png`](evidence/05-authenticator-bridge-state.png)

## 6. Known Limits & Comparison to a Commercial NAC Policy Engine

### Architectural & Operational Limits of This Lab

1. **`hostapd` `driver=wired` lacks native Linux bridge VLAN/FDB/MAB netlink hooks**: `hostapd` handles IEEE 802.1X EAPOL framing and RADIUS communication, and parses RFC 3580 `Tunnel-Private-Group-Id`, but its wired driver does not directly manipulate Linux kernel bridge `vlan` PVIDs, `locked` FDB entries, or kernel MAB events. This lab bridges that gap with `docker/authenticator/nac-controller.py`, which watches `hostapd` control sockets/logs and `bridge monitor fdb`, runs a 4-second EAP grace timer before sending RADIUS MAB requests, and applies `bridge vlan` / `bridge fdb` transitions. (Dummy interfaces `hv1_10`–`hv4_30` satisfy `hostapd`'s `dynamic_vlan=1` / `vlan_file` hooks.)
2. **Flat-file identity store (`authorize`)**: User and known-MAC policies live in a static FreeRADIUS `mods-config/files/authorize` file with cleartext lab passwords rather than an enterprise directory (Active Directory/LDAP/Kerberos), SQL database, or cloud IdP.
3. **Bootstrap TLS certificates without PKI/EAP-TLS**: FreeRADIUS uses its container-generated self-signed bootstrap certificates for the PEAP outer TLS tunnel, and `wpa_supplicant` does not pin a CA certificate. There is no enterprise CA, certificate-based EAP-TLS machine/user authentication, CRL, or OCSP validation.
4. **No RADIUS CoA / Disconnect (RFC 5176)**: Once a port is unlocked, there is no asynchronous Change of Authorization (CoA) or Disconnect-Message pipeline to dynamically bounce, re-authenticate, or quarantine an active session on threat/posture change.
5. **Single-node container deployment (no HA)**: One FreeRADIUS container and one switch/authenticator container run without clustering, active-active RADIUS load balancing, state replication, or failover.
6. **Synthetic VXLAN access links instead of physical switch ASICs**: Point-to-point VXLAN tunnels (`swp1`–`swp4`) model isolated wired access ports in software rather than physical Ethernet PHYs, hardware TCAM/ACL enforcement, PoE control, CDP/LLDP/DHCP snooping, or multi-domain (IP phone + workstation) switchport modes.

### Comparison to a Commercial NAC Policy Engine

This lab faithfully reproduces the **core network access control mechanics** of a commercial NAC deployment—IEEE 802.1X PEAP-MSCHAPv2 authentication, RFC 3580 dynamic VLAN assignment, switchport MAB fallback after EAP timeout, known vs. unknown MAC differentiation, fail-closed quarantine on rejected credentials (with MAB suppressed after EAP failure), and L2/L3 VLAN segmentation—while remaining intentionally lean compared to full enterprise platforms such as **Cisco ISE**, **HPE Aruba ClearPass**, or **Forescout**.

| Capability Area | This Open-Source Lab (FreeRADIUS + `hostapd` + Linux Bridge) | Commercial NAC Engines (e.g., Cisco ISE, Aruba ClearPass, Forescout) |
| --- | --- | --- |
| **802.1X & MAB Core Flow** | PEAP-MSCHAPv2 via `hostapd` (`driver=wired`) + Linux bridge `locked on mab on` + `nac-controller.py` MAB fallback | Full wired/wireless 802.1X (EAP-TLS, PEAP, TEAP, EAP-FAST), multi-auth/multi-domain switchport modes, native switch vendor RADIUS profiles |
| **Policy Authoring & Logic** | Flat `authorize` file + `unlang` blocks in `sites-enabled/default` managed as text config | Web GUI & API hierarchical policy sets (authentication + authorization matrices combining identity, device type, location, time, posture) |
| **Device Profiling** | Static MAC lookup in `authorize` (`022000000001` vs. unknown fallback) | Active & passive profiling (DHCP fingerprinting, HTTP User-Agent, RADIUS/SNMP/CDP/LLDP/Nmap/WMI/mDNS) with auto-maintained endpoint databases |
| **Endpoint Posture & MDM/EDR** | Not implemented | Agent/agentless posture assessment (OS patch level, disk encryption, AV/EDR health) and MDM/UEM compliance integration (Intune, Jamf, CrowdStrike) |
| **Dynamic Enforcement & CoA** | RFC 3580 dynamic VLAN assignment at auth time; static `nftables` cross-VLAN isolation | Dynamic RFC 5176 CoA / port bounce, Downloadable ACLs (dACLs), named ACLs, Cisco TrustSec SGTs, and SIEM/SOAR-triggered quarantine |
| **Guest / BYOD / Captive Portal** | Not implemented | Self-registration portals, sponsor approval workflows, BYOD onboarding (SCEP/EST certificate provisioning), URL-redirect flows |
| **Enterprise Identity & PKI** | Local cleartext `authorize` file; bootstrap self-signed PEAP server cert | Native Active Directory (Kerberos/NTLM/LDAP), SAML/OIDC cloud IdPs (Entra ID, Okta), built-in or external PKI/OCSP/CRL for EAP-TLS |
| **High Availability & Scale** | Single FreeRADIUS + single authenticator container | Distributed Policy Service Nodes (PSNs), admin/monitoring personas, active-active HA, geo-redundancy, tens to hundreds of thousands of endpoints |
| **Audit, Logging & Reporting** | Container stdout (`radiusd -X`), per-port `hostapd` logs, `/var/log/nac-controller.log`, `/var/run/nac-state.json` | Centralized live RADIUS authentication tracker, searchable historical audit trails, compliance dashboards, and syslog/SIEM connectors |
