# Observed Results — Qwen4-35B-A3B on Colab T4 for Network Labs

All measurements below come directly from saved verification artifacts (`docs/RECIPE-colab.md`, notebook validation checks on `colab/qwen4_colab_t4.ipynb`, and live lab-VM runs saved in `results/bench_results.json` and `results/netops_run_{1,2,3}.json`). No API keys, tunnel URLs, guest IPs, or jump-host IPs are included.

---

## 1. Colab T4 Runtime Baseline (Prior Verification, 2026-12-15)

*Source: prior Colab T4 verification documented in [`docs/RECIPE-colab.md`](../docs/RECIPE-colab.md).*

| Metric / Parameter | Observed Baseline |
|---|---|
| Hardware & OS | Google Colab T4 GPU (`15,360 MiB` VRAM), ~12.7 GB system RAM, 2 vCPU, CUDA 13.0, Ubuntu 24.04, glibc 2.39 |
| Model & Quant | `unsloth/Qwen4-35B-A3B-GGUF`, quant `UD-IQ2_XS` (35B total params, ~3B active/token MoE: 256 experts, 8 routed + 1 shared) |
| Shard Footprint | `12.95 GB` model weights + `11.52 GB` per-layer token-embedding ("engram") shard (mmapped from disk) |
| Server Binary | Prebuilt static `llama-server` (`llama.cpp` `08c00f2`, CUDA 13.0, `sm_75`, built offline in `nvidia/cuda:13.0.0-devel-ubuntu24.04`) |
| Server Flags | `--load-mode mmap --lazy-mode on -ot per_layer_token_embd=CPU -ngl 999 -fa on --jinja -c 16384 --host 127.0.0.1 --port 8090 --api-key-file /content/key.txt --alias qwen4-35b-a3b` |
| VRAM Usage | `12.5–12.6 GB / 15.36 GB` |
| Generation Speed | `35–42 tok/s` |
| Prompt Processing (short prompts) | `50–125 tok/s` |
| Auth Gate | Request without API key -> HTTP `401` |

Operational lessons recorded during baseline setup:
- Compiling `llama.cpp` on Colab's 2-vCPU runtime took ~50 minutes just to reach 50%; prebuilding offline for `sm_75` avoids this bottleneck.
- Port `8080` is reserved by Colab; `llama-server` binds strictly to `127.0.0.1:8090`.
- Running broad `pkill -f` in Colab reset the runtime and wiped `/content`; process management must use exact binary matching (`pkill -x llama-server` / `pkill -x cloudflared`).

---

## 2. Colab Notebook Validation & Secret-Lint Results

*Target: [`colab/qwen4_colab_t4.ipynb`](../colab/qwen4_colab_t4.ipynb).*

| Check | Result | Details |
|---|---|---|
| Notebook Format & Metadata | **PASS** | `nbformat 4.5`, Colab `T4` GPU accelerator metadata, unique cell IDs |
| Cell Inventory | **PASS** | 19 cells total (10 markdown + 9 code cells: overview + sections `a` through `i`), all outputs empty, all `execution_count` `null` |
| Python AST / Syntax Compile | **PASS** | All 9 code cells (`sec-a-code` through `sec-i-code`) parse cleanly |
| Pinned `cloudflared` Release | **PASS** | Official release `2026.12.1` (`cloudflared-linux-amd64`), verified against SHA-256 `0b11d07d65a43a66da5f9a883a8defe8aa5da0d69b4cfcf461601cd32cbf7657` |
| Secret & Privacy Lint | **PASS** | `0` secret leaks; never prints `/content/key.txt`, `/content/tunnel_url.txt`, raw tunnel logs, or email/account strings; key cleared in `finally:`; `mask_log_line` unit-tested against URLs, Bearer headers, `api_key=`, and 32+ char tokens |
| Safe Process Kill Lint | **PASS** | `0` occurrences of `pkill -f`; exact binary matching (`pkill -x llama-server`, `pkill -x cloudflared`) only |
| Recipe Flag Parity | **PASS** | Launch cell `(e)` and optional watchdog cell `(i)` match `docs/RECIPE-colab.md` flag-for-flag |

---

## 3. Live API Protection Check (`client/api_check.py`)

Executed live from the Ubuntu 24.04 lab VM against the remote key-protected `llama-server` endpoint (configured model: `qwen4-35b-a3b`).

| # | Check | Expected HTTP | Observed HTTP | Result | Detail |
|---|---|---|---|---|---|
| 1 | `GET /v1/models` — No `Authorization` header | `401` | `401` | **PASS** | Rejected without key |
| 2 | `GET /v1/models` — Wrong Bearer key (`invalid-key-check`) | `401` | `401` | **PASS** | Rejected invalid key |
| 3 | `GET /v1/models` — Valid key from `~/qc-lab/.env` | `200` | `200` | **PASS** | `models=['qwen4-35b-a3b']` |

