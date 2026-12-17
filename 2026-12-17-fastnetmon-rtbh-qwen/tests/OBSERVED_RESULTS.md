# Observed Results: Live FastNetMon + GoBGP RTBH + Judged Local LLM

All numbers in this document were captured live on **2026-12-17 (UTC)** inside the running GNS3 topology (`robot-scrapli-qwen-assurance`) using real routers (`vyos-r1`, `frr-core`, `vyos-r2`), real sFlow v5 telemetry, real GoBGP v3 eBGP RTBH signaling, and live inference against `qwen4-35b-a3b`. Raw frozen artifacts are stored in `~/fn-lab/tests/e2e_evidence/` and `~/fn-lab/tests/ai_runs/`.

---

## 1. Software & OS Versions Observed Live

| Node | Role | Observed OS / Kernel | Observed Software Versions |
|---|---|---|---|
| `ci` (`10.20.0.50`) | Detector + RTBH BGP controller | Ubuntu `24.04.5 LTS`, kernel `6.8.0-155-generic` | `fastnetmon=1.2.6-1build4` (`Version: 1.2.6`), `gobgpd=3.23.0-1ubuntu0.3` (`gobgpd` & `gobgp` `3.23.0`), native GoBGP v3 gRPC |
| `vyos-r1` (`10.20.0.1`) | Access router + sFlow v5 exporter | `VyOS 2026.12.15-0019-rolling` (`generic`, `x86_64`, build UUID `fa5c0618-f8d8-427f-8386-cd83f39a4531`) | `hsflowd 2.1.21-1` (`amd64`), `eth1` sFlow v5 `1:10` sampling, `10s` polling -> `10.20.0.50:6343` |
| `frr-core` (`10.12.0.2`) | Core router + RTBH enforcer | Ubuntu `24.04.5 LTS`, kernel `6.8.0-155-generic` | `FRRouting 8.4.4`, AS `65001` |
| `vyos-r2` (`10.23.0.2`) | Far-edge router hosting victim & canary | `VyOS 2026.12.15-0019-rolling` (`generic`, `x86_64`, build UUID `fa5c0618-f8d8-427f-8386-cd83f39a4531`) | AS `65002`, `eth1` `198.51.100.1/24` (canary) + `198.51.100.100/24` (victim) |
| `client1` (`10.20.0.10`) | Bounded in-topology traffic generator | Ubuntu `24.04.5 LTS` | Python `3.12.3`, `/home/netops/udp_flood.py` |
| `demo-lab` | Lab workstation / orchestrator | Ubuntu `24.04.5 LTS`, kernel `7.0.0-44-generic` | Python `3.12.3`, GNS3 `2.2.63` |

---

## 2. Traffic Generator Safety Guardrail Verification

Verified live on `client1` (`10.20.0.10`) before launching any test burst:

| Test Case | Command Arguments | Observed Exit Code | Observed Guardrail Output |
|---|---|---|---|
| Public IP blocked | `--target 8.8.8.8 --duration 1` | `2` | `target 8.8.8.8 is outside lab-only RFC 5737 subnet 198.51.100.0/24` |
| Non-victim RFC 1918 lab IP blocked | `--target 10.20.0.1 --duration 1` | `2` | Refused (outside `198.51.100.0/24`) |
| Excess duration blocked | `--target 198.51.100.100 --duration 45` | `2` | `--duration must be between 0.5 and 30 seconds` |

---

## 3. End-to-End Live RTBH Run Timeline & Metrics

Source: `~/fn-lab/tests/e2e_evidence/` (`run_e2e_test.sh`, 2026-12-17 UTC).

### Stage A — Pre-Attack Baseline (`13:42:15Z` – `13:42:22Z`)

