# Device Notes: VyOS Rolling + FRR + `napalm-vyos`

All observations below were captured live on the running GNS3 topology (`nornir-napalm-copilot`) from `ctrl` (`10.10.0.10`).

## Pinned Device OS Versions Observed
- `vyos-r1` (`10.10.0.11`) & `vyos-r2` (`10.10.0.12`): **VyOS `2026.12.15-0019-rolling`** (Build UUID `fa5c0618-f8d8-427f-8386-cd83f39a4531`)
- `frr-r3` (`10.10.0.13`) & `frr-r4` (`10.10.0.14`): **Ubuntu 24.04 + FRR `8.4.4-1.1ubuntu6.8`**
- NAPALM stack on `ctrl`: `napalm==5.0.0`, `napalm-vyos==0.2.1`, `nornir==3.5.0`, `nornir_napalm==0.5.0`, `netmiko==4.5.0`, `paramiko==3.5.1`

## Observed VyOS `2026.12.15-0019-rolling` CLI Syntax
- BGP uses modern VyOS 1.4/1.5 syntax:
  - `set protocols bgp system-as '<asn>'` (the legacy VyOS 1.3 form `set protocols bgp <asn> ...` fails immediately with `Configuration path: protocols bgp [<asn>] is not valid` / `Set failed`).
  - `set protocols bgp parameters router-id '<rid>'`
  - `set protocols bgp address-family ipv4-unicast network '<prefix>'`
  - `set protocols bgp neighbor <ip> remote-as '<remote-as>'`
  - `set protocols bgp neighbor <ip> description '<desc>'`
  - `set protocols bgp neighbor <ip> address-family ipv4-unicast`
  - Note: VyOS `2026.12.15-0019-rolling` accepts and advertises eBGP prefixes without requiring an explicit import/export route-map (verified live: `vyos-r1` learned and pinged `198.51.100.1` from `frr-r3` with plain `address-family ipv4-unicast`).
- OSPF uses:
  - `set protocols ospf parameters router-id '<rid>'`
  - `set protocols ospf area 0 network '<cidr>'`
  - `set protocols ospf interface eth1 network 'point-to-point'`
  - `set protocols ospf interface lo passive`
- In `vbash` non-interactive scripts sourcing `/opt/vyatta/etc/functions/script-template`, `exit` is aliased to exit configure mode and rejects numeric arguments (`exit 0` fails with `Invalid command: [0]`); use bare `exit` to leave configure mode (and `builtin exit 1` on error).

## Observed Baseline Verification (`devices/apply_configs.py`)

### Summary Output
```text
=== Baseline Routing & Reachability Verification ===
- vyos-r1: PASS
    OSPF Full : True
    BGP Peers : {'10.13.0.2': 'Established'} (ok=True)
    Pings     : {'10.255.0.2': True, '10.13.0.2': True, '198.51.100.1': True, '10.14.0.2': True}
- vyos-r2: PASS
    OSPF Full : True
    BGP Peers : {'10.24.0.2': 'Established'} (ok=True)
    Pings     : {'10.255.0.1': True, '10.24.0.2': True, '203.0.113.1': True, '10.23.0.2': True}
```

### `vyos-r1` OSPF, BGP, and Routes
```text
Neighbor ID     Pri State           Up Time         Dead Time Address         Interface
10.255.0.2        1 Full/-          1m46s             33.910s 10.12.0.2       eth1:10.12.0.1

BGP router identifier 10.255.0.1, local AS number 65001 VRF default vrf-id 0
Neighbor        V         AS   MsgRcvd   MsgSent   TblVer  InQ OutQ  Up/Down State/PfxRcd   PfxSnt Desc
10.13.0.2       4      65003        15        17        7    0    0 00:02:10            2        3 peer-frr-r3

O>* 10.255.0.2/32 [110/1] via 10.12.0.2, eth1
B>* 10.255.0.3/32 [20/0] via 10.13.0.2, eth2
B>* 198.51.100.0/24 [20/0] via 10.13.0.2, eth2
```
- Neighbor `10.14.0.2` (`frr-r4 eth2`) is intentionally absent on `vyos-r1` in baseline (ready for Ticket 1).

### `vyos-r2` OSPF, BGP, and Routes
```text
Neighbor ID     Pri State           Up Time         Dead Time Address         Interface
10.255.0.1        1 Full/-          1m49s             36.355s 10.12.0.1       eth1:10.12.0.2

BGP router identifier 10.255.0.2, local AS number 65002 VRF default vrf-id 0
Neighbor        V         AS   MsgRcvd   MsgSent   TblVer  InQ OutQ  Up/Down State/PfxRcd   PfxSnt Desc
10.24.0.2       4      65004         6         6        3    0    0 00:01:58            2        3 peer-frr-r4

O>* 10.255.0.1/32 [110/1] via 10.12.0.1, eth1
B>* 10.255.0.4/32 [20/0] via 10.24.0.2, eth2
B>* 203.0.113.0/24 [20/0] via 10.24.0.2, eth2
```
- Neighbor `10.23.0.2` (`frr-r3 eth2`) is intentionally absent on BOTH `vyos-r2` and `frr-r3` in baseline (ready for Ticket 3 post-check failure -> automatic rollback).

