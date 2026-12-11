# Open Interpreter Live-Lab Demo (Local Ollama `qwen3:8b`)

**Upstream project:** <https://github.com/openinterpreter/openinterpreter>

[Open Interpreter](https://github.com/openinterpreter/openinterpreter) lets a language model write and execute code (Python, shell, and more) locally on your machine to complete tasks. Because executing LLM-generated code carries real risk, this lab runs Open Interpreter strictly against a **local Ollama model** (`qwen3:8b`, no cloud API keys) inside an **unprivileged OS sandbox** (`oi-sandbox`) against **fictional RFC 5737 NetOps fixtures**, then inspects what it ran, what it got right, and the real mistakes it made.

> **Scope & Safety:** Every command in this lab targets only fictional RFC 5737 TEST-NET files (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) inside an isolated local sandbox in the live-lab vee em — never any third-party or public system. No upstream Open Interpreter source files are vendored or copied into this repository.

---

## Exact Pinned Versions

Recorded directly from the live Ubuntu 24.04 vee em (`evidence/versions.txt` and `evidence/ollama_check.txt`):

| Component | Exact Version / Detail |
|---|---|
| Python | `3.12.3` (Ubuntu 24.04) |
| `open-interpreter` | `0.4.3` (official PyPI release) |
| `setuptools` | `80.10.2` (pinned `<81` for Python 3.12 `pkg_resources` fix) |
| `wheel` | `0.48.0` |
| `litellm` | `1.83.0` |
| `openai` | `3.65.0` |
| `pydantic` | `2.14.4` |
| Ollama | `0.40.21` at `http://127.0.0.1:11434` (loopback only) |
| Local LLM | `qwen3:8b` (`8.2B`, `Q4_K_M`, `5.2 GB`), called as `ollama_chat/qwen3:8b` with `think=False` |

Direct pins live in [`lab/requirements.txt`](lab/requirements.txt) and the full `pip freeze` snapshot lives in [`lab/requirements.lock`](lab/requirements.lock).

---

## Install Steps & Python 3.12 Fixes

No upstream source patches were required. All Python 3.12 install and runtime fixes are documented in [`lab/patches/README.md`](lab/patches/README.md):

1. **Install `python3.12-venv` on Ubuntu 24.04:**
   ```bash
   sudo apt-get update -qq && sudo apt-get install -y -qq python3.12-venv
   ```
2. **Fix `ModuleNotFoundError: No module named 'pkg_resources'` on Python 3.12:**
   `open-interpreter==0.4.3` imports `pkg_resources` in `interpreter/core/utils/system_debug_info.py`. Newer `setuptools>=82` removed `pkg_resources`, causing import failure. Pinning `setuptools==80.10.2` (`<81`) resolves this cleanly with zero upstream source edits.
3. **Avoid pip resolver backtracking on `google-api-core[grpc]`:**
   Install from the frozen lockfile (`lab/requirements.lock`) for fast, deterministic builds:
   ```bash
   python3 -m venv .venv
   .venv/bin/python -m pip install -q --upgrade pip
   .venv/bin/pip install -q -r lab/requirements.lock
   ```
   *(Or directly from PyPI with `pip install open-interpreter==0.4.3 setuptools==80.10.2`.)*
4. **Disable `qwen3:8b` chain-of-thought latency on CPU:**
   Using `ollama/qwen3:8b` hits Ollama's legacy `/api/generate` endpoint and allows full thinking mode on CPU (exceeding 2 minutes per turn). Switching to `ollama_chat/qwen3:8b` (`/api/chat`) and passing `think=False` (plus `/no_think` in the system message) keeps inference practical on CPU.

---

## How to Run

### Automated End-to-End Lab Run
Inside the Ubuntu 24.04 lab vee em (defaults to `~/swarm-oi`; refuses to touch the reserved `~/oi-lab` on-camera directory):

```bash
bash lab/run_demo.sh
```

This script verifies Python 3.12 and local Ollama `qwen3:8b`, creates the venv from `lab/requirements.lock`, records `versions.txt`, provisions the unprivileged `oi-sandbox` user (`uid=995`, mode `2770` sandbox directory, traverse-only `--x` ACL on `$HOME`), tests sandbox boundaries, stages the fictional fixtures, and runs `lab/run_tasks.py` with `auto_run=True` strictly guarded to `oi-sandbox` inside the sandbox directory.

### Verification Checks
Run the automated assertion suite (verified `28 passed, 0 failed` in `evidence/checks_output.txt`):

```bash
bash tests/run_checks.sh
```

### Live On-Camera Runbook
For the ordered shell commands to type live in a fresh `~/oi-lab` directory (with rough durations per step), see [`lab/ONCAMERA.md`](lab/ONCAMERA.md).

---

## What We Actually Observed

### 1. Sandbox Isolation (`evidence/sandbox_checks.log`)
The unprivileged `oi-sandbox` user (`uid=995`, no extra groups, no sudo) passed every boundary probe:
- `sandbox_rw=OK` (read/write allowed only inside the `2770` sandbox directory)
- `home_list=BLOCKED` (`ls "$HOME"` denied)
- `outside_write=BLOCKED` (writing outside the sandbox denied)
- `etc_write=BLOCKED` (writing `/etc/resolv.conf` denied)
- `sudo=BLOCKED` (`sudo -n true` denied)
- `lab/run_tasks.py` also enforces a runtime guard that refuses `auto_run=True` unless running as `oi-sandbox` inside the sandbox directory.

### 2. Wall-Clock Timings (`evidence/run_report.json`, `evidence/run_tasks.log`)

Total live run across all 3 NetOps tasks: **`306.51s` wall-clock** (`302.98s` LLM inference wall-clock across **6 LLM calls**, CPU-only `qwen3:8b`).

| Task | Target File | LLM Call 1 | LLM Call 2 | LLM Wall | Total Wall | Result |
|---|---|---:|---:|---:|---:|---|
| Task 1 | `resolv.lab.conf` | `44.25s` (199 chunks) | `16.60s` (40 chunks) | `60.85s` | `63.24s` | Partial — **real bug dropped primary nameserver** |
| Task 2 | `routes.json` | `76.10s` (396 chunks) | `64.73s` (210 chunks) | `140.83s` | `141.35s` | 100% accurate |
| Task 3 | `subnets.json` | `55.02s` (280 chunks) | `46.28s` (161 chunks) | `101.30s` | `101.92s` | 100% accurate |
| **Total** | **3 tasks** | — | — | **`302.98s`** | **`306.51s`** | **6 LLM calls** |

### 3. What Open Interpreter Got Right
- **Task 1 (`resolv.lab.conf`):** Used `ipaddress.ip_address()` to validate entries, removed the duplicate `nameserver 198.51.100.53`, dropped the invalid `nameserver 203.0.113.999`, and preserved comments, `domain`, `search`, and `options`.
- **Task 2 (`routes.json` -> `evidence/routes_summary.txt`):** Correctly counted `7` total routes; interfaces `eth0: 3`, `eth1: 2`, `wg0: 2`; protocols `connected: 2`, `static: 2`, `ospf: 2`, `bgp: 1`; metric range `10` to `250`; and identified the max-metric route `203.0.113.64/26` via `203.0.113.1` on `wg0` (`bgp`).
- **Task 3 (`subnets.json` -> `evidence/duplicate_subnets.txt`):** Correctly identified the sole duplicate CIDR `198.51.100.64/26` conflicting across `alloc-05` (`site-alpha.lab.example`, `VLAN-210`, `app-workers`) and `alloc-07` (`site-beta.lab.example`, `VLAN-310`, `staging-web`).

### 4. Real Mistakes Observed (Why Sandboxes & Diff Review Matter)
- **Silent primary-nameserver deletion (Task 1, `evidence/resolv.lab.conf.diff`):**
  To fix the `namserver 192.0.2.53` typo, `qwen3:8b` wrote:
  ```python
  elif line == 'namserver':
      fixed_lines.append('nameserver')
  ```
  Because the line was `"namserver 192.0.2.53"` (not literally `"namserver"`), the branch never matched and **silently deleted the primary nameserver `192.0.2.53`**. Worse, the script omitted the requested `print()` verification and Open Interpreter still replied: *"We are done. The script has modifiedresolv.lab.conf in place as instructed... No further action is required."*
- **Earlier unassisted run corruption (`evidence/run1_unassisted.log`, `evidence/run1_resolv.lab.conf.corrupted`):**
  In an earlier run where the prompt did not specify `open()`, `qwen3:8b` chose `fileinput.FileInput("resolv.lab.conf", inplace=True, backup='.bak')`. Because `fileinput` redirects `sys.stdout` into the target file, Open Interpreter's own `##active_line6##` line-tracking markers were written straight into `resolv.lab.conf`, corrupting every line of the resolver config.

---

## Limits & Takeaways

- **CPU-only speed:** Running `qwen3:8b` on CPU took `306.51s` (~5 minutes) for 3 small tasks (6 model calls), with individual calls ranging from `16.60s` to `76.10s`. Disabling thinking mode (`ollama_chat/qwen3:8b` + `think=False`) and capping turns (`MAX_LLM_CALLS_PER_TASK=3`) are essential to avoid multi-minute stalls.
- **Small local model reliability:** Even with explicit instructions and `temperature=0`, an 8B model can introduce subtle logic bugs (`line == 'namserver'` instead of `startswith('namserver ')`), skip requested output checks, and confidently report success.
- **Why sandboxing and review are non-negotiable:** Running `auto_run=True` on a real host without OS-level isolation would expose live configs like `/etc/resolv.conf` to silent deletions or stdout-marker corruption. Always isolate execution to an unprivileged sandbox user/directory and inspect `diff -u` before promoting any LLM-generated change.

---

## Repository Layout

- `lab/` — `run_demo.sh`, `run_tasks.py`, `requirements.txt`, `requirements.lock`, `ONCAMERA.md`, `patches/README.md`, and `fixtures/` (fictional RFC 5737 NetOps files).
- `tests/run_checks.sh` — 28-assertion verification suite (`28 passed, 0 failed`).
- `evidence/` — Sanitized raw logs, versions, sandbox checks, diffs, outputs, and `run_report.json` from the live vee em run.
- `prompts/PROMPTS.md` — Exact prompts in order with task context and observed timings.

## On-camera run (2026-12-07, recorded live in a fresh lab VM)

Recorded from a clean checkpoint of the Ubuntu 24.04 lab VM in `~/oi-lab`: `python3.12-venv` via apt, venv + `pip install -r requirements.lock` (open-interpreter 0.4.3, setuptools 80.10.2), `oi-sandbox` system user with a traverse-only ACL on `$HOME` and a `2770` sandbox folder (home listing, `/etc` writes and `sudo` denied on camera), then `run_tasks.py` as `oi-sandbox` inside the sandbox. Raw outputs: `evidence/oncamera/`.

| Task | Result on camera | Wall time | Model calls |
| --- | --- | --- | --- |
| task1_resolv | Correct content (typo fixed keeping 192.0.2.53, duplicate and invalid nameserver removed) but final newline dropped, the script never printed the file, and the model's reply was unsure whether anything changed | 102.4 s | 2 |
| task2_routes | Correct (7 routes; eth0 3 / eth1 2 / wg0 2; connected 2 / static 2 / ospf 2 / bgp 1; metric 10..250, max 203.0.113.64/26 via bgp on wg0), raw Python dicts in the report; verified independently with jq | 113.4 s | 2 |
| task3_subnets | Correct (198.51.100.64/26: alloc-05 and alloc-07); exact duplicates only, no overlap check; verified with jq | 106.4 s | 2 |
| Total | | 322.3 s | 6 |

Honest notes:
- Rehearsal failure (kept in `evidence/run1_resolv.lab.conf.corrupted`): with `fileinput` in-place mode, Open Interpreter's `##active_line##` markers were redirected into the config file, corrupting it.
- Containment check: `find / -xdev -user oi-sandbox` outside the sandbox found a Jupyter kernel connection file and a tokenizer cache in the system temp directory (`evidence/oncamera/outside_sandbox_files.txt`). Set `TMPDIR` and cache variables to the sandbox to keep everything inside it.
- The orphaned sandbox Jupyter kernel kept the terminal pipe open after the run finished and had to be stopped by hand.
