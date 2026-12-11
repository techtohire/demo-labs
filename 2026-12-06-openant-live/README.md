# OpenAnt (`knostic/OpenAnt`) + Local Ollama (`qwen3:8b`) Live Security Lab

A reproducible, local-only hands-on lab for **[OpenAnt](https://github.com/knostic/OpenAnt)** — an open-source, two-stage AI application-security agent — running completely locally against **Ollama (`qwen3:8b`)** on an isolated Ubuntu 24.04 lab vee em.

> **Scope & Safety Notice:** Every server, proxy, HTTP request, and security scan in this lab runs **strictly on `127.0.0.1`** inside an isolated local Ubuntu 24.04 lab vee em against targets we start ourselves, using RFC 5737 documentation IPs (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) and `.lab.test` hostnames. **Never target third-party or public systems.**

---

## What OpenAnt Is

[OpenAnt](https://github.com/knostic/OpenAnt) is an open-source two-stage AI application-security agent that analyzes source code in two distinct phases:

1. **Stage 1 — LLM Vulnerability Detection (`analyze`):** Parses the repository into code units, builds application context (`app-context`) and agentic code enrichment (`enhance`), and evaluates each reachable unit for security flaws.
2. **Stage 2 — Attacker-Simulation Verification (`verify`):** Runs an attacker-model simulation (`--verify`) against Stage 1 findings to confirm exploitability or drop false positives before generating reports (`build-output`, `report`).

### Important Packaging Note (Do NOT Install from PyPI)

- **Upstream repository:** `https://github.com/knostic/OpenAnt`
- **Pinned commit:** `22c2003a1cc181a4a564ce55aba575f1a77afb85`
- **Do NOT run `pip install openant` from PyPI.** PyPI's `openant` package is an unrelated ANT+ fitness/sensor library. In this lab, we clone `knostic/OpenAnt` at the pinned commit and install `./libs/openant-core` directly into a Python virtual environment, which provides the `openant` CLI (`openant==0.1.0`).

---

## Recorded Versions

All versions below were captured directly during the verified lab run in [`evidence/versions.txt`](evidence/versions.txt):

| Component | Recorded Version / Pin |
| --- | --- |
| Upstream repo | `https://github.com/knostic/OpenAnt` |
| Pinned commit | `22c2003a1cc181a4a564ce55aba575f1a77afb85` |
| Installed package (`libs/openant-core`) | `openant==0.1.0` |
| Python | `Python 3.12.3` |
| Flask | `Flask==3.1.0` |
| Werkzeug | `Werkzeug==3.1.3` |
| Ollama | `ollama 0.40.21` |
| Local LLM model | `qwen3:8b` (`500a1f067a9f`, `5.2 GB`) |

---

## Repository Layout

- `lab/pins.env` — Pinned upstream repo/commit, model name, and `127.0.0.1`-only endpoints.
- `lab/requirements.txt` — Flask and Werkzeug pins for the target NetOps web app.
- `lab/openant_config.json` — OpenAnt v2 config mapping all 7 pipeline phases to local Ollama `qwen3:8b` via `http://127.0.0.1:11435/v1`.
- `lab/ollama_proxy.py` — Zero-patch local proxy (`127.0.0.1:11435` -> `127.0.0.1:11434`) that injects `"reasoning_effort": "none"` on `/v1/chat/completions` and logs per-call timings to `model_timings.jsonl`.
- `lab/app_vuln/app.py` — Intentionally vulnerable NetOps Flask app (`127.0.0.1:5050`):
  - `/api/ping` — OS command injection (`subprocess.check_output(..., shell=True)`, CWE-78).
  - `/api/device` — SQL injection (unparameterized SQLite query string interpolation, CWE-89).
  - `/api/status` — Safe control/decoy route (`SAFE_HOSTNAME_RE` allowlist + parameterized SQLite query).
- `lab/app_fixed/app.py` — Remediated NetOps Flask app (`SAFE_HOSTNAME_RE` + `subprocess.run(..., shell=False)` with list args on `/api/ping`, and `SAFE_HOSTNAME_RE` + parameterized SQL on `/api/device`).
- `lab/run_demo.sh` — End-to-end automated runner (install, config, proxy, live smoke tests, and both OpenAnt two-stage scans).
- `lab/ONCAMERA.md` — Ordered interactive command runbook with step-by-step durations.
- `testdata/devices.json` — 6 synthetic NetOps devices (RFC 5737 IPs + `.lab.test` hostnames).
- `testdata/sample_queries.json` — 6 labeled `127.0.0.1`-only test cases (benign, SQLi, CMDi, safe decoy).
- `tests/run_checks.sh` — Verification suite checking pins, loopback-only bindings, live smoke outputs, and scan artifacts.
- `prompts/PROMPTS.md` — Ordered documentation of OpenAnt's local pipeline phases, warm-up call, and demo queries.
- `evidence/` — Sanitized raw outputs, reports, smoke logs, and model timing logs from the verified run.

---

## Why the Local Ollama Proxy (`127.0.0.1:11435`) Exists

On CPU-only hardware, `qwen3:8b` defaults to emitting long internal reasoning chains on `/v1/chat/completions`, which makes each call ~20 seconds even for tiny prompts (`19.65s`–`20.80s` in our pre-run benchmark when reasoning is enabled). Passing `"reasoning_effort": "none"` drops a warm probe to **`0.37s`** (~**54x faster**) while preserving OpenAI-compatible tool calls.

Because stock `OllamaAdapter.complete()` in `openant-core` does not send `"reasoning_effort": "none"`, `lab/ollama_proxy.py` sits locally on `127.0.0.1:11435`, injects `"reasoning_effort": "none"` into `/v1/chat/completions` POST bodies, forwards to `http://127.0.0.1:11434`, and records every call's elapsed time, status code, finish reason, and token counts to `model_timings.jsonl` — requiring **zero patches to upstream OpenAnt**.

---

## Install & Run

### Interactive Step-by-Step Runbook

Follow [`lab/ONCAMERA.md`](lab/ONCAMERA.md) for the exact ordered commands (install `python3-venv`/`python3-pip`, clone `knostic/OpenAnt` at `22c2003a1cc181a4a564ce55aba575f1a77afb85`, `pip install ./libs/openant-core`, copy `lab/openant_config.json` to `~/.config/openant/config.json`, start `lab/ollama_proxy.py`, run live `curl` checks on `127.0.0.1:5050`, and run `openant scan`).

### Automated End-to-End Run

Inside the Ubuntu 24.04 lab vee em (with Ollama running and `qwen3:8b` pulled):

```bash
LAB_DIR=~/swarm-ant bash ~/swarm-ant/lab/run_demo.sh
```

Notes on CLI behavior:
- We pass `--workers 1` because Ollama runs CPU-only in this vee em (OpenAnt defaults to 8 concurrent workers).
- OpenAnt exit codes: `0` = clean, `1` = vulnerabilities found (expected on `app_vuln`), `2` = error.

### Verification Suite

```bash
LAB_DIR=~/swarm-ant bash ~/swarm-ant/tests/run_checks.sh
```

---

## Observed Results

All numbers, HTTP responses, and verdicts below come directly from `evidence/`.

### 1. Vulnerable App (`lab/app_vuln/app.py`)

**Live HTTP Smoke (`evidence/live_vuln_smoke.txt`, `127.0.0.1:5050`):**
- `GET /api/device?name=core-rtr-01.lab.test` -> `HTTP 200`, `count: 1` (`192.0.2.10`).
- `GET /api/device?name=core-rtr-01.lab.test' OR '1'='1` -> `HTTP 200`, **`count: 6`** (SQL injection dumped all 6 devices).
- `GET /api/ping?host=127.0.0.1` -> `HTTP 200`, `reachable: true`.
- `GET /api/ping?host=127.0.0.1; echo lab-marker-ok` -> `HTTP 200`, output included **`lab-marker-ok`** (command injection confirmed).
- `GET /api/status?name=edge-fw-01.lab.test` -> `HTTP 200` (`198.51.100.1`).
- `GET /api/status?name=edge-fw-01.lab.test' OR '1'='1` -> **`HTTP 400`** (`{"error":"invalid hostname"}`, safe decoy blocked injection).

**OpenAnt Two-Stage Scan (`evidence/scan_vuln/`, exit code `1`, wall-clock `3390s` / ~56.5 min):**

| Code Unit | Stage 1 (`results.json`) | Stage 2 (`results_verified.json`) | CWE / Severity | Notes |
| --- | --- | --- | --- | --- |
| `app.py:api_ping` | `VULNERABLE` | `agreed` (verified) | CWE-78 (high) | Confirmed OS command injection (`shell=True`) |
| `app.py:api_device` | `VULNERABLE` | `agreed` (verified) | CWE-89 (critical) | Confirmed SQL injection (string interpolation) |
| `app.py:api_status` | `SAFE` | `agreed` | — | Safe decoy correctly kept safe |
| `app.py:init_db` | `SAFE` | `agreed` | — | Startup DB seed |
| `app.py:get_db` | `SAFE` | `agreed` | — | SQLite connection helper |
| `app.py:__module__` | `SAFE` | `unverified` (disagreed) | CWE 0 (high, derived) | Flagged under *Not Confirmed* for manual review |

### 2. Remediated App (`lab/app_fixed/app.py`)

**Live HTTP Smoke (`evidence/live_fixed_smoke.txt`, `127.0.0.1:5050`):**
- `GET /api/device?name=core-rtr-01.lab.test' OR '1'='1` -> **`HTTP 400`** (`{"error":"invalid name parameter"}`).
- `GET /api/ping?host=127.0.0.1; echo lab-marker-ok` -> **`HTTP 400`** (`{"error":"invalid host parameter"}`).
- Benign `/api/device`, `/api/ping`, and `/api/status` requests all returned `HTTP 200`, and SQLi on `/api/status` remained blocked with `HTTP 400`.

**OpenAnt Two-Stage Re-Scan (`evidence/scan_fixed/`, exit code `1`, wall-clock `2965s` / ~49.4 min):**

| Code Unit | Stage 1 (`results.json`) | Stage 2 (`results_verified.json`) | CWE / Severity | Notes |
| --- | --- | --- | --- | --- |
| `app.py:api_device` | `PROTECTED` | `PROTECTED` | — | **CWE-89 cleared!** |
| `app.py:api_ping` | `VULNERABLE` | `agreed` (FP) | CWE-78 (critical) | 8B false positive: model claimed `SAFE_HOSTNAME_RE` was undefined and missed `shell=False` list args |
| `app.py:api_status` | `VULNERABLE` | `agreed` (FP) | CWE-89 (critical) | 8B false positive: model claimed SQL was not parameterized despite `?` placeholder |
| `app.py:init_db` / `get_db` / `__module__` | `SAFE` | `SAFE` | — | Clean |

### 3. Per-Step & Model-Call Timings

From `evidence/run_summary.txt`, `evidence/scan_vuln/pipeline_output.json`, `evidence/scan_fixed/pipeline_output.json`, and `evidence/timings_summary.txt`:

| Pipeline Step | `scan_vuln` | `scan_fixed` |
| --- | --- | --- |
| `parse` | `0.09s` | `0.07s` |
| `app-context` | `81.00s` (1.4m) | `53.94s` |
| `enhance` | `1071.42s` (17.9m) | `1095.10s` (18.3m) |
| `analyze` (Stage 1) | `701.44s` (11.7m) | `728.24s` (12.1m) |
| `verify` (Stage 2) | `935.64s` (15.6m) | `721.52s` (12.0m) |
| `build-output` | `0.01s` | `0.01s` |
| `report` | `595.98s` (9.9m) | `360.85s` (6.0m) |
| **Total wall-clock** | **`3390s` (~56.5 min)** | **`2965s` (~49.4 min)** |

**Ollama `qwen3:8b` Call Summary (`evidence/timings_summary.txt`):**
- **Total calls:** `147 / 147` HTTP `200` (`finish_reason`: `121` `tool_calls`, `23` `stop`, `3` `length`)
- **Latency:** sum `6767.961s`, min `0.418s`, median `23.287s`, avg `46.041s`, p95 `131.060s`, max `313.744s`
- **Tokens:** `345,797` prompt tokens + `12,363` completion tokens = `358,160` total tokens (`$0.00` API cost)

---

## Honest Limits & Practical Takeaways

1. **CPU-only wall-clock time is long:** Even with `"reasoning_effort": "none"` (a 54x speedup on short probes) and a 141-line Flask file, running all 7 OpenAnt phases locally on CPU-only `qwen3:8b` took **56.5 minutes** for `app_vuln` and **49.4 minutes** for `app_fixed` across **147 model calls** (average **46.0s**, max **313.7s**). For larger codebases, GPU acceleration or a faster hosted model is needed.
2. **Small 8B same-model verification still produces false positives:** Both scans ran with `same_model_verification: true` (as OpenAnt itself warns in `SUMMARY_REPORT.md`: *"Stage 2 ran on the same model as Stage 1 and is not an independent instrument"*). While `qwen3:8b` caught both real flaws in `app_vuln` and cleared `api_device` to `PROTECTED` in `app_fixed`, it hallucinated flaws on remediated `api_ping` and `api_status`.
3. **Always pair AI static scanning with live runtime verification:** Our 3-second local HTTP smoke test on `127.0.0.1:5050` immediately proved that both SQL injection and command injection were blocked with HTTP 400 in `app_fixed`. Static AI triage narrows where to look; automated runtime tests prove whether a fix actually holds.

## On-camera live run (video, 2026-12-07/08)

The video records a clean install in a fresh `~/openant-lab` inside a restored Ubuntu 24.04 lab vee em
(OpenAnt cloned at commit `22c2003a1cc181a4a564ce55aba575f1a77afb85`, `libs/openant-core` installed into a venv, Flask 3.1.0),
the thinking-off proxy on `127.0.0.1:11435`, the lab app on `127.0.0.1:5050`, and two scans with
`openant scan <app> -l python --verify --llm-config local --workers 1`. Raw outputs are in [`evidence/on-camera/`](evidence/on-camera/)
(SQLite files and pid files omitted).

On camera we did **not** use `lab/run_demo.sh` (it removes old outputs with `rm`); instead the commands were typed step by step with
the small helpers in `lab/live/` (`start_proxy.sh`, `start_app.sh`, `smoke.sh`, `stop_app.sh`) and, after the run, `lab/phaseb/`
(`summary2.py` lines up stage-1 vs stage-2 verdicts incl. OpenAnt's own retry; `recheck_cmdi.sh` re-shows the end of the
command-injection reply because `smoke.sh` truncates each reply at 150 characters).

| Unit | Scan 1 `app_vuln` stage 1 -> stage 2 | Scan 2 `app_fixed` stage 1 -> stage 2 |
| --- | --- | --- |
| `api_ping` (CWE-78 in vuln, fixed in fixed) | vulnerable -> agreed:vulnerable | vulnerable -> agreed:vulnerable (**false positive**) |
| `api_device` (CWE-89 in vuln, fixed in fixed) | error, retry vulnerable -> agreed:vulnerable | vulnerable -> agreed:vulnerable (**false positive**) |
| `api_status` (safe decoy) | safe -> incomplete:inconclusive (needs review) | protected |
| `init_db` | safe -> agreed:safe | inconclusive -> incomplete:vulnerable |
| `get_db` / `__module__` | safe / safe -> incomplete:protected | safe -> agreed:safe / safe -> agreed:safe |

- Scan 1: exit 1, report total 1.0 h (enhance 31.7 min; one unit took 882 s). Scan 2: exit 1, report total 52.6 min, 3 units reported vulnerable.
- Live HTTP checks: vuln app SQLi returned all 6 rows and the CMDi reply ended with `lab-marker-ok`; fixed app rejected both payloads with HTTP 400.
- The generated disclosures contain invented "Tested: ... 2023-10-05" lines; review model-written disclosures before use.
- Results vary run to run: in the swarm rehearsal (evidence/ above) the fixed `api_ping` was also flagged and the safe decoy was flagged and confirmed.
- Stage 2 runs on the same qwen3:8b model as stage 1 (OpenAnt's report says so), so it does not independently catch stage-1 mistakes.

Video: Private, awaiting review.
