# Live End-to-End Proof: FastNetMon Community + GoBGP RTBH on Real Routers

This document records the live end-to-end validation of DDoS detection and Remote Triggered Black Hole (RTBH) mitigation inside the running GNS3 topology (`robot-scrapli-qwen-assurance`) using real router sFlow v5 exports, real eBGP signaling, and real Linux kernel FIB blackhole drops.

> **Lab-Only Safety Scope:** All attack traffic was generated solely inside the isolated GNS3 topology from `client1` (`10.20.0.10`) toward RFC 5737 TEST-NET-2 victim `198.51.100.100` on `vyos-r2`. No external or third-party addresses were targeted.

---

## 1. Bounded Traffic Generator & Safety Guardrails

- Script: `~/fn-lab/attack/udp_flood.py` (deployed to `client1:/home/netops/udp_flood.py` via `~/fn-lab/attack/deploy_attack_tool.sh`).
- Zero external dependencies (Python 3.12.3 stdlib only, unconnected UDP `sendto` with amortized pacing).
- Hardcoded safety guardrails verified on `client1`:
  - Public IP (`--target 8.8.8.8 --duration 1`): refused with exit code `2` (`target 8.8.8.8 is outside lab-only RFC 5737 subnet 198.51.100.0/24`).
  - Non-victim RFC 1918 lab IP (`--target 10.20.0.1 --duration 1`): refused with exit code `2`.
  - Excess duration (`--target 198.51.100.100 --duration 45`): refused with exit code `2` (`--duration must be between 0.5 and 30 seconds`).

---

## 2. Live Run Summary (2026-12-17 UTC)

Executed via `bash ~/fn-lab/attack/run_e2e_test.sh`. All frozen raw evidence files are preserved in `~/fn-lab/tests/e2e_evidence/`.

| Metric / Checkpoint | Observed Value |
|---|---|
| Stage A baseline start (UTC) | `2026-12-17T13:42:15Z` |
| GoBGP -> `frr-core` eBGP session (`10.12.0.2`, AS 65001) | `Establ` (0 prefixes received at baseline) |
| Baseline ping: victim `198.51.100.100` (3 probes) | **0% loss** (avg RTT `14.834 ms`) |
| Baseline ping: canary `198.51.100.1` (2 probes) | **0% loss** (avg RTT `15.751 ms`) |
| Bounded UDP flood window on `client1` (UTC) | `13:42:26.412Z` -> `13:42:41.414Z` (`15.002 s`) |
| Bounded UDP flood packets / rate | `30,000` packets (`0` send errors), `1999.8 pps`, `19.65 Mbps` IP / `19.87 Mbps` wire |
| FastNetMon `ban` event timestamp (UTC) | `2026-12-17T13:42:31Z` (observed in GoBGP RIB `3s` after script launch) |
| FastNetMon detected attack parameters | `Attack type: udp_flood`, `Attack protocol: udp`, `Attack direction: incoming`, `Peak attack power: 725 packets per second`, `Total incoming traffic: 7 mbps` |
| FastNetMon sampled source in `Attack traffic dump` / `Flow dump` | `10.20.0.10:47063 -> 198.51.100.100:9999` (`51` sampled UDP records, `sample ratio: 10`; flow dump `1046640 bytes 840 packets`) |
| GoBGP RIB announcement | `198.51.100.100/32`, Next Hop `192.0.2.1`, `[{Origin: i} {Communities: blackhole}]` |
| `frr-core` BGP & FIB mitigation | `Community: blackhole no-export`, `localpref 200`, `192.0.2.1 (recursive) -> unreachable (blackhole)`, kernel `blackhole 198.51.100.100 proto bgp metric 20` |
| Mitigated ping: victim `198.51.100.100` (3 probes) | **100% packet loss** (3 sent, 0 received, `rc=1`) |
| Mitigated ping: canary `198.51.100.1` (2 probes) | **0% loss** (avg RTT `13.711 ms`, `rc=0`) — surgical `/32` RTBH confirmed |
| FastNetMon auto-`unban` event timestamp (UTC) | `2026-12-17T13:43:20Z` (`49s` after `ban`; observed withdrawn in GoBGP RIB at `13:43:22Z`) |
| Recovered ping: victim `198.51.100.100` (3 probes) | **0% loss** (avg RTT `12.848 ms`) |
| Recovered ping: canary `198.51.100.1` (2 probes) | **0% loss** (avg RTT `17.024 ms`) |

