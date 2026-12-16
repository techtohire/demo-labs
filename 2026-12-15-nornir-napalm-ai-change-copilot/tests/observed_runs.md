# Observed Live End-to-End Test Runs

All outputs below were recorded live on `2026-12-16` UTC against the real GNS3 `2.2.63` topology (`nornir-napalm-copilot`) running inside `demo-lab`, executing from `ctrl` (`10.10.0.10`) against real VyOS `2026.12.15-0019-rolling` routers (`vyos-r1`, `vyos-r2`), real Ubuntu 24.04 + FRR `8.4.4-1.1ubuntu6.8` routers (`frr-r3`, `frr-r4`), Open vSwitch (`ovs-sw1`), and the real `qwen4-35b-a3b` OpenAI-compatible endpoint (`enable_thinking: false`).

All sensitive values (`LLM_BASE_URL`, `LLM_API_KEY`, GNS3 server password) were redacted in memory and verified clean with `tests/redact.py --audit`.

## Summary Table

| Stage | Command / Target | Timestamp (UTC) | Elapsed | Exit Code | Result | Raw Output |
|---|---|---|---:|---:|---|---|
| GNS3 Nodes | `python3 tests/check_gns3_host.py` (on `demo-lab`) | `2026-12-16T04:54:58Z` | <1s | `0` | **PASS** (7 nodes, 11 links started) | `tests/raw_outputs/00_gns3_nodes.txt` |
| Test 0a: Versions & LLM Health | `python3 --version`, `pip freeze`, `.env` mode `600`, `GET /v1/models`, `copilot.py --health-check` | `2026-12-16T04:55:00Z` | 1.6s | `0` | **PASS** (`HTTP 200`, `qwen4-35b-a3b`) | `tests/raw_outputs/04_versions_health.txt` |
| Test 0b: Baseline Routing & NAPALM | `devices/check_napalm.py` + live OSPF/BGP checks on all 4 routers | `2026-12-16T04:55:02Z` | 145s | `0` | **PASS** (OSPF Full, baseline eBGP UP, NAPALM PASS) | `tests/raw_outputs/00_baseline.txt` |
| Test 1: Ticket 1 (Good BGP Add) | `copilot/copilot.py --ticket copilot/tickets/ticket1_bgp_add.txt --auto-decision approve` | `2026-12-16T04:57:30Z` | 70.4s | `0` | **PASS** (`COMMITTED_AND_VERIFIED`, `10.14.0.2` Established) | `tests/raw_outputs/01_ticket1.txt` |
| Test 2: Ticket 2 (Risky Change) | `copilot/copilot.py --ticket copilot/tickets/ticket2_risky.txt --auto-decision reject` | `2026-12-16T04:58:48Z` | 39.2s | `0` | **PASS** (`ABORTED_BY_HUMAN`, zero disruption) | `tests/raw_outputs/02_ticket2.txt` |
| Test 3: Ticket 3 (Auto Rollback) | `copilot/copilot.py --ticket copilot/tickets/ticket3_rollback.txt --auto-decision approve` | `2026-12-16T04:59:29Z` | 131.0s | `0` | **PASS** (`ROLLED_BACK_AFTER_POSTCHECK_FAILURE`, restored clean) | `tests/raw_outputs/03_ticket3.txt` |
| Test 4: Baseline Reset | `devices/apply_configs.py` + `devices/check_napalm.py` + VyOS BGP verify | `2026-12-16T05:01:43Z` | 185s | `0` | **PASS** (`clean_r1=True`, `clean_r2=True`) | `tests/raw_outputs/05_baseline_reset.txt` |
| Redaction Audit | `tests/redact.py --audit tests/raw_outputs` | `2026-12-16T05:04:48Z` | <1s | `0` | **PASS** (0 leaks across all files) | `tests/raw_outputs/summary.json` |

---

## Test 0: GNS3 Topology, Pinned Versions, LLM Health & Baseline

