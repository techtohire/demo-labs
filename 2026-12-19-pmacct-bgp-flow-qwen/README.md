# pmacct BGP + NetFlow v9 Enrichment & Local Qwen4-35B-A3B Traffic Analyst Lab

**Video:** [YouTube](https://youtu.be/eBQI5hjdUgc)

End-to-end live network telemetry lab built on **GNS3 2.2.63** using real **FRRouting 8.4.4** routers, **softflowd** NetFlow v9 export, **pmacct 1.7.8 (`nfacctd`)** with an integrated BGP daemon and SQLite3 persistence, a local **Qwen4-35B-A3B** structured JSON Traffic Analyst, an independent **44-check Deterministic Judge**, and a **light-theme Web Dashboard** on `127.0.0.1:8085`.

Every routing session, packet burst, NetFlow v9 export, BGP route-map policy shift, and SQLite3 flow record is generated live inside real Linux containers—no simulators, mocks, or replayed flow files.

## Architecture Overview

```text
                       +-----------------------------+
                       |        peer-as65002         |
                       |   FRR BGP AS 65002          |
                       |   eth0: 10.10.12.2/30       |
                       |   lo/dummy: 198.51.100.10   |
                       |   Prefix: 198.51.100.0/24   |
                       |   Comm: 65002:100, MED: 10  |
                       +--------------+--------------+
                                      | eBGP (10.10.12.0/30)
                                      |
+---------------------+    eth0       |       eth1/eth2    +-----------------------------+
|       client        +---------------+--------------------+        peer-as65003         |
|  eth0: 10.10.1.10   |          edge-rtr                  |   FRR BGP AS 65003          |
|  GW:   10.10.1.1    |   FRR BGP AS 65001                 |   eth0: 10.10.13.2/30       |
|  iperf3 / ping      |   eth0: 10.10.1.1/24 (softflowd)   |   lo/dummy: 203.0.113.20    |
+---------------------+   eth1: 10.10.12.1/30              |   Prefix: 203.0.113.0/24    |
                          eth2: 10.10.13.1/30              |   Baseline: 65003:200, LP100|
                          eth3: 10.10.99.1/24              |   Shift: 3x prepend,        |
                                      |                    |          65003:299, LP 80   |
                                      | iBGP TCP/179 +     +-----------------------------+
                                      | NetFlow v9 UDP/2055
                                      v
                       +-----------------------------+
                       |          collector          |
                       |   pmacct nfacctd 1.7.8      |
                       |   eth0: 10.10.99.2/24       |
                       |   BGP daemon + SQLite3      |
                       |   /var/lib/pmacct/          |
                       |     bgp_flows.db            |
                       +--------------+--------------+
                                      | (bind-mounted & symlinked to data/bgp_flows.db)
                                      v
      +-------------------------------+-------------------------------+
      |                               |                               |
      v                               v                               v
+-------------------+       +-------------------+       +---------------------------+
| Traffic Analyst   |       | Deterministic     |       | Light-Theme Web Dashboard |
| client/           |------>| Judge             |       | web/dashboard.py          |
| traffic_analyst.py|       | tests/judge.py    |       | http://127.0.0.1:8085     |
| (Qwen4-35B-A3B)   |       | (44 checks,       |       | /, /api/health,           |
| JSON, temp=0,     |       |  3x runs, 6 neg)  |       | /api/metrics, /api/analyst|
| thinking=off      |       +-------------------+       +---------------------------+
+-------------------+
```

### Component Summary

- **Multi-AS GNS3 Topology (`scripts/deploy_gns3_topology.py`, `docker/`, `configs/`)**:
  - 5 Docker nodes in GNS3 project `pmacct-bgp-flow-qwen`: `client`, `edge-rtr` (AS 65001), `peer-as65002` (AS 65002), `peer-as65003` (AS 65003), and `collector` (pmacct `nfacctd`).
  - `edge-rtr` peers eBGP with AS 65002 and AS 65003, runs iBGP (`next-hop-self`, `send-community all`) to `collector` (`10.10.99.2`), and exports live NetFlow v9 from `eth0` via `softflowd` to `10.10.99.2:2055`.
- **pmacct BGP-Enriched SQLite3 Store (`configs/nfacctd.conf`, `configs/schema.sql`)**:
  - `nfacctd` correlates incoming NetFlow v9 packets against its live BGP RIB (`nfacctd_as: bgp`, `nfacctd_net: bgp`, `bgp_daemon: true`) and flushes 1-minute buckets (`sql_refresh_time: 10`, `sql_history: 1m`) into `acct_bgp`.
  - View `v_bgp_flows` exposes clean CIDR prefixes (`net_src`, `net_dst`) alongside `as_src`, `as_dst`, `as_path`, `comms`, `local_pref`, `med`, `peer_ip_src`, `packets`, `bytes`, `stamp_inserted`, and `stamp_updated`.
- **Local Qwen4-35B-A3B Traffic Analyst (`client/llm_client.py`, `client/traffic_analyst.py`)**:
  - Python 3.12 stdlib only. Queries live SQLite3 `v_bgp_flows` and invokes an OpenAI-compatible `qwen4-35b-a3b` endpoint with `chat_template_kwargs: {"enable_thinking": false}`, `temperature: 0.0`, and `response_format: {"type": "json_object"}`.
  - Produces structured JSON answering four operational questions (`top_destination`, `as_path_and_community_breakdown`, `bgp_policy_shift`, `traffic_engineering_recommendation`) and saves redacted output to `data/latest_analysis.json`.
- **Independent Deterministic Judge (`tests/judge.py`)**:
  - Independently reads `data/bgp_flows.db` (read-only) and grades 44 factual, runtime-invariant, grounding, and secret-redaction checks. Supports repeated live verification (`--runs 3`) and negative corruption tests (`--negative-test`, 6 fault-injection cases). Saves scorecard JSON to `data/latest_judge.json`.
- **Light-Theme Web Dashboard (`web/dashboard.py`, `web/run_dashboard.sh`)**:
  - Python 3.12 stdlib HTTP server bound strictly to `127.0.0.1:8085`. Renders live SQLite3 KPIs, per-AS and per-prefix bar charts, before-vs-after BGP policy shift comparison, sortable/filterable BGP attributes table, Qwen4-35B-A3B analysis cards, and the 44-check Judge Scorecard.

## Prerequisites & Setup

- Ubuntu Linux host with Docker, GNS3 Server (`2.2.x` running on `127.0.0.1:3080`), `sqlite3`, `jq`, and Python 3.12 (`python3-requests` for GNS3 deployment).
- An OpenAI-compatible local/private LLM endpoint serving `qwen4-35b-a3b`.

1. **Configure `.env`** (never commit `.env`):

```bash
cp .env.example .env
chmod 600 .env
# Edit .env with your real LLM_BASE_URL, LLM_API_KEY, and LLM_MODEL=qwen4-35b-a3b
```

2. **Deploy the GNS3 topology** (builds Docker images, creates/opens the GNS3 project, starts all 5 nodes, initializes SQLite3 schema, and symlinks `data/bgp_flows.db`):

```bash
python3 scripts/deploy_gns3_topology.py
```

## Running the Lab Walkthrough (`demo/01..05`)

All five scripts are non-interactive and safe to run sequentially:

```bash
# 1. Verify 5 GNS3 nodes, 3 Established FRR BGP sessions, BGP table, and end-to-end ping
./demo/01_verify_topology_and_bgp.sh

# 2. Verify pmacct nfacctd config, softflowd exporter, iBGP session, and SQLite3 schema
./demo/02_pmacct_config_and_bgp_session.sh

# 3. Restore baseline BGP policy, drive differentiated TCP/UDP/ICMP traffic, verify SQLite3 enrichment
./demo/03_live_traffic_and_enrichment.sh

# 4. Apply live BGP policy shift on 203.0.113.0/24 (AS-path prepend, community 65003:299, LP 80),
#    drive fresh traffic, and compare BEFORE vs. AFTER rows in SQLite3
./demo/04_bgp_policy_shift.sh

# 5. Run Qwen4-35B-A3B Traffic Analyst + 3x live Judge runs + 6 negative corruption tests
./demo/05_qwen_traffic_analyst.sh
```

You can also toggle the live BGP policy shift manually at any time:

```bash
./scripts/bgp_policy_shift.sh status
./scripts/bgp_policy_shift.sh apply
./scripts/bgp_policy_shift.sh revert
```

## Launching the Light-Theme Web Dashboard

Start or manage the loopback-only dashboard daemon (`http://127.0.0.1:8085`):

```bash
./web/run_dashboard.sh start
./web/run_dashboard.sh status
# Stop or restart when needed:
./web/run_dashboard.sh restart
./web/run_dashboard.sh stop
```

Or run in the foreground:

```bash
python3 web/dashboard.py --host 127.0.0.1 --port 8085
```

### Dashboard Endpoints

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/` | Single-page light-theme dashboard with live auto-refresh |
| `GET` | `/api/health` | Service status, DB readability, row count, last update timestamp |
| `GET` | `/api/metrics` | Live SQLite3 KPIs, per-AS & per-prefix breakdowns, policy shift diff, BGP flow rows |
| `GET` | `/api/analyst` | Latest redacted Qwen4-35B-A3B JSON analysis and 44-check Judge Scorecard |
| `POST` | `/api/analyst/run` | On-demand live re-run of `traffic_analyst.py` + `judge.py --grade-only` |

## Repository Structure

```text
pmacct-bgp-flow-qwen/
├── .env.example                      # Placeholder LLM endpoint config (copy to .env, chmod 600)
├── .gitignore                        # Excludes .env, SQLite DBs, logs, caches
├── README.md                         # Architecture, setup, and usage guide
├── client/
│   ├── __init__.py
│   ├── llm_client.py                 # Redacting OpenAI-compatible client (thinking=off, temp=0, JSON)
│   └── traffic_analyst.py            # SQLite3 query + Qwen4-35B-A3B structured JSON analyst
├── configs/
│   ├── edge-rtr-frr.conf             # FRR AS 65001 eBGP/iBGP + route-maps
│   ├── peer-as65002-frr.conf         # FRR AS 65002 (198.51.100.0/24, 65002:100, MED 10)
│   ├── peer-as65003-frr.conf         # FRR AS 65003 (203.0.113.0/24, 65003:200, MED 20)
│   ├── nfacctd.conf                  # pmacct nfacctd NetFlow v9 + BGP daemon + SQLite3 plugin
│   └── schema.sql                    # acct_bgp table and v_bgp_flows CIDR view
├── demo/
│   ├── 01_verify_topology_and_bgp.sh
│   ├── 02_pmacct_config_and_bgp_session.sh
│   ├── 03_live_traffic_and_enrichment.sh
│   ├── 04_bgp_policy_shift.sh
│   └── 05_qwen_traffic_analyst.sh
├── docker/
│   ├── Dockerfile.client             # Ubuntu 24.04 client image (iperf3, ping, tcpdump)
│   ├── Dockerfile.collector          # Ubuntu 24.04 pmacct nfacctd + sqlite3 image
│   └── Dockerfile.frr                # Ubuntu 24.04 FRR + softflowd + iperf3 image
├── scripts/
│   ├── bgp_policy_shift.sh           # Live route-map apply/revert/status on peer-as65003 & edge-rtr
│   ├── deploy_gns3_topology.py       # Idempotent GNS3 project/node/link & SQLite3 deployer
│   └── generate_traffic.sh           # Differentiated live TCP/UDP/ICMP traffic generator
├── tests/
│   ├── OBSERVED_RESULTS.md           # Recorded outputs from live end-to-end verification
│   └── judge.py                      # 44-check independent ground-truth judge + 6 negative tests
└── web/
    ├── dashboard.py                  # Stdlib light-theme web dashboard (127.0.0.1:8085)
    └── run_dashboard.sh              # Daemon start/stop/restart/status helper
```

## Verification Results

See [`tests/OBSERVED_RESULTS.md`](tests/OBSERVED_RESULTS.md) for the complete recorded outputs from end-to-end execution of `demo/01..05`, live dashboard checks, and secret-redaction audits.

---

## Observed in the recording (2026-12-19)

| Step | Observed |
|---|---|
| Versions | GNS3 2.2.63, FRRouting 8.4.4, pmacct nfacctd 1.7.8, softflowd 1.1.0, SQLite 3.45.1, Python 3.12.3, Ubuntu 24.04, qwen4-35b-a3b |
| Topology + BGP (demo 01) | 5/5 GNS3 nodes started, 4 links; 3/3 FRR BGP sessions Established (eBGP AS 65002, eBGP AS 65003, iBGP collector AS 65001); ping 3/3 to 198.51.100.10 and to 203.0.113.20, 0% loss |
| Collector (demo 02) | nfacctd core + SQLite3 plugin running, softflowd NetFlow v9 exporter on edge-rtr eth0 to 10.10.99.2:2055, iBGP peer Established, SQLite3 schema ready |
| Baseline traffic (demo 03) | After the baseline burst: AS 65002 65,136,292 B (80.89%), AS 65003 14,559,393 B (18.08%), AS 65001 827,824 B (1.03%); AS65002 > AS65003 |
| Live BGP policy shift (demo 04) | 203.0.113.0/24 on edge-rtr -> collector: localpref 100 -> 80, community 65003:200 -> 65003:299, AS-path 65003 -> 65003 65003 65003; new POST-SHIFT row at 2026-12-19 19:15:00 UTC (1,850 packets, 2,731,833 B); 5 BASELINE + 3 POST-SHIFT buckets verified |
| Final SQLite3 totals (demo 05) | 30 rows, 96,688,497 bytes (96.69 MB), 83,508 packets: AS 65002 (198.51.100.0/24) 78,153,086 B / 80.83%, AS 65003 (203.0.113.0/24) 17,526,502 B / 18.13%, AS 65001 (10.10.1.0/24) 1,008,909 B / 1.04% |
| Qwen4-35B-A3B analyst + judge (demo 05) | thinking off, temp 0.0, JSON mode, HTTP 200; judge 3/3 live runs PASS, 44/44 checks each, 0 mismatches; run latency 8.70 s, 8.61 s, 8.71 s; 6/6 negative corruption tests caught |
| Web dashboard | Light theme on 127.0.0.1:8085: 96.69 MB, 83,508 packets, 30 rows, top destination AS 65002 at 80.83%, BGP policy shift DETECTED on 203.0.113.0/24 |