| Check | Observed Output |
|---|---|
| `ci`: `gobgp neighbor` | Peer `10.12.0.2`, AS `65001`, Up/Down `00:07:12`, State `Establ`, Received `0`, Accepted `0` |
| `ci`: `gobgp global rib -a ipv4` | `Network not in table` |
| `frr-core`: `show bgp ipv4 unicast summary` | Peer `10.20.0.50` AS `65100` `Up/Down 00:07:12`, `State/PfxRcd 0`; Peer `10.23.0.2` AS `65002` `Up/Down 23:21:04`, `State/PfxRcd 2` |
| `frr-core`: `show ip route 198.51.100.100` | `198.51.100.0/24`, `Known via "bgp", distance 20, metric 0, best`, `* 10.23.0.2, via eth1, weight 1` |
| `frr-core`: `ip route get 198.51.100.100` | `198.51.100.100 via 10.23.0.2 dev eth1 src 10.23.0.1` |
| `client1`: `ping -c 3 -W 1 198.51.100.100` | `3 packets transmitted, 3 received, 0% packet loss`, RTT `11.382 / 14.834 / 17.370 ms` (min/avg/max) |
| `client1`: `ping -c 2 -W 1 198.51.100.1` | `2 packets transmitted, 2 received, 0% packet loss`, RTT `13.502 / 15.751 / 18.000 ms` (min/avg/max) |

### Stage B — Bounded Attack, Detection & Live RTBH (`13:42:26Z` – `13:43:01Z`)

| Check | Observed Output |
|---|---|
| Attack window on `client1` (UTC) | `2026-12-17T13:42:26.412065Z` -> `2026-12-17T13:42:41.414042Z` (`15.002 s`) |
| Packets & bytes sent (`client1` -> `198.51.100.100:9999`) | `30,000` packets (`send_errors=0`), `36,000,000` payload bytes / `36,840,000` IP bytes |
| Achieved send rate | `1999.8 pps`, `19.65 Mbps` (IP) / `19.87 Mbps` (wire) |
| FastNetMon `ban` event (`events.jsonl`) | `2026-12-17T13:42:31Z`, `ip: "198.51.100.100"`, `direction: "incoming"`, `pps: 725`, `action: "ban"` |
| Detection latency (`run_timing.json`) | `3 s` from script launch (`13:42:28Z` -> `13:42:31Z`) |
| FastNetMon `attack_details.txt` summary | `Attack type: udp_flood`, `Attack protocol: udp`, `Attack direction: incoming`, `Initial/Peak attack power: 725 packets per second`, `Total incoming traffic: 7 mbps` |
| FastNetMon sampled packet & flow dump | `51` sampled UDP records (`10.20.0.10:47063 > 198.51.100.100:9999`, `size: 1246 bytes`, `ttl: 63`, `sample ratio: 10`); Flow dump `198.51.100.100:9999 < 10.20.0.10:47063 1046640 bytes 840 packets` |
| `ci`: `gobgp global rib -a ipv4` | `*> 198.51.100.100/32  192.0.2.1  [{Origin: i} {Communities: blackhole}]` |
| `frr-core`: `show bgp ipv4 unicast 198.51.100.100/32` | AS path `65100`, next-hop `192.0.2.1 from 10.20.0.50`, `localpref 200`, `Community: blackhole no-export`, `Not advertised to any peer` |
| `frr-core`: `show ip route 198.51.100.100` | `198.51.100.100/32`, `Known via "bgp", distance 20`, `192.0.2.1 (recursive)` -> `* unreachable (blackhole)` |
| `frr-core`: `ip route show` / `ip route get` | `blackhole 198.51.100.100 proto bgp metric 20` / `RTNETLINK answers: Invalid argument` |
| `client1`: `ping -c 3 -W 1 198.51.100.100` (mitigated) | **`3 packets transmitted, 0 received, 100% packet loss`** (`time 2075ms`, `rc=1`) |
| `client1`: `ping -c 2 -W 1 198.51.100.1` (canary) | **`2 packets transmitted, 2 received, 0% packet loss`**, RTT `12.504 / 13.711 / 14.918 ms` (`rc=0`) |

### Stage C — Automatic Unban, Withdrawal & Recovery (`13:43:20Z` – `13:43:29Z`)