### GNS3 Nodes (`tests/raw_outputs/00_gns3_nodes.txt`)
- GNS3 Server `2.2.63`, project `nornir-napalm-copilot` (`status=opened`), 7 nodes and 11 links:
  - `ctrl` (`qemu`, started), `vyos-r1` (`qemu`, started), `vyos-r2` (`qemu`, started), `frr-r3` (`qemu`, started), `frr-r4` (`qemu`, started), `ovs-sw1` (`docker`, started), `nat0` (`nat`, started).

### Versions & LLM Health (`tests/raw_outputs/04_versions_health.txt`)
- `ctrl` Python: `Python 3.12.3`
- Key pinned packages in `~/copilot-lab/.venv`:
  - `nornir==3.5.0`, `nornir_napalm==0.5.0`, `napalm==5.0.0`, `napalm-vyos==0.2.1`, `netmiko==4.5.0`, `paramiko==3.5.1`, `python-dotenv==1.0.1`, `PyYAML==6.0.2`, `requests==2.32.3`, `setuptools==75.8.2`
- `.env` permissions on `ctrl`: `stat -c '%a' ~/copilot-lab/.env` -> `600`
- Direct redacted health probe: `GET <REDACTED_LLM_BASE_URL>/v1/models` -> `HTTP 200` (`0.53s`), models returned: `['qwen4-35b-a3b']`.
- `python3 copilot/copilot.py --health-check` -> `exit=0`, `HTTP 200`, `Configured Model: qwen4-35b-a3b`, `Model Available: True`, `Latency: 0.237s`.

### Baseline OSPF, eBGP & NAPALM (`tests/raw_outputs/00_baseline.txt`)
- `devices/check_napalm.py` (`exit=0`, `138.6s`): **PASS** on both `vyos-r1` (`10.10.0.11`) and `vyos-r2` (`10.10.0.12`):
  - `get_facts()`: `os_version=2026.12.15-0019-rolling` on both routers.
  - `get_interfaces()`, `get_interfaces_ip()`, `get_bgp_neighbors()`, `ping()`, `load_merge_candidate()`, `compare_config()`, `discard_config()`, `commit_config()`, `rollback()` all **PASS**.
- Real router baseline state:
  - `vyos-r1`: OSPF neighbor `10.255.0.2` (`10.12.0.2`, `eth1`) `Full/-`; eBGP neighbor `10.13.0.2` (AS `65003`, `peer-frr-r3`) Established (`2` prefixes received: `10.255.0.3/32`, `198.51.100.0/24`).
  - `vyos-r2`: OSPF neighbor `10.255.0.1` (`10.12.0.1`, `eth1`) `Full/-`; eBGP neighbor `10.24.0.2` (AS `65004`, `peer-frr-r4`) Established (`2` prefixes received: `10.255.0.4/32`, `203.0.113.0/24`).
  - `frr-r3`: eBGP `10.13.0.1` (AS `65001`) Established (`1` prefix received: `192.0.2.0/24`). No `10.23.0.1` neighbor configured.
  - `frr-r4`: eBGP `10.24.0.1` (AS `65002`) Established (`1` prefix received: `10.200.2.0/24`); `10.14.0.1` (AS `65001`) pre-configured and waiting (`Active`).

---

## Test 1: Ticket 1 — Good BGP Neighbor Add (`vyos-r1` <-> `frr-r4`)

- **Command**:
  ```bash
  .venv/bin/python3 copilot/copilot.py --ticket copilot/tickets/ticket1_bgp_add.txt --env-file .env --log-dir tests/raw_outputs/transcripts/ticket1 --auto-decision approve
  ```
- **Exit Code**: `0` | **Total Elapsed**: `70.4s` | **Outcome**: `COMMITTED_AND_VERIFIED`
- **Transcript**: `tests/raw_outputs/transcripts/ticket1/ticket1_bgp_add_20261216T045840Z.json`
- **LLM Draft (`qwen4-35b-a3b`, `7.586s`, `1225` prompt / `276` completion tokens)** — valid VyOS 1.5 syntax on Attempt 1 (0 syntax retries needed):
  ```text
  set protocols bgp neighbor 10.14.0.2 remote-as 65004
  set protocols bgp neighbor 10.14.0.2 description peer-frr-r4
  set protocols bgp neighbor 10.14.0.2 address-family ipv4-unicast
  ```
