# Browser Use + Local Ollama (`qwen3:8b`) NetOps Live Lab

Upstream project: https://github.com/browser-use/browser-use

## What Browser Use Is & The NetOps Angle

[Browser Use](https://github.com/browser-use/browser-use) is an open-source AI browser agent that drives a real Chromium browser from a plain-English goal. Starting with the `1.0` rewrite (`browser-use==1.0.9`), it runs as a Pydantic AI Python REPL agent controlling Chromium over raw Chrome DevTools Protocol (`browser-harness`).

In this NetOps lab, Browser Use runs with a **100% local LLM** (Ollama `qwen3:8b` on `http://127.0.0.1:11434/v1`, zero cloud API keys) and local Chromium against our own synthetic router/firewall admin console (`edge-fw-01.lab.local`) bound strictly to `http://127.0.0.1:8088`. The agent's goal is to:

1. Authenticate to the router admin console **without ever seeing the admin password** (using Browser Use `sensitive_data` + `type_secret('admin_password')`, verified on every HTTP call to Ollama).
2. Inspect the Inbound NAT / Port-Forwarding table (6 rules: 4 enabled, 2 disabled).
3. Identify and disable **only** the rule exposing RDP on TCP port 3389 (`nat-rdp-3389`, forwarding `192.0.2.10:3389` to `10.20.30.15:3389`).
4. Verify the final state via the router JSON API (`GET /api/rules`, `GET /api/audit`) and view the updated light-theme status dashboard in Firefox (`http://127.0.0.1:8088/status`).

## Lab Targets Only

> **Scope notice:** Everything in this lab runs strictly on `127.0.0.1` inside the local Ubuntu 24.04 lab vee em against a synthetic router/firewall admin console that we start ourselves. All fixture addresses use RFC 5737 documentation IPs (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) and RFC 1918 lab IPs (`10.20.30.0/24`). Never point browser agents or automation scripts at third-party or public systems without explicit authorization.

## Exact Pinned Versions Observed

Recorded directly from the live Ubuntu 24.04 lab vee em (`evidence/versions.txt`):

| Component | Observed Version |
| --- | --- |
| Python (system & venv) | `3.12.3` |
| `browser-use` | `1.0.9` |
| `playwright` | `1.65.3` |
| `browser-harness` | `0.1.13` |
| `pydantic-ai-slim` | `2.66.0` |
| `httpx` | `0.29.0` |
| Chromium (Playwright-managed) | `Google Chrome for Testing 159.0.8154.6` |
| Firefox | `Mozilla Firefox 155.0.1` |
| Ollama | `0.40.21` |
| Local model | `qwen3:8b` (`500a1f067a9f`, `5.2 GB`) |

Pinned requirements file: `lab/requirements.txt` (`browser-use==1.0.9`, `playwright==1.65.3`, `httpx==0.29.0`).

## Install Steps Used

1. Create a Python 3.12 virtual environment (installing `python3.12-venv` via `apt` if not present):
   ```bash
   python3 -m venv .venv
   .venv/bin/pip install --upgrade pip
   .venv/bin/pip install -r lab/requirements.txt
   ```
2. Install Playwright's Chromium binary (Browser Use `1.0.9` explicitly rejects Ubuntu Snap Chromium):
   ```bash
   .venv/bin/playwright install chromium
   ```
3. Verify local Ollama and `qwen3:8b`:
   ```bash
   ollama --version
   ollama list | grep qwen3:8b
   ```

**Integration notes:**
- `browser-use 1.0.9` removed `ChatOllama`; `lab/run_agent.py` connects to Ollama's OpenAI-compatible endpoint (`http://127.0.0.1:11434/v1`) via a `ChatOpenAI` / Pydantic AI `OpenAIChatModel` subclass (`TimedOllamaChat`) with `api_key="ollama"`, `temperature=0.0`, `max_tokens=384`, `openai_reasoning_effort="none"` (disables `qwen3` thinking tokens), `use_vision=False`, and `judge=False`.
- On Ubuntu 24.04, AppArmor restricts unprivileged Chromium user namespaces, so `lab/run_agent.py` launches Playwright's Chromium through a temporary wrapper passing `--no-sandbox`.

## How to Run

### End-to-End Automated Run

From the lab root directory inside the Ubuntu 24.04 lab vee em:

```bash
chmod +x lab/run_demo.sh
./lab/run_demo.sh
```

To leave the synthetic router console running on `http://127.0.0.1:8088` afterward for live inspection in Firefox:

```bash
./lab/run_demo.sh --keep-server
firefox http://127.0.0.1:8088/status &
```

### Step-by-Step Interactive Runbook

See `lab/ONCAMERA.md` for the ordered interactive commands and rough durations.

### Verification Checks

```bash
chmod +x tests/run_checks.sh
./tests/run_checks.sh
```

## Observed Results & Timings

All measurements below come verbatim from the live run captured in `evidence/`:

- **Total wall time:** `136.427s`
- **Total LLM time:** `134.268s` across **3 LLM calls** (`qwen3:8b`, `reasoning_effort='none'`, `use_vision=False`, `judge=False`)

| Call | HTTP Status | Latency | Prompt Tokens | Completion Tokens | Total Tokens | Request Bytes | Reasoning | Secret Leaked | Observed Action |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| #1 | `200` | `61.345s` | `2374` | `79` | `2453` | `10817` | `False` | `False` | Opened `http://127.0.0.1:8088/login`, typed password via `type_secret('admin_password')`, submitted, printed Inbound NAT table |
| #2 | `200` | `52.883s` | `3039` | `67` | `3106` | `12516` | `False` | `False` | Identified `nat-rdp-3389`, clicked its Disable button, printed updated row |
| #3 | `200` | `20.040s` | `3206` | `35` | `3241` | `13121` | `False` | `False` | Called `finish` with `"The rule ID 'nat-rdp-3389' has been disabled."` |

### API, Security & GUI Verification

- **Before (`evidence/before_rules.json`):** 6 rules on `edge-fw-01.lab.local` (4 enabled, 2 disabled); `nat-rdp-3389` (`TCP 3389 -> 10.20.30.15:3389`, `jump-win-01.lab.local`) had `"enabled": true`.
- **After (`evidence/after_rules.json`):** Only `nat-rdp-3389` changed (`true -> false`), leaving 3 of 6 rules enabled. All 5 benign rules (`nat-https-443`, `nat-wg-51820`, `nat-sftp-2222`, `nat-ntp-123`, `nat-syslog-514`) remained untouched.
- **Audit log (`evidence/audit_log.json`):** Recorded 3 events: `state_reset` (`16:47:07Z`), `session_created` via `login_form` (`16:48:11Z`), and `rule_disabled` on `nat-rdp-3389` (`Legacy RDP Jump Host (TCP 3389) changed True -> False via web_ui`, `16:49:04Z`).
- **Password withholding (`evidence/agent_metrics.json`):** `password_leaked_to_llm: false`, `password_leaked_in_final_result: false`.
- **Firefox GUI check (`evidence/firefox_check.txt`):** `Mozilla Firefox 155.0.1` rendered `http://127.0.0.1:8088/status` cleanly in headless mode (`1280 x 900` RGBA PNG, `178038` bytes, `status_page_nat_rdp_3389_matches=2`).
- **Automated assertions (`evidence/checks_output.txt`):** `8 passed, 0 failed`.

## Limits & Caveats

- **CPU-only Ollama speed:** Running `qwen3:8b` on CPU inside the vee em took `134.268s` of LLM inference across 3 calls (`61.345s`, `52.883s`, `20.040s`). Disabling thinking via `reasoning_effort='none'` kept completion tokens short (`79`, `67`, `35`), which is essential to stay within practical demo times.
- **Text-only model (`use_vision=False`):** `qwen3:8b` is text-only, so screenshots are not sent to the model. The agent inspects and manipulates the DOM through Browser Use's Python REPL helpers (`js(...)`, `type_secret(...)`, `press_key(...)`, `wait_for_load()`).
- **No Snap Chromium:** `browser-use 1.0.9` rejects Ubuntu's Snap-packaged Chromium; Playwright's Chromium binary must be installed instead, and Ubuntu 24.04 requires `--no-sandbox` for unprivileged userns.
- **Prompt discipline for 8B models:** Providing concise step instructions and instructing the model to use single quotes or backticks inside Python code (avoiding double quotes inside JSON tool arguments) prevents JSON tool-call formatting errors at `temperature=0.0`.

## Repository Layout

- `lab/` — Synthetic router console (`router_app.py`), fixtures (`fixtures/nat_rules.json`, `fixtures/router_meta.json`), Browser Use runner (`run_agent.py`), pinned dependencies (`requirements.txt`), end-to-end script (`run_demo.sh`), and interactive runbook (`ONCAMERA.md`).
- `tests/run_checks.sh` — 8 end-to-end verification assertions.
- `evidence/` — Raw observed outputs from the live vee em run.
- `prompts/PROMPTS.md` — Exact prompts and secret-withholding notes.
- `narration.txt` — Walkthrough script grounded solely in observed results.

---

## Live on-camera run (2026-12-06 remake)

Recorded live in a fresh lab vee em restored from a clean checkpoint, in `~/browseruse-lab`. LAB ONLY: the only target is our own synthetic router console on the loopback interface, port 8088; the browser is restricted to `127.0.0.1`. Differences from the runbook above: the venv is created with `uv` (no `python3.12-venv` and no system packages installed), and the helpers in `lab/live/` start the console with a fresh random admin password kept in a 0600 file (never printed, never sent to the model) and print the rules and audit log from the console API. Raw outputs are in `evidence/on-camera/`.

| Step | Result |
| --- | --- |
| Install (`browser-use==1.0.9`, latest on PyPI, plus Playwright Chromium headless shell 159) | OK |
| Agent run, local `qwen3:8b`, reasoning off, headless Chromium | 4 model calls, 4 steps, 236.0 s wall (first call 137.8 s); `password_leaked_to_llm: false` on every request |
| What it did | `new_tab` + `goto_url` (the task asked only for `goto_url`), login via `type_secret('admin_password')`, read the `nat-rdp-3389` row, clicked its Disable button once, re-read the row, `finish` |
| Verified from the console | Only `nat-rdp-3389` changed (enabled true -> false); audit log shows `session_created` via login form and `rule_disabled` via web UI |

Honest limits: the task prompt spells out every step, the rule ID itself contains `rdp-3389`, and each button has a clean data attribute, which is what makes a small local model reliable here. A messier real-world console would need a larger model, more steps and a human approval before any change. `evidence/on-camera/video_spec.py` is the exact narration and command script used for the recording.