*Note on detected rate vs. sent rate:* FastNetMon's `average_calculation_time` is `5s` (`check_period = 1s`) using `1:10` sFlow v5 sampling from `vyos-r1`. Because the flood triggered the `500 pps` / `5 mbps` threshold within the first ~3 seconds of the 5-second rolling window, the reported initial/peak power at ban trigger time was `725 pps` / `7 mbps`.

---

## 3. Stage-by-Stage Observed Evidence

### Stage A — Baseline (`2026-12-17T13:42:15Z`)

- `ci`: `gobgp neighbor`
  ```text
  Peer         AS  Up/Down State       |#Received  Accepted
  10.12.0.2 65001 00:07:12 Establ      |        0         0
  ```
- `ci`: `gobgp global rib -a ipv4` -> `Network not in table`
- `frr-core`: `sudo vtysh -c 'show bgp ipv4 unicast summary'`
  ```text
  Neighbor        V         AS   MsgRcvd   MsgSent   TblVer  InQ OutQ  Up/Down State/PfxRcd   PfxSnt Desc
  10.20.0.50      4      65100       148       146        0    0    0 00:07:12            0        0 GoBGP RTBH
  10.23.0.2       4      65002     28022     28030        0    0    0 23:21:04            2        7 N/A
  ```
- `frr-core`: `sudo vtysh -c 'show ip route 198.51.100.100'`
  ```text
  Routing entry for 198.51.100.0/24
    Known via "bgp", distance 20, metric 0, best
    Last update 23:21:04 ago
    * 10.23.0.2, via eth1, weight 1
  ```
- `frr-core`: `ip route get 198.51.100.100`
  ```text
  198.51.100.100 via 10.23.0.2 dev eth1 src 10.23.0.1 uid 1001
      cache
  ```
- `client1`: baseline pings (`ping_baseline.txt`):
  - `ping -c 3 -W 1 198.51.100.100`: `3 packets transmitted, 3 received, 0% packet loss`, `rtt min/avg/max/mdev = 11.382/14.834/17.370/2.529 ms`
  - `ping -c 2 -W 1 198.51.100.1`: `2 packets transmitted, 2 received, 0% packet loss`, `rtt min/avg/max/mdev = 13.502/15.751/18.000/2.249 ms`

### Stage B — Bounded Attack + Detection + RTBH Mitigation (`2026-12-17T13:42:26Z` – `13:43:01Z`)

- `client1`: `python3 /home/netops/udp_flood.py --target 198.51.100.100 --port 9999 --duration 15 --payload-bytes 1200 --rate-pps 2000`
  ```text
  [udp_flood] Completed:
    Target        : 198.51.100.100:9999 (lab-only 198.51.100.0/24)
    Window (UTC)  : 2026-12-17T13:42:26.412065+00:00 -> 2026-12-17T13:42:41.414042+00:00
    Elapsed       : 15.002 s
    Packets sent  : 30000 (send_errors=0)
    Bytes sent    : 36000000 payload / 36840000 IP
    Achieved rate : 1999.8 pps | 19.65 Mbps (IP) / 19.87 Mbps (wire)
  ```
- `ci`: FastNetMon event log (`/var/log/fastnetmon_rtbh/events.jsonl`):
  ```json
  {"timestamp_utc": "2026-12-17T13:42:31Z", "ip": "198.51.100.100", "direction": "incoming", "pps": 725, "action": "ban", "details_file": "/var/log/fastnetmon_rtbh/attack_20261217T134231Z_198.51.100.100_ban.txt"}
  ```
- `ci`: FastNetMon attack report excerpt (`attack_details.txt`):
  ```text
  IP: 198.51.100.100
  Attack type: udp_flood
  Initial attack power: 725 packets per second
  Peak attack power: 725 packets per second
  Attack direction: incoming
  Attack protocol: udp
  Total incoming traffic: 7 mbps
  Total incoming pps: 725 packets per second
  Incoming udp traffic: 7 mbps
  Incoming udp pps: 725 packets per second
  ...
  2026-12-17 13:42:31.879868 10.20.0.10:47063 > 198.51.100.100:9999 protocol: udp frag: 0  packets: 1 size: 1246 bytes ttl: 63 sample ratio: 10
  ...
  Flow dump
  Incoming
  UDP flows: 1
  198.51.100.100:9999 < 10.20.0.10:47063 1046640 bytes 840 packets
  ```
- `ci`: `gobgp global rib -a ipv4`
  ```text
     Network              Next Hop             AS_PATH              Age        Attrs
  *> 198.51.100.100/32    192.0.2.1                                 00:00:17   [{Origin: i} {Communities: blackhole}]
  ```