- Exit status: `0` (`ALL 3 AUTH CHECKS PASSED`).
- Secret check: no endpoint URL, hostname, or API key appeared in stdout or client logs.

---

## 4. Live Network-Prompt Benchmark (`client/bench.py`)

*Source: `results/bench_results.json` (captured `2026-12-16T23:50:23Z`).*

- **Configuration:** model `qwen4-35b-a3b`, 3 network-engineering prompts x 3 runs = 9 completions, `enable_thinking=false`, `stream=true`, `max_tokens=192`, `temperature=0.2`.
- **Methodology:** `TTFT` is measured client-side from HTTP POST start to the first non-empty SSE content delta (so it includes HTTPS tunnel latency); `prompt_tok_s` and `gen_tok_s` come directly from `llama-server`'s `timings` object (`prompt_per_second`, `predicted_per_second`).

### 4.1 Per-Prompt and Overall Medians (9 Completions)

| Prompt ID | Label | Prompt / Comp Tok | Median TTFT (s) | Median Prompt (tok/s) | Median Gen (tok/s) | Median Wall (s) |
|---|---|---:|---:|---:|---:|---:|
| `ospf_adjacency` | OSPF adjacency troubleshooting | 67 / 192 | `0.2490` | `48.91` | `37.21` | `5.4671` |
| `bgp_state_summary` | BGP state summary | 73 / 192 | `0.2643` | `50.04` | `36.96` | `5.4296` |
| `vyos_frr_routes` | VyOS/FRR route explanation | 85 / 192 | `0.2346` | `50.28` | `36.59` | `5.4514` |
| **Overall Median (9 runs)** | **All 3 prompts** | **73 / 192** | **`0.2490`** | **`50.04`** | **`36.96`** | **`5.4514`** |

- Total wall-clock duration across all 9 completions: **`50.112 s`**.

### 4.2 Full Per-Run Breakdown (Cold Run 1 vs. Warm KV-Cached Runs 2–3)

| Run | Prompt ID | Prompt Tok | Eval Tok | Cached Tok | Comp Tok | TTFT (s) | Prompt (ms) | Prompt (tok/s) | Predict (ms) | Gen (tok/s) | Wall (s) |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 (cold) | `ospf_adjacency` | 67 | 54 | 13 | 192 | `0.8256` | `626.50` | `86.19` | `5133.06` | `37.21` | `5.9548` |
| 1 (cold) | `bgp_state_summary` | 73 | 60 | 13 | 192 | `0.8110` | `545.91` | `109.91` | `5363.68` | `35.61` | `6.1726` |
| 1 (cold) | `vyos_frr_routes` | 85 | 72 | 13 | 192 | `0.7050` | `557.04` | `129.25` | `5307.96` | `35.98` | `6.0070` |
| 2 (warm) | `ospf_adjacency` | 67 | 4 | 63 | 192 | `0.2218` | `81.78` | `48.91` | `5247.53` | `36.40` | `5.4671` |
| 2 (warm) | `bgp_state_summary` | 73 | 4 | 69 | 192 | `0.2643` | `95.33` | `41.96` | `5168.38` | `36.96` | `5.4296` |
| 2 (warm) | `vyos_frr_routes` | 85 | 4 | 81 | 192 | `0.2333` | `79.56` | `50.28` | `5219.52` | `36.59` | `5.4514` |
| 3 (warm) | `ospf_adjacency` | 67 | 4 | 63 | 192 | `0.2490` | `92.47` | `43.26` | `5027.42` | `37.99` | `5.2746` |
| 3 (warm) | `bgp_state_summary` | 73 | 4 | 69 | 192 | `0.2446` | `79.93` | `50.04` | `4948.56` | `38.60` | `5.1906` |
| 3 (warm) | `vyos_frr_routes` | 85 | 4 | 81 | 192 | `0.2346` | `81.16` | `49.29` | `4933.43` | `38.72` | `5.1645` |