### `frr-r3` and `frr-r4` BGP Summary
```text
# frr-r3 (AS 65003, eth0=10.10.0.13/24, eth1=10.13.0.2/30, eth2=10.23.0.2/30, lo=10.255.0.3/32, dum0=198.51.100.1/24)
10.13.0.1       4      65001        12        11        0    0    0 00:03:49            1        3 peer-vyos-r1
B>* 192.0.2.0/24 [20/0] via 10.13.0.1, eth1

# frr-r4 (AS 65004, eth0=10.10.0.14/24, eth1=10.24.0.2/30, eth2=10.14.0.2/30, lo=10.255.0.4/32, dum0=203.0.113.1/24)
10.14.0.1       4      65001         0         2        0    0    0    never       Active        0
10.24.0.1       4      65002        12        11        0    0    0 00:03:46            1        3 peer-vyos-r2
B>* 10.200.2.0/24 [20/0] via 10.24.0.1, eth1
```

## Observed `napalm-vyos==0.2.1` Compatibility Findings on VyOS `2026.12.15-0019-rolling`

Community `napalm-vyos==0.2.1` (latest release on PyPI, built against VyOS 1.1/1.2) was tested directly against live VyOS `2026.12.15-0019-rolling`. We observed five concrete compatibility details:

1. **GNU Readline bracketed paste escape codes (`\x1b[?2004l` / `\x1b[?2004h`)**:
   - VyOS 1.5 enables Readline 8.2 bracketed paste by default on interactive PTY SSH sessions, prepending `\x1b[?2004l\n` to command outputs.
   - Without disabling it, `get_facts()` fails with `ValueError: could not convert string to float: '\x1b[?2004l\n512.16'` and `vyattaconfparser.parse_conf()` fails with `ParserException: Parse error at 1:`.
   - **Fix**: `devices/apply_configs.py` writes `set enable-bracketed-paste off` into `/home/vyos/.inputrc` on both VyOS routers. Once disabled, `get_facts()`, `ping()`, `load_merge_candidate()`, `compare_config()`, `discard_config()`, `commit_config()`, and `rollback()` all succeed natively.
2. **Invalid VyOS syntax detection (`load_merge_candidate`)**:
   - Passing legacy VyOS 1.3 syntax (`set protocols bgp 65001 neighbor 10.14.0.2 remote-as 65004`) natively raises `MergeConfigException` containing VyOS's exact error (`Configuration path: protocols bgp [65001] is not valid / Set failed`).
3. **`get_interfaces()` and `get_interfaces_ip()` column format change**:
   - VyOS 1.5 `show interfaces` added `MAC`, `VRF`, and `MTU` columns between `IP Address` and `S/L`, breaking `napalm-vyos==0.2.1`'s regex (`KeyError: 'dum0'`).
   - `get_interfaces_ip()` also filters lines with `if "-" not in x`, silently dropping every interface whose description contains `-`.
4. **`get_bgp_neighbors()` format change (FRR 10)**:
   - VyOS 1.5 `show ip bgp summary` / `show bgp summary` starts with line 0 = `IPv4 Unicast Summary:`, so `napalm-vyos==0.2.1`'s line-0 regex fails and silently returns `{}`.
   - Neighbor rows now have 11–12 columns (adding `PfxSnt` and `Desc`), and `show bgp neighbors <peer>` reports `2 accepted, 3 sent prefixes, ...` instead of `2 accepted prefixes`.
5. **`rollback()` leaves Netmiko in `[edit]` configure mode**:
   - Upstream `napalm_vyos.vyos.VyOSDriver.rollback()` executes `send_config_set(['commit', 'save'])` without calling `self.device.exit_config_mode()` (unlike `commit_config()`). Any getter called immediately after `rollback()` on the same NAPALM connection runs inside `[edit]` mode and fails unless `exit_config_mode()` is called after `super().rollback()`.

`devices/check_napalm.py` (and `copilot/napalm_ops.py`) handle items 3–5 via a thin runtime `VyOSRollingDriver(VyOSDriver)` subclass without modifying installed upstream packages.

## Observed `devices/check_napalm.py` Verification Result (PASS)
- `vyos-r1` (`10.10.0.11`):
  - `get_facts()` [native]: `hostname=vyos-r1 vendor=VyOS os_version=2026.12.15-0019-rolling` -> PASS
  - `get_interfaces()` & `get_interfaces_ip()`: `['dum0', 'eth0', 'eth1', 'eth2', 'eth3', 'lo']` all UP -> PASS
  - `get_bgp_neighbors()`: `{"10.13.0.2": {"remote_as": 65003, "is_up": true, "accepted_prefixes": 2}}` -> PASS
  - `ping(198.51.100.1)` [native]: `ping_sent=3 loss=0 rtt_avg=2.85` -> PASS
  - `load_merge_candidate` -> `compare_config` -> `discard_config` -> `compare_config` [native]: PASS
  - `load_merge_candidate` -> `compare_config` -> `commit_config` (`napalm-rollback-test`) -> `rollback` -> verified `dum0` restored to `advertised-prefix-r1`: PASS
- `vyos-r2` (`10.10.0.12`):
  - `get_facts()` [native]: `hostname=vyos-r2 vendor=VyOS os_version=2026.12.15-0019-rolling` -> PASS
  - `get_interfaces()` & `get_interfaces_ip()`: `['dum0', 'eth0', 'eth1', 'eth2', 'eth3', 'lo']` all UP -> PASS
  - `get_bgp_neighbors()`: `{"10.24.0.2": {"remote_as": 65004, "is_up": true, "accepted_prefixes": 2}}` -> PASS
  - `ping(203.0.113.1)` [native]: `ping_sent=3 loss=0 rtt_avg=3.133` -> PASS
  - `load_merge_candidate` -> `compare_config` -> `discard_config` -> `compare_config` [native]: PASS
  - `load_merge_candidate` -> `compare_config` -> `commit_config` (`napalm-rollback-test`) -> `rollback` -> verified `dum0` restored to `advertised-prefix-r2`: PASS
