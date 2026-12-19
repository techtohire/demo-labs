# Observed Verification Results

Independent end-to-end verification of the live **pmacct BGP + NetFlow v9 Enrichment & Local Qwen4-35B-A3B Traffic Analyst** lab executed sequentially against the live GNS3 topology on Ubuntu Linux (`~/pmacct-bgp-flow-qwen`).

- **Verification Window (UTC):** `2026-12-18T06:17:35Z` – `2026-12-18T06:22:07Z`
- **Verified Software Versions:**
  - GNS3 Server: `2.2.63`
  - FRRouting (`edge-rtr`, `peer-as65002`, `peer-as65003`): `8.4.4`
  - NetFlow v9 Exporter (`softflowd` on `edge-rtr`): `1.1.0-1build2`
  - pmacct (`nfacctd` on `collector`): `1.7.8-git [RELEASE]`
  - SQLite3: `3.45.1`
  - Python: `3.12.3` (stdlib only for analyst, judge, and web dashboard)
  - Local LLM: `qwen4-35b-a3b`

---

## 1. End-to-End Script Execution (`demo/01..05`)

All five non-interactive scripts were executed sequentially and exited with status `0`.

| Script | Result | Key Observed Verification |
| --- | --- | --- |
| `./demo/01_verify_topology_and_bgp.sh` | **PASS (exit 0)** | 5/5 GNS3 nodes `started`, 4 links, 3/3 FRR BGP sessions `Established`, ICMP 0% loss |
| `./demo/02_pmacct_config_and_bgp_session.sh` | **PASS (exit 0)** | `nfacctd` Core + SQLite3 Plugin running, `softflowd` NetFlow v9 running, iBGP `Established`, SQLite3 schema verified |
| `./demo/03_live_traffic_and_enrichment.sh` | **PASS (exit 0)** | Baseline policy restored (`65003:200`, LP `100`), live TCP/UDP/ICMP traffic flushed & enriched (`AS65002 > AS65003`) |
| `./demo/04_bgp_policy_shift.sh` | **PASS (exit 0)** | Live BGP policy shift converged (`65003 65003 65003`, `65003:299`, LP `80`), fresh post-shift traffic captured in new 1m bucket |
| `./demo/05_qwen_traffic_analyst.sh` | **PASS (exit 0)** | `qwen4-35b-a3b` JSON verified (`enable_thinking=false`, `temp=0.0`), Judge **3/3 runs (44/44 checks, 0 mismatches)**, **6/6 negative tests caught** |

### 1.1 GNS3 Topology & FRR BGP Sessions (`demo/01`)

- **Project:** `pmacct-bgp-flow-qwen` (`3f6027ea-c218-443a-9cad-8895cdcf5906`) — `5` nodes (`started`), `4` links:
  - `client` (`-340, 0`), `edge-rtr` (`0, 0`), `collector` (`0, 220`), `peer-as65002` (`340, -160`), `peer-as65003` (`340, 160`)
- **FRR BGP Summary on `edge-rtr` (AS `65001`, router-id `10.255.0.1`):**

| Neighbor | Remote AS | Session Type | State / PfxRcd | PfxSnt | Description |
| --- | --- | --- | --- | --- | --- |
| `10.10.12.2` | `65002` | eBGP | `Established` / `1` | `1` | `peer-as65002` |
| `10.10.13.2` | `65003` | eBGP | `Established` / `1` | `1` | `peer-as65003` |
| `10.10.99.2` | `65001` | iBGP | `Established` / `0` | `3` | `pmacct-collector` |

- **End-to-End Connectivity from `client` (`10.10.1.10`):**
  - `ping -c 3 198.51.100.10`: `3/3` received, `0%` loss, avg RTT `1.497 ms`
  - `ping -c 3 203.0.113.20`: `3/3` received, `0%` loss, avg RTT `1.422 ms`

### 1.2 pmacct `nfacctd`, `softflowd`, and SQLite3 Schema (`demo/02`)

- **Collector processes:** `nfacctd: Core Process [default]` and `nfacctd: SQLite3 Plugin [bgp_sql]` active, listening on `10.10.99.2:179` (BGP) and `10.10.99.2:2055` (NetFlow v9).
- **Edge NetFlow exporter:** `softflowd -i eth0 -n 10.10.99.2:2055 -v 9 -t maxlife=10 -t expint=5 ... ip`.
- **`nfacctd.log` verification:** `BGP_OPEN: Local AS: 65001 Remote AS: 65001 HoldTime: 9`, `BGP peers usage: 1/10`, `waiting for NetFlow/IPFIX data on 10.10.99.2:2055`.
- **SQLite3 persistence:** `data/bgp_flows.db` symlinked to live collector bind-mount; base table `acct_bgp` and CIDR view `v_bgp_flows` verified.

### 1.3 Live Traffic Enrichment & Final SQLite3 Aggregates (`demo/03` & `demo/04`)