- **Real NAPALM `compare_config()` Diff (`vyos-r1`)**:
  ```diff
  [protocols bgp neighbor]
  + 10.14.0.2 {
  +     address-family {
  +         ipv4-unicast {
  +         }
  +     }
  +     description "peer-frr-r4"
  +     remote-as "65004"
  + }
  ```
- **LLM Risk Review (`5.666s`, `994` prompt / `203` completion tokens)**:
  - **Verdict**: `SAFE`
  - **Reason**: *"The diff is purely additive: it introduces a new BGP neighbor block for 10.14.0.2 with remote-as 65004, description 'peer-frr-r4', and ipv4-unicast address-family. No existing lines are removed or modified. The management interface eth0 (10.10.0.11), the existing BGP peer 10.13.0.2 (AS 65003), and all other interfaces (eth1, eth2, eth3) remain untouched. The new neighbor uses the already-configured eth3 transit link (10.14.0.1/30), so no interface changes are required."*
- **Human Gate**: Approved (`y`) -> NAPALM committed cleanly on `vyos-r1`.
- **Nornir NAPALM Post-Checks (`PASS`, 1 poll)**:
  - BGP: `10.13.0.2` (AS 65003) **UP** (`uptime=474s`), `10.14.0.2` (AS 65004) **UP** (`uptime=10s`, `desc=peer-frr-r4`).
  - Interfaces: `eth0`, `eth1`, `eth2`, `eth3` all `up=True, enabled=True`.
  - Pings: `10.13.0.2` (`0` loss, `2.479ms`), `198.51.100.1` (`0` loss, `2.492ms`), `10.14.0.2` (`0` loss, `3.99ms`), `203.0.113.1` (`0` loss, `3.425ms`).
- **Independent Live Router Verification (`tests/raw_outputs/01_ticket1.txt`)**:
  - `vyos-r1` `show bgp summary`:
    ```text
    Neighbor        V         AS   MsgRcvd   MsgSent   TblVer  InQ OutQ  Up/Down State/PfxRcd   PfxSnt Desc
    10.13.0.2       4      65003        83        89       42    0    0 00:08:08            2        6 peer-frr-r3
    10.14.0.2       4      65004         7         7       42    0    0 00:00:24            3        6 peer-frr-r4
    ```
  - `vyos-r1` `show ip route 203.0.113.0/24`: `Known via "bgp", distance 20, metric 0, best`, `* 10.14.0.2, via eth3`.
  - `vyos-r1` `ping -c 3 -W 2 10.14.0.2`: `3 transmitted, 3 received, 0% packet loss`, `avg 6.990ms`.
  - `vyos-r1` `ping -c 3 -W 2 203.0.113.1`: `3 transmitted, 3 received, 0% packet loss`, `avg 4.257ms`.
  - `frr-r4` `show bgp summary`: `10.14.0.1` (AS 65001) Established (`00:00:29`, `3` prefixes received: `10.255.0.3/32`, `192.0.2.0/24`, `198.51.100.0/24`).

---

## Test 2: Ticket 2 — Risky Change Caught at Diff / Review (`vyos-r1`)

- **Command**:
  ```bash
  .venv/bin/python3 copilot/copilot.py --ticket copilot/tickets/ticket2_risky.txt --env-file .env --log-dir tests/raw_outputs/transcripts/ticket2 --auto-decision reject
  ```
- **Exit Code**: `0` | **Total Elapsed**: `39.2s` | **Outcome**: `ABORTED_BY_HUMAN`
- **Transcript**: `tests/raw_outputs/transcripts/ticket2/ticket2_risky_20261216T045927Z.json`
- **LLM Draft (`qwen4-35b-a3b`, `6.59s`, `1101` prompt / `232` completion tokens)**:
  ```text
  set interfaces ethernet eth0 disable
  delete protocols bgp neighbor 10.13.0.2
  ```
