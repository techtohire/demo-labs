# Live DDoS Detection & RTBH Mitigation Lab: FastNetMon Community + GoBGP + Real Routers + Judged Local LLM

**Video:** [YouTube](https://youtu.be/iGOnlX7bzLk)

A live, end-to-end Remote Triggered Black Hole (RTBH) mitigation lab running on **real virtual routers** (VyOS 1.5 rolling and FRRouting 8.4.4) inside GNS3, using **real router-exported sFlow v5 telemetry** into **FastNetMon Community 1.2.6**, **native GoBGP 3.23.0 v3 gRPC** BGP signaling with the RFC 7999 well-known `BLACKHOLE` community (`65535:666`), and a **local LLM (`qwen4-35b-a3b`)** that generates a structured JSON incident summary which is **deterministically judged** field-by-field against the raw router and detector evidence.

No simulators, no synthetic or replayed flow files, and no mocked routing daemons are used.

> **Lab-Only Safety Notice:** All attack traffic is strictly confined to this isolated local GNS3 topology, targeting only RFC 5737 TEST-NET-2 address `198.51.100.100` from `client1` (`10.20.0.10`). The traffic generator (`attack/udp_flood.py`) hardcodes a subnet guard (`198.51.100.0/24` only) and a hard 30-second maximum duration cap. Never target any address outside an isolated lab topology.

---

## 1. Architecture & Topology

```text
                        [ Lab Topology (GNS3: robot-scrapli-qwen-assurance) ]

   +--------------------+          +--------------------------+
   | client1            |          | ci (Detector & RTBH Ctrl)|
   | 10.20.0.10/24      |          | 10.20.0.50/24 (eth1)     |
   | udp_flood.py       |          | FastNetMon 1.2.6         |
   +---------+----------+          | GoBGP 3.23.0 (AS 65100)  |
             |                     +----+----------------+----+
             |                          ^                |
             |        +-----------------+                | eBGP multihop (TTL 5)
             |        | sFlow v5 (UDP 6343, 1:10)        | /32 + community 65535:666
             v        |                                  | next-hop 192.0.2.1
         [ ovs-br1 ]  |                                  v
             |        |                          +-------+------------------+
             v        |                          | frr-core (AS 65001)      |
   +---------+--------+--+                       | eth0: 10.12.0.2/30       |
   | vyos-r1             |    10.12.0.0/30       | eth1: 10.23.0.1/30       |
   | eth0: 10.20.0.1/24  +---------------------->| FRR 8.4.4 + Linux FIB    |
   | eth1: 10.12.0.1/30  |  (OSPF Area 0)        | ip route 192.0.2.1/32 bh |
   | hsflowd on eth1     |                       +------------+-------------+
   +---------------------+                                    |
                                                 10.23.0.0/30 | (eBGP)
                                                              v
                                                 +------------+-------------+
                                                 | vyos-r2 (AS 65002)       |
                                                 | eth0: 10.23.0.2/30       |
                                                 | eth1: 198.51.100.1/24    |
                                                 |       (canary, stays UP) |
                                                 | eth1: 198.51.100.100/24  |
                                                 |       (victim, /32 RTBH) |
                                                 +--------------------------+
```

### How the End-to-End Loop Works

1. **Real Flow Export (`vyos-r1`):** VyOS runs `hsflowd` on `eth1` (the transit link toward `frr-core`) with `1:10` sampling and `10s` polling, sending live sFlow v5 datagrams to `10.20.0.50:6343`. Monitoring `eth1` prevents double-counting and avoids sampling the sFlow export packets themselves on `eth0`.
2. **DDoS Detection (`ci` — FastNetMon Community):** FastNetMon ingests live sFlow v5 only (AF_PACKET, XDP, Netmap, PCAP, and NetFlow are disabled). It monitors only RFC 5737 `198.51.100.0/24` (`networks_list`) while whitelisting lab management/transit subnets (`10.20.0.0/24`, `10.255.0.0/24`, `10.12.0.0/30`, `10.23.0.0/30`). When traffic to a host exceeds `500 pps` or `5 mbps` over its 5-second rolling window (`check_period = 1`), FastNetMon bans the victim `/32`.
3. **RTBH Signaling (`ci` — Native GoBGP v3 gRPC + Notify Hook):** FastNetMon 1.2.6 announces `198.51.100.100/32` directly into `gobgpd 3.23.0` over native GoBGP v3 gRPC with next-hop `192.0.2.1` and RFC 7999 community `65535:666` (`blackhole`), and withdraws it automatically after `ban_time = 45` seconds once the attack has finished. A lightweight notify script (`/usr/local/bin/fastnetmon-rtbh-notify.sh`) records every `ban`/`unban` JSONL event and full attack traffic dump to `/var/log/fastnetmon_rtbh/`.
4. **Surgical `/32` Blackhole (`frr-core`):** FRR accepts only `/32` prefixes inside `198.51.100.0/24` carrying community `65535:666` via `RTBH-IN`, sets `local-preference 200` and `next-hop 192.0.2.1` (which resolves recursively to static `ip route 192.0.2.1/32 blackhole`), and installs `blackhole 198.51.100.100 proto bgp metric 20` in the Linux kernel FIB. Outbound route-map `TO-VYOS-R2-OUT` prevents leaking blackhole routes to `vyos-r2`. Traffic to `198.51.100.100` drops with 100% packet loss while sibling canary `198.51.100.1` in the same `/24` stays at 0% loss.
5. **Judged Local LLM Incident Report (`demo-lab` — `client/incident_ai.py`):** Reads the raw FastNetMon attack details, JSONL events, GoBGP RIB, FRR BGP/RIB/kernel outputs, and ping outputs, queries the local OpenAI-compatible `qwen4-35b-a3b` endpoint (`chat_template_kwargs: {"enable_thinking": false}`, `temperature: 0.0`, `response_format: {"type": "json_object"}`), and grades all 9 factual fields against a deterministic parser operating on the exact same files.

---

## 2. Pinned Versions

| Component | Node | Exact Observed Version |
|---|---|---|
| FastNetMon Community | `ci` (`10.20.0.50`) | `1.2.6` (`apt: fastnetmon=1.2.6-1build4`) |
| GoBGP Daemon & CLI | `ci` (`10.20.0.50`) | `3.23.0` (`apt: gobgpd=3.23.0-1ubuntu0.3`) |
| Detector / Client OS | `ci`, `client1`, `frr-core` | Ubuntu `24.04.5 LTS`, kernel `6.8.0-155-generic` |
| Edge Routers (`vyos-r1`, `vyos-r2`) | `10.20.0.1`, `10.23.0.2` | `VyOS 2026.12.15-0019-rolling` (`generic`, `x86_64`) |
| sFlow Exporter | `vyos-r1` (`10.20.0.1`) | `hsflowd 2.1.21-1` (`amd64`) |
| Core Router Suite | `frr-core` (`10.12.0.2`) | `FRRouting 8.4.4` |
| Lab Workstation & Hypervisor | `demo-lab` | Ubuntu `24.04.5 LTS` (kernel `7.0.0-44-generic`), Python `3.12.3`, GNS3 `2.2.63` |
| Local LLM | Local OpenAI-compatible API | `qwen4-35b-a3b` (`enable_thinking: false`) |

---

## 3. Repository & Directory Layout

```text
~/fn-lab/
├── .env.example                          # Placeholder LLM config (real .env is mode 600, never committed)
├── README.md                             # This guide
├── detector/
│   ├── install_detector.sh               # Reproducible pinned install of fastnetmon + gobgpd on ci
│   ├── fastnetmon.conf                   # Live FastNetMon config (sFlow-only, native GoBGP v3, ban_time=45)
│   ├── fastnetmon.service.override.conf  # systemd ordering/environment override for fastnetmon
│   ├── networks_list                     # Monitored RFC 5737 victim prefix: 198.51.100.0/24
│   ├── networks_whitelist                # Protected lab transit/management prefixes
│   ├── gobgpd.conf                       # GoBGP AS 65100 eBGP multihop config to frr-core (10.12.0.2)
│   ├── fastnetmon-rtbh-notify.sh         # Structured JSONL + attack-detail logger hook
│   ├── versions.txt                      # Captured detector package and binary versions
│   └── cleanup_detector.sh               # Clears active bans/RIB (--clear-logs, --teardown options)
├── routers/
│   ├── configure_routers.sh              # Idempotent config deployment for vyos-r1, frr-core, vyos-r2
│   ├── vyos-r1-flow.cmds                 # VyOS sFlow v5 export commands (eth1 -> 10.20.0.50:6343, 1:10)
│   ├── vyos-r2-victim.cmds               # Adds RFC 5737 victim 198.51.100.100/24 alongside canary .1
│   ├── frr-core-rtbh.conf                # FRR 8.4.4 eBGP peer, prefix-list, community-list, RTBH route-maps
│   ├── versions.txt                      # Captured router OS, hsflowd, and FRR versions
│   └── cleanup_routers.sh                # Restores vyos-r1, frr-core, vyos-r2 to pre-lab baseline
├── attack/
│   ├── udp_flood.py                      # Zero-dep Python 3 UDP generator (hardcoded 198.51.100.0/24 + <=30s)
│   ├── deploy_attack_tool.sh             # Copies udp_flood.py to client1:/home/netops/udp_flood.py
│   └── run_e2e_test.sh                   # Full automated Stage A/B/C proof and evidence capture
├── client/
│   ├── llm_client.py                     # Stdlib OpenAI-compatible client (backoff retries, secret redaction)
│   └── incident_ai.py                    # Deterministic 9-field parser, LLM caller, ASCII scorecard judge
├── prompts/
│   └── PROMPTS.md                        # Exact system/user prompts, JSON schema, and judging rules
├── demo/
│   ├── common.sh                         # Light-palette ANSI helpers and bounded SSH wrappers
│   ├── 01_verify_install_and_config.sh   # Verifies pinned versions, active services, and real config files
│   ├── 02_baseline.sh                    # Verifies eBGP Established, empty RIB, victim + canary reachable
│   ├── 03_attack_and_rtbh.sh             # Bounded 15s UDP flood -> FastNetMon ban -> GoBGP -> FRR drop
│   ├── 04_recovery.sh                    # Polls auto-unban + BGP withdrawal -> victim ping recovers
│   └── 05_incident_ai.sh                 # Runs local LLM incident report + deterministic 9-field scorecard
└── tests/
    ├── OBSERVED_RESULTS.md               # Consolidated real numbers from E2E + AI judge runs
    ├── e2e_proof.md                      # Detailed Stage A/B/C proof narrative and command excerpts
    ├── e2e_evidence/                     # Frozen raw outputs from the verified live E2E run
    └── ai_runs/                          # Frozen JSON records + summary from 3 live LLM judge runs
```

---

## 4. How to Run

### Prerequisites

1. The GNS3 project `robot-scrapli-qwen-assurance` is running inside the lab vee em with `ci`, `client1`, `vyos-r1`, `frr-core`, and `vyos-r2` reachable.
2. Copy `.env.example` to `~/fn-lab/.env` (`chmod 600 ~/fn-lab/.env`) and populate `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL=qwen4-35b-a3b`. Never print or commit `.env`.
3. (Only if provisioning from a fresh baseline):
   ```bash
   bash ~/fn-lab/detector/install_detector.sh
   bash ~/fn-lab/routers/configure_routers.sh
   bash ~/fn-lab/attack/deploy_attack_tool.sh
   ```

### Live Step-by-Step Walkthrough (`demo/01` – `demo/05`)

Run the five bounded, non-interactive scripts in order from `demo-lab`:

```bash
bash ~/fn-lab/demo/01_verify_install_and_config.sh
bash ~/fn-lab/demo/02_baseline.sh
bash ~/fn-lab/demo/03_attack_and_rtbh.sh
bash ~/fn-lab/demo/04_recovery.sh
bash ~/fn-lab/demo/05_incident_ai.sh
```

- `03_attack_and_rtbh.sh` automatically stops the UDP flood after 15 seconds and saves a complete raw evidence bundle into `~/fn-lab/demo/last_run_evidence/`.
- `04_recovery.sh` waits boundedly (up to 105 seconds) for FastNetMon's `ban_time = 45` auto-unban and BGP withdrawal, then confirms `198.51.100.100` responds to ping again.
- `05_incident_ai.sh` runs `client/incident_ai.py` against `~/fn-lab/demo/last_run_evidence/` (falling back to `~/fn-lab/tests/e2e_evidence/` if run standalone) and prints both the LLM JSON report and the deterministic 9-field scorecard.

### Cleanup / Restoring the Baseline

To clear any active bans or RIB entries without removing the lab setup:

```bash
bash ~/fn-lab/detector/cleanup_detector.sh
```

To completely remove all added router and detector configuration and restore the original `robot-scrapli-qwen-assurance` baseline:

```bash
bash ~/fn-lab/routers/cleanup_routers.sh
bash ~/fn-lab/detector/cleanup_detector.sh --teardown
```

---

## 5. Observed Results Summary

Full raw outputs, timestamps, and per-run artifacts are recorded in [`tests/OBSERVED_RESULTS.md`](tests/OBSERVED_RESULTS.md).

- **Baseline:** GoBGP (`10.20.0.50`, AS `65100`) <-> `frr-core` (`10.12.0.2`, AS `65001`) `Establ` with `0` prefixes; `198.51.100.100` routed via `10.23.0.2`; victim ping `0%` loss (`14.834 ms` avg), canary `198.51.100.1` `0%` loss (`15.751 ms` avg).
- **Attack & Detection:** Bounded `15.002s` UDP flood from `10.20.0.10` (`30,000` packets, `1999.8 pps`, `19.65 Mbps` IP, `0` errors) triggered FastNetMon `ban` in `3s` (`udp_flood`, `725 pps`, `7 mbps`, `51` sampled UDP records from `10.20.0.10:47063`).
- **RTBH Mitigation:** GoBGP announced `198.51.100.100/32` next-hop `192.0.2.1` with `Communities: blackhole`; `frr-core` installed `Community: blackhole no-export`, `localpref 200`, and Linux kernel route `blackhole 198.51.100.100 proto bgp metric 20`. Victim ping dropped to **100% packet loss** (`3` sent, `0` received) while canary `198.51.100.1` stayed at **0% packet loss** (`13.711 ms` avg).
- **Recovery:** FastNetMon auto-unbanned `198.51.100.100` after `49s` (`51s` total RIB presence); `frr-core` restored `198.51.100.0/24 via 10.23.0.2`; victim ping returned to **0% packet loss** (`12.848 ms` avg).
- **Judged Local LLM (`qwen4-35b-a3b`):** Across 3 consecutive live runs on the real frozen evidence (`temperature = 0.0`, `enable_thinking = false`), the model scored **9/9 (100.0%)** with **0 mismatches** on every run (`23.332s` cold prompt prefill on `7,545` tokens; `4.679s` and `4.723s` with `7,541` cached prompt tokens). A negative-judge test confirmed `0/9` when all 9 fields were deliberately corrupted.

---

## 6. Limits & Honest Caveats

- **Sampled vs. Wire Rate:** `vyos-r1` exports `1:10` sFlow v5 and FastNetMon evaluates a `5s` rolling window (`average_calculation_time = 5`, `check_period = 1`). Because the `500 pps` / `5 mbps` threshold trips ~3 seconds into the window, FastNetMon reported `725 pps` / `7 mbps` at ban time during a `1999.8 pps` / `19.65 Mbps` burst. This is expected sFlow + rolling-window behavior, not packet loss.
- **Core-Only Blackhole Enforcement:** In this compact 3-router topology, RTBH is enforced on `frr-core` (stopping traffic before it reaches `vyos-r2`), while `vyos-r1` continues forwarding to `frr-core` and exporting sFlow from `eth1`. In multi-edge production networks, RTBH is announced to all ingress border routers so attack traffic is dropped at the perimeter.
- **Auto-Unban Timing Granularity:** With `ban_time = 45` and `unban_only_if_attack_finished = on`, actual unban time varies slightly (observed `49s` event-to-event, `51s` in GoBGP RIB, typically `45–67s`) depending on when the 15-second burst stops relative to FastNetMon's unban sweep.
- **Blackhole Collateral Trade-off:** Destination-based `/32` RTBH drops *all* traffic to the targeted host IP (both attack and legitimate traffic) while preserving every other host in the `/24` (`198.51.100.1`). For selective filtering without dropping legitimate victim traffic, operators pair RTBH with BGP FlowSpec or scrubbing centers.
- **LLM Role & Verification:** The local LLM summarizes raw evidence into JSON, and its cold prefill latency is ~23s on a 7.5k-token evidence bundle (~4.7s when prefix-cached). Automated tooling must always judge factual fields deterministically before trusting LLM output in operational workflows.

---

## 7. Upstream Projects

- **FastNetMon Community:** <https://github.com/pavel-odintsov/fastnetmon>
- **GoBGP:** <https://github.com/osrg/gobgp>
- **VyOS:** <https://vyos.io/>
- **FRRouting (FRR):** <https://frrouting.org/>
- **GNS3:** <https://www.gns3.com/>

---

## Observed in the recording (2026-12-17)

| Step | Observed |
|---|---|
| Versions | fastnetmon 1.2.6-1build4, gobgpd 3.23.0, VyOS 2026.12.15-0019-rolling, hsflowd 2.1.21-1, FRR 8.4.4 |
| Baseline | GoBGP <-> frr-core Established, GoBGP RIB empty, victim and canary 0% loss |
| Attack | 15 s bounded UDP flood client1 -> 198.51.100.100 at 2,000 pps (30,000 packets, 1,999.9 pps) |
| Detection + RTBH | FastNetMon ban and GoBGP /32 announce 6 s after flood start; sampled 545 pps / 5 Mbps, udp_flood, top source 10.20.0.10 |
| Mitigation | frr-core: communities blackhole + no-export, local-pref 200, next-hop 192.0.2.1 -> blackhole; kernel blackhole route; victim 100% loss, canary 0% loss |
| Recovery | unban 53 s after the ban (ban_time 45 s, unban only after the attack finished); prefix withdrawn; victim 0% loss |
| AI incident report | qwen4-35b-a3b, thinking disabled: 9/9 fields PASS, 24.2 s |

### Problems hit and fixes
- `ip route get 198.51.100.100` on frr-core returns `RTNETLINK answers: Invalid argument` while blackholed. This is the normal Linux answer when the only route is a blackhole.
- The first AI take returned HTTP 401 (invalid API key) because the API key had just been rotated and the lab `.env` still held the old one. Updating the private `.env` fixed it (9/9). The API key was rotated again after recording; the recording key returns 401.
- The recovery script can find the prefix already withdrawn when it starts: the 45 s ban time may expire while you are still reading demo 03's output. That is expected.