Final observed totals in `v_bgp_flows` after completing `demo/03` and `demo/04`:
- **Total rows:** `20`
- **Total packets:** `55,621`
- **Total bytes:** `64,602,796`

#### Per-Destination-AS & Per-Prefix Totals (`v_bgp_flows`)

| `as_dst` | `net_dst` | Buckets | Distinct `as_path` | Distinct `comms` | Distinct `local_pref` | `med` | Packets | Bytes | Byte Share |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `65002` | `198.51.100.0/24` | 5 | `65002` | `65002:100` | `100` | `10` | `35,000` | `52,101,604` | `80.65%` |
| `65003` | `203.0.113.0/24` | 5 | `65003`, `65003 65003 65003` | `65003:200`, `65003:299` | `100`, `80` | `20` | `8,050` | `11,837,636` | `18.32%` |
| `65001` | `10.10.1.0/24` | 10 | `65001` | `65001:10` | `100` | `0` | `12,571` | `663,556` | `1.03%` |

#### Before vs. After Live BGP Policy Shift (`203.0.113.0/24`, AS `65003`)

| Phase | `as_src` | `as_dst` | `as_path` | `comms` | `local_pref` | `med` | `peer_ip_src` | Packets | Bytes | `stamp_inserted` (UTC) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `BASELINE` | `65001` | `65003` | `65003` | `65003:200` | `100` | `20` | `10.10.99.1` | `1,989` | `2,940,982` | `2026-12-18 06:03:00` |
| `POST-SHIFT` | `65001` | `65003` | `65003 65003 65003` | `65003:299` | `80` | `20` | `10.10.99.1` | `1,950` | `2,879,623` | `2026-12-18 06:04:00` |
| `BASELINE` | `65001` | `65003` | `65003` | `65003:200` | `100` | `20` | `10.10.99.1` | `564` | `782,771` | `2026-12-18 06:17:00` |
| `BASELINE` | `65001` | `65003` | `65003` | `65003:200` | `100` | `20` | `10.10.99.1` | `1,488` | `2,217,743` | `2026-12-18 06:18:00` |
| `POST-SHIFT` | `65001` | `65003` | `65003 65003 65003` | `65003:299` | `80` | `20` | `10.10.99.1` | `2,059` | `3,016,517` | `2026-12-18 06:19:00` |

- **Baseline aggregate (`3` buckets):** `4,041` packets, `5,941,496` bytes (`as_path="65003"`, `local_pref=100`, `comms="65003:200"`).
- **Post-shift aggregate (`2` buckets):** `4,009` packets, `5,896,140` bytes (`as_path="65003 65003 65003"`, `local_pref=80`, `comms="65003:299"`).

---

## 2. Qwen4-35B-A3B Traffic Analyst & Deterministic Judge (`demo/05`)

### 2.1 Verified Model Runtime Flags

- `model`: `qwen4-35b-a3b`
- `enable_thinking`: `false` (`chat_template_kwargs: {"enable_thinking": false}`)
- `reasoning_present`: `false`
- `temperature`: `0.0`
- `response_format`: `json_object`
- `http_status`: `200`, `finish_reason`: `stop`
- Observed token usage (Step 1): `1,012` prompt tokens (`241` cached), `778` completion tokens, `1,790` total tokens; latency `21,003.2 ms`.

### 2.2 Observed Structured JSON Output (`client/traffic_analyst.py`)

```json
{
  "top_destination": {
    "as_dst": 65002,
    "net_dst": "198.51.100.0/24",
    "bytes": 52101604,
    "packets": 35000,
    "byte_share_pct": 80.65
  },
  "as_path_and_community_breakdown": [
    {
      "as_dst": 65002,
      "net_dst": "198.51.100.0/24",
      "as_paths": ["65002"],
      "communities": ["65002:100"],
      "local_prefs": [100],
      "total_bytes": 52101604,
      "total_packets": 35000
    },
    {
      "as_dst": 65003,
      "net_dst": "203.0.113.0/24",
      "as_paths": ["65003", "65003 65003 65003"],
      "communities": ["65003:200", "65003:299"],
      "local_prefs": [80, 100],
      "total_bytes": 11837636,
      "total_packets": 8050
    },
    {
      "as_dst": 65001,
      "net_dst": "10.10.1.0/24",
      "as_paths": ["65001"],
      "communities": ["65001:10"],
      "local_prefs": [100],
      "total_bytes": 663556,
      "total_packets": 12571
    }
  ],
  "bgp_policy_shift": {
    "detected": true,
    "affected_prefix": "203.0.113.0/24",
    "affected_as": 65003,
    "before": {
      "as_path": "65003",
      "local_pref": 100,
      "comms": "65003:200"
    },
    "after": {
      "as_path": "65003 65003 65003",
      "local_pref": 80,
      "comms": "65003:299"
    },
    "change_summary": "AS 65003 for prefix 203.0.113.0/24 shifted from as_path 65003, local_pref 100, comms 65003:200 to as_path 65003 65003 65003, local_pref 80, comms 65003:299."
  },
  "traffic_engineering_recommendation": {
    "recommended_action": "Investigate and remediate the BGP policy shift on AS 65003 for prefix 203.0.113.0/24 to restore preferred path selection and community tagging.",
    "target_prefix": "198.51.100.0/24",
    "target_as": 65002,
    "rationale": "AS 65002 to 198.51.100.0/24 carries 80.65% of total bytes (52101604) and must remain prioritized. AS 65003 for 203.0.113.0/24 degraded from as_path 65003/local_pref 100/comms 65003:200 to as_path 65003 65003 65003/local_pref 80/comms 65003:299, indicating a misconfiguration that should be corrected to avoid suboptimal routing."
  }
}
```