- `frr-core`: `sudo vtysh -c 'show bgp ipv4 unicast 198.51.100.100/32'`
  ```text
  BGP routing table entry for 198.51.100.100/32, version 12
  Paths: (1 available, best #1, table default, inform peer to blackhole prefix)
    Not advertised to any peer
    65100
      192.0.2.1 from 10.20.0.50 (10.20.0.50)
        Origin IGP, localpref 200, valid, external, best (First path received)
        Community: blackhole no-export
        Last update: Thu Dec 17 13:42:29 2026
  ```
- `frr-core`: `sudo vtysh -c 'show ip route 198.51.100.100'`
  ```text
  Routing entry for 198.51.100.100/32
    Known via "bgp", distance 20, metric 0, best
    Last update 00:00:20 ago
      192.0.2.1 (recursive), weight 1
    *   unreachable (blackhole), weight 1
  ```
- `frr-core`: Linux kernel FIB (`kernel_route.txt`):
  ```text
  === frr-core: ip route show 198.51.100.100 ===
  blackhole 198.51.100.100 proto bgp metric 20

  === frr-core: ip route get 198.51.100.100 ===
  RTNETLINK answers: Invalid argument
  ```
- `client1`: mitigated pings (`ping_mitigated.txt`):
  - `ping -c 3 -W 1 198.51.100.100`: `3 packets transmitted, 0 received, 100% packet loss, time 2075ms` (`rc=1`) — **MITIGATED**
  - `ping -c 2 -W 1 198.51.100.1`: `2 packets transmitted, 2 received, 0% packet loss`, `rtt min/avg/max/mdev = 12.504/13.711/14.918/1.207 ms` (`rc=0`) — **CANARY UNAFFECTED**

### Stage C — Recovery: Auto-Unban & BGP Withdrawal (`2026-12-17T13:43:20Z` – `13:43:29Z`)

- `ci`: FastNetMon unban event in `events.jsonl`:
  ```json
  {"timestamp_utc": "2026-12-17T13:43:20Z", "ip": "198.51.100.100", "direction": "incoming", "pps": 725, "action": "unban", "details_file": null}
  ```
- `ci`: `gobgp global rib -a ipv4` -> `Network not in table`
- `frr-core`: `sudo vtysh -c 'show bgp ipv4 unicast 198.51.100.100/32'` -> `% Network not in table`
- `frr-core`: `sudo vtysh -c 'show ip route 198.51.100.100'` -> restored to `198.51.100.0/24` via `10.23.0.2, via eth1`
- `frr-core`: `ip route get 198.51.100.100` -> `198.51.100.100 via 10.23.0.2 dev eth1 src 10.23.0.1 uid 1001`
- `client1`: recovered pings (`ping_recovered.txt`):
  - `ping -c 3 -W 1 198.51.100.100`: `3 packets transmitted, 3 received, 0% packet loss`, `rtt min/avg/max/mdev = 12.697/12.848/13.151/0.213 ms` — **RECOVERED**
  - `ping -c 2 -W 1 198.51.100.1`: `2 packets transmitted, 2 received, 0% packet loss`, `rtt min/avg/max/mdev = 16.275/17.024/17.773/0.749 ms`

---

## 4. Frozen Evidence Bundle Inventory (`~/fn-lab/tests/e2e_evidence/`)

- `baseline_evidence.txt` — Stage A GoBGP neighbor/RIB + FRR BGP summary/IP route/kernel route
- `ping_baseline.txt` — Stage A victim & canary reachability (0% loss)
- `attack_generator_output.txt` — Bounded `udp_flood.py` run statistics from `client1`
- `attack_details.txt` — Raw FastNetMon 1.2.6 ban report + 51 sampled UDP packets + Flow dump
- `fastnetmon_events.jsonl` — Raw JSONL ban (`13:42:31Z`) and unban (`13:43:20Z`) event records
- `gobgp_rib.txt` — GoBGP RIB showing `198.51.100.100/32` with `192.0.2.1` and `Communities: blackhole`
- `frr_bgp_route.txt` — `frr-core` BGP entry with `Community: blackhole no-export` and `localpref 200`
- `frr_ip_route.txt` — `frr-core` RIB entry showing `192.0.2.1 (recursive)` -> `unreachable (blackhole)`
- `kernel_route.txt` — `frr-core` Linux kernel FIB `blackhole 198.51.100.100 proto bgp metric 20`
- `ping_mitigated.txt` — Stage B victim 100% loss vs. canary 0% loss
- `recovery_evidence.txt` — Stage C GoBGP/FRR/kernel route restoration
- `ping_recovered.txt` — Stage C victim & canary 0% loss after auto-unban
- `run_timing.json` — Machine-readable UTC timeline of the run