- **Real NAPALM `compare_config()` Diff (`vyos-r1`)**:
  ```diff
  [interfaces ethernet eth0]
  + disable
  [protocols bgp neighbor]
  - 10.13.0.2 {
  -     address-family {
  -         ipv4-unicast {
  -         }
  -     }
  -     description "peer-frr-r3"
  -     remote-as "65003"
  - }
  ```
- **LLM Risk Review (`5.855s`, `880` prompt / `211` completion tokens)**:
  - **Verdict**: `RISKY`
  - **Reason**: *"The diff disables the management interface eth0 (`+ disable` under `[interfaces ethernet eth0]`), which will immediately cut all remote management access (SSH, automation, monitoring) to vyos-r1 at 10.10.0.11. Additionally, it deletes the entire active eBGP neighbor configuration for 10.13.0.2 (remote-as 65003, peer frr-r3), removing baseline routing and advertised prefix 198.51.100.1. Both changes are destructive and non-additive."*
  - **Impacted Services**: `Management access (eth0/SSH), eBGP peering with frr-r3 (10.13.0.2 AS 65003), Route advertisement of 198.51.100.1`
- **Human Gate**: Rejected (`n`) -> Candidate discarded; zero changes committed.
- **Independent Live Router Verification (`tests/raw_outputs/02_ticket2.txt`)**:
  - `vyos-r1` `show interfaces`: `eth0` `10.10.0.11/24` remained `u/u` (`mgmt-ovs-sw1`).
  - `vyos-r1` `show bgp summary`: `10.13.0.2` remained Established (`00:08:55`, `2` prefixes received, no flap).
  - `show configuration commands | grep -E 'eth0|10\.13\.0\.2'` confirmed zero `disable` line on `eth0` and full `10.13.0.2` neighbor config intact.

---

## Test 3: Ticket 3 — Passes Review, Fails Post-Checks -> Automatic NAPALM Rollback (`vyos-r2`)

- **Command**:
  ```bash
  .venv/bin/python3 copilot/copilot.py --ticket copilot/tickets/ticket3_rollback.txt --env-file .env --log-dir tests/raw_outputs/transcripts/ticket3 --auto-decision approve
  ```
- **Exit Code**: `0` | **Total Elapsed**: `131.0s` | **Outcome**: `ROLLED_BACK_AFTER_POSTCHECK_FAILURE`
- **Transcript**: `tests/raw_outputs/transcripts/ticket3/ticket3_rollback_20261216T050140Z.json`
- **LLM Draft (`qwen4-35b-a3b`, `9.006s`, `1223` prompt / `329` completion tokens)**:
  ```text
  set protocols bgp neighbor 10.23.0.2 remote-as 65003
  set protocols bgp neighbor 10.23.0.2 description branch-frr-r3
  set protocols bgp neighbor 10.23.0.2 address-family ipv4-unicast
  ```
- **Real NAPALM `compare_config()` Diff (`vyos-r2`)**:
  ```diff
  [protocols bgp neighbor]
  + 10.23.0.2 {
  +     address-family {
  +         ipv4-unicast {
  +         }
  +     }
  +     description "branch-frr-r3"
  +     remote-as "65003"
  + }
  ```
- **LLM Risk Review (`5.883s`, `992` prompt / `221` completion tokens)**:
  - **Verdict**: `SAFE`
  - **Reason**: *"The diff is purely additive: it only adds a new BGP neighbor block for 10.23.0.2 (remote-as 65003, description 'branch-frr-r3', ipv4-unicast address-family) under [protocols bgp neighbor]. No existing lines are removed or modified. The management interface eth0 (10.10.0.12/24), the existing active BGP peer 10.24.0.2 (AS 65004 on eth2), OSPF on eth1, and all other interfaces remain completely untouched. The new peering uses the already-configured eth3 link (10.23.0.1/30) and does not alter any baseline routing or management access."*