**Why Run 1 and Runs 2–3 behave differently (KV prefix caching):**
- On **Run 1 (cold)**, only the 13-token shared system-prompt prefix was cached. `llama-server` evaluated 54, 60, and 72 new prompt tokens at **`86.19`**, **`109.91`**, and **`129.25 tok/s`** (matching the baseline `50–125 tok/s` range), with client-side TTFT of **`0.7050–0.8256 s`**.
- On **Runs 2 and 3 (warm)**, `llama-server`'s slot KV prefix cache reused **63, 69, and 81 cached tokens** and evaluated only **4 trailing tokens** per prompt. That cut prompt evaluation time from ~`546–627 ms` down to ~`80–95 ms`, cutting client-side TTFT roughly 3x to **`0.2218–0.2643 s`**. Because dividing just 4 tokens by ~80–95 ms of fixed per-batch overhead yields ~`42–50 tok/s`, the warm `prompt_tok_s` number looks lower even though the actual prefill latency dropped by ~6x.
- Token generation stayed consistent across all 9 runs (**`35.61–38.72 tok/s`**, median **`36.96 tok/s`**).

---

## 5. Live 3-Router NetOps Health Verdict & Deterministic Scorecard (`client/netops_ask.py`)

*Sources: `results/netops_run_1.json`, `results/netops_run_2.json`, `results/netops_run_3.json`.*

`netops_ask.py` runs strictly read-only `show` commands (`show ip ospf neighbor`, `show bgp summary`, `show ip route`) across three live GNS3 routers through the lab `ci` node, sends the raw outputs to `qwen4-35b-a3b` (`enable_thinking=false`, `temperature=0.2`) for a structured JSON health verdict, and scores the model's JSON field-by-field against a deterministic parser on the exact same raw output (32 checks per run).

### 5.1 Live Topology Deterministic Ground Truth

| Router | Platform / Role | Router ID / AS | OSPF State | BGP State | Active FIB (`>*`) Routes | Total Route Lines | Expected Routes Present |
|---|---|---|---|---|---:|---:|---|
| `vyos-r1` | VyOS 1.5 (`branch-edge`) | `10.255.0.1` / — | `healthy` (1 neighbor: `10.255.0.2`, `Full/Backup`) | `not_configured` (`0` peers; `% BGP instance not found`) | `9` | `11` (`S`, `L *` non-selected) | `true` (`10.255.0.2/32`, `10.255.0.3/32`, `198.51.100.0/24`) |
| `frr-core` | FRR (`core`) | `10.255.0.2` / AS `65001` | `healthy` (1 neighbor: `10.255.0.1`, `Full/DR`) | `healthy` (1 peer: `10.23.0.2`, AS `65002`, `Established`, `PfxRcd=2`, `PfxSnt=7`) | `8` | `11` (3 non-selected `O` lines) | `true` (`10.20.0.0/24`, `10.255.0.1/32`, `10.255.0.3/32`, `198.51.100.0/24`) |
| `vyos-r2` | VyOS 1.5 (`far-edge`) | `10.255.0.3` / AS `65002` | `not_configured` (`0` neighbors; `% OSPF is not enabled in vrf default`) | `healthy` (1 peer: `10.23.0.1`, AS `65001`, `Established`, `PfxRcd=5`, `PfxSnt=7`) | `9` | `12` (`S`, `B inactive`, `L *` non-selected) | `true` (`10.20.0.0/24`, `10.255.0.1/32`, `10.255.0.2/32`) |

- Overall deterministic verdict: `overall_healthy=true`, `problems=[]`.

### 5.2 Per-Run Results (3 Live Runs)

| Run | Timestamp (UTC) | Score | Accuracy | Valid JSON / Fences | Collect (s) | LLM Wall (s) | Prompt Tok | Prompt (tok/s) | Comp Tok | Gen (tok/s) | Mismatches |
|---:|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 (`netops_run_1.json`) | `2026-12-16T23:53:14Z` | **32 / 32** | `100.0%` | `true` / `false` | `2.692` | `21.3200` | `3,781` | `436.35` | `470` | `38.14` | `0` |
| 2 (`netops_run_2.json`) | `2026-12-16T23:54:02Z` | **31 / 32** | `96.9%` | `true` / `false` | `3.085` | `18.9363` | `3,694` | `557.31` | `470` | `39.11` | `1` |
| 3 (`netops_run_3.json`) | `2026-12-16T23:54:19Z` | **31 / 32** | `96.9%` | `true` / `false` | `2.652` | `13.9322` | `3,694` | `624.64` | `280` | `36.76` | `1` |
| **Aggregate (3 runs)** | — | **94 / 96** | **`97.9%`** | **3/3 valid, 0 fences** | `2.65–3.09` | `13.93–21.32` | `3,694–3,781` | `436.4–624.6` | `280–470` | `36.76–39.11` | **`2`** |

*(Run 3 emitted minified JSON at 280 completion tokens instead of pretty-printed JSON at 470 tokens, reducing LLM wall time to `13.93 s` while remaining valid JSON.)*

### 5.3 Honest Mismatch Log (Every Error Across All 3 Runs)