| Check | Observed Output |
|---|---|
| FastNetMon `unban` event (`events.jsonl`) | `2026-12-17T13:43:20Z` (`49 s` after `ban` event at `13:42:31Z`) |
| GoBGP withdrawal observed (`run_timing.json`) | `2026-12-17T13:43:22Z` (`51 s` active RIB blackhole duration) |
| `ci`: `gobgp global rib -a ipv4` | `Network not in table` |
| `frr-core`: `show bgp ipv4 unicast 198.51.100.100/32` | `% Network not in table` |
| `frr-core`: `show ip route 198.51.100.100` | Restored to `198.51.100.0/24` via `10.23.0.2, via eth1` |
| `frr-core`: `ip route get 198.51.100.100` | `198.51.100.100 via 10.23.0.2 dev eth1 src 10.23.0.1` |
| `client1`: `ping -c 3 -W 1 198.51.100.100` (recovered) | **`3 packets transmitted, 3 received, 0% packet loss`**, RTT `12.697 / 12.848 / 13.151 ms` |
| `client1`: `ping -c 2 -W 1 198.51.100.1` (canary) | **`2 packets transmitted, 2 received, 0% packet loss`**, RTT `16.275 / 17.024 / 17.773 ms` |

---

## 4. Local LLM Incident Summary & Deterministic Scorecard Runs

Source: `~/fn-lab/tests/ai_runs/{run_1.json,run_2.json,run_3.json,ai_scorecard_summary.md}`.
Parameters: model `qwen4-35b-a3b`, `temperature = 0.0`, `max_tokens = 1200`, `chat_template_kwargs = {"enable_thinking": false}`, `response_format = {"type": "json_object"}`.

### Live Run Telemetry

| Run | UTC Timestamp | Latency (s) | Prompt Tokens | Cached Tokens | Completion Tokens | Total Tokens | Score | Mismatches |
|---|---|---:|---:|---:|---:|---:|---|---|
| 1 (cold prefill) | `2026-12-17T13:52:46Z` | `23.332` | `7,545` | `0` | `180` | `7,725` | **9/9 (100.0%)** | `0` |
| 2 (warm cache) | `2026-12-17T13:53:11Z` | `4.679` | `7,545` | `7,541` | `180` | `7,725` | **9/9 (100.0%)** | `0` |
| 3 (warm cache) | `2026-12-17T13:53:16Z` | `4.723` | `7,545` | `7,541` | `180` | `7,725` | **9/9 (100.0%)** | `0` |

- **Mean latency (3 runs):** `10.911 s` (`23.332 s` cold; `4.701 s` average warm).
- **Output stability:** Identical 180-token JSON response across all 3 runs.

### Deterministic 9-Field Scorecard (All 3 Runs)

| # | Field | Deterministic Ground Truth | LLM Output | Verdict |
|---|---|---|---|---|
| 1 | `victim_ip` | `198.51.100.100` | `198.51.100.100` | `PASS` |
| 2 | `attack_type_protocol` | `udp` | `udp` | `PASS` |
| 3 | `peak_pps` | `725` | `725` | `PASS` |
| 4 | `peak_mbps` | `7` | `7` | `PASS` |
| 5 | `top_sources` | `["10.20.0.10"]` | `["10.20.0.10"]` | `PASS` |
| 6 | `action_taken` | `ban` | `ban` | `PASS` |
| 7 | `bgp_prefix` | `198.51.100.100/32` | `198.51.100.100/32` | `PASS` |
| 8 | `bgp_community` | `65535:666` | `65535:666` | `PASS` |
| 9 | `mitigation_verified` | `true` | `true` | `PASS` |

### Judge & Security Self-Checks

- **Negative-Judge Verification:** Feeding deliberately corrupted values for all 9 fields into `judge_report()` produced **`0/9` (`9` mismatches caught)**.
- **Secret Hygiene:** `LLMClient._build_redactor()` verified to scrub `LLM_BASE_URL`, hostname, and `LLM_API_KEY`; zero secret strings present in any `.json`, `.md`, `.py`, or `.sh` artifact.