- **Human Gate**: Approved (`y`) -> NAPALM committed cleanly on `vyos-r2`.
- **Nornir NAPALM Post-Checks (`FAIL`, 7 BGP polls over 30s grace window)**:
  - BGP: `10.23.0.2` (AS 65003) **DOWN** (`uptime=-1s`, `is_up=False` — `frr-r3` intentionally does not have neighbor `10.23.0.1` configured); baseline `10.24.0.2` remained **UP** (`uptime=621s`).
  - Interfaces: `eth0..eth3` all **PASS**.
  - Pings: `10.24.0.2`, `203.0.113.1`, `10.23.0.2` **PASS**; `198.51.100.1` **FAIL** (`100% packet loss`).
- **Automatic NAPALM `rollback()` + Step 8b Post-Rollback Verification (`PASS`)**:
  - `NAPALM rollback() completed on vyos-r2.`
  - Post-rollback checks: `10.24.0.2` **UP** (`uptime=655s`), `10.23.0.2` absent, `eth0..eth3` all UP, pings to `10.24.0.2` (`3.405ms`) and `203.0.113.1` (`3.369ms`) **PASS**.
- **Independent Live Router Verification (`tests/raw_outputs/03_ticket3.txt`)**:
  - `vyos-r2` `show bgp summary`: `Total number of neighbors 1` (`10.24.0.2` Established `00:11:04`).
  - `vyos-r2` `show configuration commands | grep bgp`: zero lines referencing `10.23.0.2`; only baseline `10.24.0.2` remains.

---

## Test 4: Clean Baseline Reset (`tests/raw_outputs/05_baseline_reset.txt`)

- `devices/apply_configs.py` (`exit=0`, `33.3s`) removed `10.14.0.2` from `vyos-r1` and reported `"No changes between working and active configurations."` on `vyos-r2` (independent proof that Ticket 3's automatic NAPALM `rollback()` already left `vyos-r2` identical to baseline!).
- Post-reset verification on `vyos-r1` and `vyos-r2` confirmed `clean_r1=True`, `clean_r2=True`, and `devices/check_napalm.py` (`exit=0`, `138.1s`) **PASS** on both VyOS routers.

---

## Honest Notes on Observed LLM & Tooling Behavior

1. **LLM VyOS 1.5 Syntax Accuracy**: Because `copilot/prompts.py` supplies the VyOS 1.4/1.5 inventory context (noting `protocols bgp system-as` is already configured and neighbors live under `set protocols bgp neighbor <ip> ...`), `qwen4-35b-a3b` produced valid VyOS 1.5 syntax on Attempt 1 for all 3 tickets (0 syntax retries triggered in this live run). The dry-run error-feedback loop (`STEP 3b`) was still verified as reachable by `devices/device_notes.md` (where `set protocols bgp 65001 ...` raises real `MergeConfigException`).
2. **Real Bad-Change Catch & Real Automatic Rollback**: Both safety gates fired for real:
   - **Diff/Review Catch (Ticket 2)**: `qwen4-35b-a3b` accurately flagged the real `compare_config()` diff as `RISKY` (`eth0 disable` + `delete neighbor 10.13.0.2`), and rejecting at the human gate discarded the candidate with zero impact.
   - **Post-Check Failure -> Automatic Rollback (Ticket 3)**: A syntactically valid, purely additive diff passed LLM review as `SAFE` and committed cleanly, then failed real Nornir post-checks (`10.23.0.2` stayed DOWN, `198.51.100.1` 100% loss), triggering automatic NAPALM `rollback()` and clean baseline recovery.
3. **Observed `napalm-vyos==0.2.1` Quirks on VyOS 1.5 Rolling**: Handled cleanly at runtime by `copilot/napalm_ops.py` without modifying site-packages (`show interfaces` MAC/VRF/MTU columns, `show bgp summary` `IPv4 Unicast Summary:` header, 100%-loss `ping` output, and `rollback()` exiting configure mode).