### 2.3 Repeated Live Judge Runs (`3/3 PASS`, `0` Mismatches)

| Run | Model | `enable_thinking` | Checks Passed | Mismatches | Latency | Result |
| --- | --- | --- | --- | --- | --- | --- |
| Run 1 | `qwen4-35b-a3b` | `false` | `44 / 44` | `0` | `18,639.9 ms` | **PASS** |
| Run 2 | `qwen4-35b-a3b` | `false` | `44 / 44` | `0` | `18,224.3 ms` | **PASS** |
| Run 3 | `qwen4-35b-a3b` | `false` | `44 / 44` | `0` | `18,329.7 ms` | **PASS** |

### 2.4 Negative Corruption Tests (`6/6 Caught — 100%`)

| Fault-Injection Case | Judge `overall_pass` | Mismatches Caught | Status |
| --- | --- | --- | --- |
| `wrong_top_as` | `false` | `1` (`top_destination.as_dst`: `65002` vs `65999`) | **CAUGHT** |
| `altered_bytes` | `false` | `2` (`top_destination.bytes`, `breakdown.AS65002...total_bytes`) | **CAUGHT** |
| `wrong_post_shift_as_path` | `false` | `1` (`bgp_policy_shift.after.as_path`) | **CAUGHT** |
| `wrong_community` | `false` | `2` (`breakdown.AS65001...communities`, `bgp_policy_shift.after.comms`) | **CAUGHT** |
| `missing_policy_shift` | `false` | `1` (`bgp_policy_shift.detected`: `True` vs `False`) | **CAUGHT** |
| `ungrounded_te_recommendation` | `false` | `4` (`target_grounded`, `rationale_nonempty`, top & shift citations) | **CAUGHT** |

---

## 3. Light-Theme Web Dashboard Verification (`http://127.0.0.1:8085`)

- **Bind Verification (`ss -tlnp`):** Strictly loopback `127.0.0.1:8085` (not exposed on `0.0.0.0` or `[::]`).
- **HTTP Endpoints Checked (all `HTTP 200`, `0` secrets leaked):**
  - `GET /` -> `200 OK` (`text/html; charset=utf-8`, `75,790` bytes)
  - `GET /api/health` -> `200 OK` (`application/json; charset=utf-8`, `401` bytes): `status="ok"`, `db_readable=true`, `row_count=20`, `last_updated="2026-12-18 06:19:31"`, `analysis_available=true`, `judge_available=true`
  - `GET /api/metrics` -> `200 OK` (`application/json; charset=utf-8`, `14,784` bytes): exact parity with live SQLite3 (`20` rows, `64,602,796` bytes, `55,621` packets, top AS `65002` / `198.51.100.0/24` at `80.65%`, policy shift detected on `203.0.113.0/24`)
  - `GET /api/analyst` -> `200 OK` (`application/json; charset=utf-8`, `18,163` bytes): reflects freshly generated `2026-12-18T06:21:13Z` Qwen JSON + `44/44` (`3/3` runs, `6/6` negative tests) Judge Scorecard
- **Light-Theme Enforcement (`GET /`):**
  - Confirmed light canvas (`#f8fafc`), white cards (`#ffffff`), dark slate typography (`#0f172a`).
  - Confirmed `0` dark-mode media queries (`prefers-color-scheme: dark`), `0` dark-theme CSS classes, and `0` dark background declarations across all `39` CSS background rules.

---

## 4. Zero-Leak Security Audit Summary

An in-memory Python audit loaded all secret tokens (`LLM_BASE_URL`, parsed endpoint hostname, `LLM_API_KEY`, and GNS3 server password) without printing any values, and scanned every repository file (excluding `.env` and binary `.db`/`.pyc` files), runtime log files (`/tmp/pmacct-dashboard.log` and collector `nfacctd.log`), and all four dashboard HTTP endpoint responses for:
1. Any configured endpoint URL, hostname, API key, or GNS3 password
2. External tunnel/proxy hostname patterns
3. Non-portable host filesystem paths
4. Unrelated or prohibited metadata strings

- **Result:** **PASS — 0 leaks / 0 violations** across all scanned files (`28` repository text/JSON files + `2` runtime logs + `4` live HTTP endpoints).