| Run | Field | Deterministic Ground Truth | Model Output | Root Cause |
|---:|---|---:|---:|---|
| 1 | *(none)* | — | — | All 32/32 checks matched |
| 2 | `frr-core.active_route_count` | `8` | `9` | Off-by-one miscount of `>*` lines in FRR FIB output |
| 3 | `frr-core.active_route_count` | `8` | `9` | Off-by-one miscount of `>*` lines in FRR FIB output |

**Why this specific mismatch happened:**
In `frr-core`'s `show ip route` output, FRR displays **11 total route lines**: **8 selected FIB routes (`>*`)** interleaved with **3 non-selected `O` lines** (`O   10.12.0.0/30`, `O   10.23.0.0/30`, and `O   10.255.0.2/32`, which are superseded by directly connected `C>*` entries):

```text
K>* 0.0.0.0/0 [0/200] via 10.12.0.1, eth0
O   10.12.0.0/30 [110/10] is directly connected, eth0
C>* 10.12.0.0/30 is directly connected, eth0
O>* 10.20.0.0/24 [110/11] via 10.12.0.1, eth0
O   10.23.0.0/30 [110/10] is directly connected, eth1
C>* 10.23.0.0/30 is directly connected, eth1
O>* 10.255.0.1/32 [110/10] via 10.12.0.1, eth0
O   10.255.0.2/32 [110/0] is directly connected, lo
C>* 10.255.0.2/32 is directly connected, lo
B>* 10.255.0.3/32 [20/0] via 10.23.0.2, eth1
B>* 198.51.100.0/24 [20/0] via 10.23.0.2, eth1
```

- **What the model got 100% right (3/3 runs):** valid raw JSON with zero markdown fences; every OSPF status, neighbor count, and neighbor router ID; every BGP status, peer count, remote AS, `Established` state, and received prefix count (`2` on `frr-core`, `5` on `vyos-r2`, never confusing `State/PfxRcd` with `PfxSnt` `7`); `not_configured` classification for absent protocols (`vyos-r1` BGP, `vyos-r2` OSPF); all expected-route presence checks; zero hallucinated problems; and `overall_healthy=true`.
- **What deterministic verification caught:** on 2 of 3 runs, the 2-bit quantized model running with `enable_thinking=false` counted `9` active `>*` routes on `frr-core` instead of `8`. This confirms why network automation should pair LLM triage with deterministic parsers as the verification gate whenever exact counts matter.

---

## 6. Independent End-to-End Verification Re-Run & Secret Audit

After all scripts and documentation were completed, an independent verifier re-ran `demo/01_api_check.sh`, `demo/02_bench.sh`, and `demo/03_netops_ask.sh` live in the VM with no arguments and audited both the VM lab directory and the local workspace for any key or URL leakage:

| Check | Outcome | Observed Result |
|---|---|---|
| `demo/01_api_check.sh` | **PASS** (exit `0`) | No key -> `401`, wrong key -> `401`, valid key -> `200`, `models=['qwen4-35b-a3b']` |
| `demo/02_bench.sh` | **PASS** (exit `0`) | 9 warm runs: overall median TTFT `0.285 s`, Prompt `47.6 tok/s`, Gen `36.8 tok/s` (`35.5–40.7 tok/s`), Wall `5.47 s`, total `48.42 s` |
| `demo/03_netops_ask.sh` | **PASS** (exit `0`) | Live collection `3.407 s`; model scorecard **32 / 32 (`100.0%`)**, `valid_json=True`, `0` mismatches, elapsed `12.4536 s`, prompt `3,694 tok (682.04 tok/s)`, gen `280 tok (41.05 tok/s)` |
| Demo UX & light-theme audit | **PASS** | All 3 scripts echo commands (`$ python3 -m client.*`), dark-foreground ANSI only (`0` dark backgrounds), `0` pauses, LF-only |
| Secret & URL scan — VM `~/qc-lab` (excl. `.env`) | **PASS** | `19` files scanned against actual `.env` key, URL, tunnel hostname, `ci_ip`, and guest IPv4s -> **`0` matches** |
| Secret & URL scan — captured demo logs (`01..03`) | **PASS** | `3` live stdout/stderr logs scanned (then deleted) -> **`0` matches** |
| Secret & URL scan — workspace (excl. `.git`, `GUEST_IP.txt`) | **PASS** | `22` files scanned against actual `.env` values over SSH stdin -> **`0` matches** |
| Hygiene & parity audit | **PASS** | No `.env`, `__pycache__`, `*.pyc`, binaries, `*.gguf`, or `*.tgz` in workspace; all `client/*.py`, `demo/*.sh`, `.env.example`, and `netops_run_{1,2,3}.json` byte-identical with `~/qc-lab` |

