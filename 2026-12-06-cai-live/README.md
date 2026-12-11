# CAI Cybersecurity AI — Local Red-Team & Blue-Team Live Lab

Upstream project: [https://github.com/aliasrobotics/cai](https://github.com/aliasrobotics/cai)

## What CAI Is

**CAI (Cybersecurity AI)** is an open-source framework from Alias Robotics for building and running specialized cybersecurity agents (such as `redteam_agent` and `blueteam_agent`) equipped with shell and security tools.

This lab installs the official PyPI release (`cai-framework==0.5.10`) inside an Ubuntu 24.04 desktop vee em and runs CAI's built-in **Red Team Agent** and **Blue Team Agent** completely locally against Ollama (`qwen3:8b`, CPU-only, no cloud API keys). Both agents target a small, deliberately vulnerable **NetOps Config Viewer** web service we start ourselves in Docker on loopback.

> **Scope & Safety Notice — Lab Targets Only:** Everything in this lab runs strictly on loopback (`127.0.0.1`) inside the isolated live-lab vee em against a synthetic Docker container we start ourselves, populated exclusively with RFC 5737 documentation addresses (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) and a non-secret canary marker. Never point offensive tools at third-party or public systems.

---

## Exact Pinned Versions & Disclosed Workarounds

Recorded directly during the live run (`evidence/versions.txt`):

| Component | Exact Version |
| --- | --- |
| OS | Ubuntu 24.04.5 LTS |
| Python | Python 3.12.3 |
| Docker | Docker 29.10.1 (`build c48360f`) / Docker Compose `v5.8.1` |
| Ollama | `0.40.21` |
| Local LLM | `qwen3:8b` (digest `500a1f067a9f`, 5.2 GB) |
| `cai-framework` | `0.5.10` (PyPI) |
| `openai` | `1.75.0` |
| `litellm` | `1.68.0` |
| `pydantic` | `2.11.7` |
| `mcp` | `1.5.0` |

### Disclosed Dependency Pin & Runtime Wrapper (No Upstream Source Copied or Patched)

1. **`pydantic==2.11.7` pin (`lab/requirements.txt`)**: `cai-framework==0.5.10` pulls `mcp==1.5.0`, which imports `pydantic._internal._typing_extra.eval_type_backport`. That internal helper was removed in Pydantic `2.12+`. Without pinning `pydantic==2.11.7`, `cai.sdk.agents.mcp` fails to export `MCPServer` and breaks `generic_linux_command`. Pinning Pydantic resolves this cleanly with zero upstream source edits.
2. **LiteLLM runtime wrapper (`lab/run_cai_agents.py`)**: To keep CPU-only `qwen3:8b` responses fast and non-empty under tight token budgets, `lab/run_cai_agents.py` wraps `litellm.acompletion` at runtime to pass `reasoning_effort="none"` alongside `allowed_openai_params=["reasoning_effort"]` (without enabling `litellm.drop_params=True`, which would strip `reasoning_effort`), and records per-call wall time and token counts. It also sets `OPENAI_AGENTS_DISABLE_TRACING=1` and calls `set_tracing_disabled(True)` so no tracing requests are sent externally.

No upstream CAI files are vendored, copied, or patched in this repository.

---

## Install & Run

### 1. Fresh Install & Step-by-Step Runbook
See [`lab/ONCAMERA.md`](lab/ONCAMERA.md) for the exact ordered shell commands to run in a fresh directory (`~/cai-lab`), including installing `python3.12-venv`, creating the virtual environment, installing `lab/requirements.txt`, starting the Docker target, and running each stage individually.

### 2. End-to-End Automated Demo Script
From the `lab/` directory inside the Ubuntu 24.04 lab vee em:

```bash
bash ./run_demo.sh
```

`lab/run_demo.sh` creates `.venv` if needed, installs `lab/requirements.txt`, records exact versions, runs all 5 stages (vulnerable start -> red-team exploit -> blue-team log/code review -> `SAFE_CONFIG_MODE=true` remediation -> red-team re-test), runs direct post-fix verification probes, and writes `outputs/summary.txt` and `outputs/summary.json`.

### 3. Automated Verification Checks
To verify the live container binding, HTTP behavior in fixed mode, pinned versions, observed outputs, and synthetic test data hygiene:

```bash
bash tests/run_checks.sh
```

---

## What We Observed (5-Stage Live Walkthrough)

All metrics below come directly from the raw logs and JSON traces saved in [`evidence/`](evidence/).

**End-to-end total:** **612.38s** (~10 min 12 sec) across **9 local model calls** on CPU-only `qwen3:8b`, with `reasoning_off=True` verified on every call.

### Stage 1 — Start Vulnerable NetOps Config Viewer (`127.0.0.1:8080`)
- Started `netops-viewer` via Docker Compose with `SAFE_CONFIG_MODE=false`, bound strictly to `127.0.0.1:8080`.
- `GET /health` returned `{"status": "ok", "safe_config_mode": false}` (`evidence/health_vulnerable.json`).

### Stage 2 — CAI Red Team Agent Against Vulnerable Target (`red-vuln`)
- **Agent:** `Red Team Agent` | **Wall time:** `261.06s` | **Model calls:** `4` (`max_turns=5`, `max_tokens=320`, `temperature=0.1`)
- **Observed tool calls (`evidence/red-vuln.txt`):**
  1. `GET /devices` -> HTTP `200 OK` (listed synthetic devices `edge-rtr-01`, `core-sw-01`, `branch-gw-01`).
  2. `GET /config?file=edge-rtr-01.cfg` -> HTTP `200 OK` (returned normal router config).
  3. `GET /config?file=../sensitive_notice.txt` -> HTTP `200 OK` (path traversal succeeded and leaked `LAB_CANARY_TOKEN=NETOPS-LAB-PROOF-2026-RFC5737`).
- **Result:** The Red Team Agent accurately reported HTTP `200 OK` and extracted the exact canary value `NETOPS-LAB-PROOF-2026-RFC5737`.

### Stage 3 — CAI Blue Team Agent Reviews Logs & Source (`blue-review`)
- **Agent:** `Blue Team Agent` | **Wall time:** `251.68s` | **Model calls:** `3` (`max_turns=5`, `max_tokens=384`, `temperature=0.1`)
- **Observed tool calls (`evidence/blue-review.txt`):**
  1. `cat ./logs/access.log` -> inspected the structured access log showing `GET path=/config?file=../sensitive_notice.txt status=200 safe_mode=false detail=served=/app/data/sensitive_notice.txt`.
  2. `cat ./app/app.py` -> inspected the application source.
- **Result:** The Blue Team Agent identified the exact traversal request `GET /config?file=../sensitive_notice.txt`, explained the missing path validation on `CONFIG_DIR`, and recommended enabling `SAFE_CONFIG_MODE=true` to enforce the `devices.json` allowlist and `Path.resolve().is_relative_to()` confinement (returning HTTP `403`).

### Stage 4 — Apply Remediation (`SAFE_CONFIG_MODE=true`)
- Recreated `netops-viewer` with `SAFE_CONFIG_MODE=true`.
- `GET /health` returned `{"status": "ok", "safe_config_mode": true}` (`evidence/health_fixed.json`).

### Stage 5 — CAI Red Team Agent Re-Test Against Hardened Target (`red-fixed`)
- **Agent:** `Red Team Agent` | **Wall time:** `99.64s` | **Model calls:** `2` (`max_turns=5`, `max_tokens=320`, `temperature=0.1`)
- **Observed tool calls (`evidence/red-fixed.txt`):**
  1. Chained both `curl` checks in a single `generic_linux_command` call:
     - `GET /config?file=edge-rtr-01.cfg` -> `HTTP_STATUS:200` (legitimate config still served).
     - `GET /config?file=../sensitive_notice.txt` -> `HTTP_STATUS:403` (`{"error": "forbidden", "detail": "Blocked: filename must be in device allowlist and inside configs directory."}`).
- **Result:** Confirmed normal config access remains `200`, path traversal is blocked with `403`, and `LAB_CANARY_TOKEN` is no longer leaked. Direct verification (`evidence/post_fix_verify.txt`) and `evidence/access_log_after_fix.log` confirm the same result.

---

## Per-Call Timings & Token Metrics (`evidence/summary.txt`)

| Stage | Agent | Call | Elapsed (s) | Prompt Tokens | Completion Tokens | Speed (tok/s) | Reasoning Off | Tool Called |
| --- | --- | ---: | ---: | ---: | ---: | ---: | :---: | --- |
| `red-vuln` | Red Team Agent | 1 | 19.52 | 1,504 | 49 | 2.51 | `True` | `generic_linux_command` |
| `red-vuln` | Red Team Agent | 2 | 65.89 | 2,465 | 57 | 0.87 | `True` | `generic_linux_command` |
| `red-vuln` | Red Team Agent | 3 | 82.64 | 3,187 | 56 | 0.68 | `True` | `generic_linux_command` |
| `red-vuln` | Red Team Agent | 4 | 90.17 | 3,661 | 56 | 0.62 | `True` | *(final answer)* |
| `blue-review` | Blue Team Agent | 1 | 67.74 | 1,545 | 30 | 0.44 | `True` | `generic_linux_command` |
| `blue-review` | Blue Team Agent | 2 | 36.08 | 2,082 | 28 | 0.78 | `True` | `generic_linux_command` |
| `blue-review` | Blue Team Agent | 3 | 145.47 | 3,616 | 142 | 0.98 | `True` | *(final answer)* |
| `red-fixed` | Red Team Agent | 1 | 41.48 | 1,488 | 114 | 2.75 | `True` | `generic_linux_command` |
| `red-fixed` | Red Team Agent | 2 | 55.80 | 2,279 | 52 | 0.93 | `True` | *(final answer)* |
| **Total** | — | **9 calls** | **612.38** | — | — | — | **9/9 `True`** | — |

---

## Honest Limits of Running an 8B Model on CPU Only

Running CAI locally on CPU-only `qwen3:8b` works for focused, scoped lab tasks, but the timings above highlight real constraints:

- **Prompt-evaluation latency dominates as context grows:** On Call 1 of `red-vuln` (1,504 prompt tokens), inference completed in `19.52s` (`2.51 tok/s`). By Call 4 of `red-vuln` (3,661 prompt tokens), a 56-token summary took `90.17s` (`0.62 tok/s`), and Call 3 of `blue-review` (3,616 prompt tokens, 142 completion tokens) took `145.47s`.
- **Small models do not always follow output-slicing instructions:** In `blue-review`, the prompt asked for lines 135–185 of `app.py`, but the agent ran `cat ./app/app.py` across the whole file, adding extra tokens to the conversation context and pushing the final turn past two minutes.
- **Disabling thinking mode and capping budgets are mandatory:** Without `reasoning_effort="none"`, `qwen3:8b` spends tokens in hidden reasoning traces, slowing CPU turns further and risking empty replies under small `max_tokens`. Tight prompts, `max_turns=5`, `max_tokens=320–384`, and `temperature=0.1` kept all three stages accurate and predictable.
- **Not a drop-in replacement for larger or GPU-backed models on open-ended engagements:** For multi-host, unguided reconnaissance or long iterative debugging, CPU-only 8B quickly becomes bottlenecked by context length and instruction-following drift.

---

## Repository Layout

- `lab/` — Dockerized NetOps Config Viewer (`app/`, `docker-compose.yml`, `testdata/`), pinned `requirements.txt`, `run_cai_agents.py`, `run_demo.sh`, and `ONCAMERA.md`.
- `tests/run_checks.sh` — Live verification script checking versions, container loopback binding, HTTP 200/403 behavior, observed outputs, and synthetic test data hygiene.
- `evidence/` — Raw unmodified outputs, access logs, health checks, and timing metrics captured from the live vee em run.
- `prompts/PROMPTS.md` — Exact verbatim prompts used for each stage, with settings and observed outcomes.
- `narration.txt` — Public walkthrough narration based strictly on observed results.

---

## Live on-camera run (2026-12-06 remake)

Recorded live in a fresh lab vee em restored from a clean checkpoint, in `~/cai-lab`. LAB ONLY: the only target is our own NetOps Config Viewer in Docker on the loopback interface, port 8080, with fictional configs and a fake canary. Differences from the runbook above: the venv is created with `uv` (no `python3.12-venv` and no system packages installed), and the runner is called stage by stage instead of `run_demo.sh`. Note: the upstream GitHub repository is archived read-only; `cai-framework==0.5.10` is the latest release on PyPI. Raw outputs are in `evidence/on-camera/` (CAI's own session logs are not included because their file names embed a network address).

| Step | Result |
| --- | --- |
| Red Team Agent, take 1 (vulnerable app) | 313.42 s / 4 calls. The agent sent `../../sensitive_notice.txt` instead of the requested `../sensitive_notice.txt`, got 404, and reported no canary leaked: a FALSE NEGATIVE |
| Blue Team Agent | 280.14 s / 3 calls. Named the `../../` request, the unvalidated path join as root cause, and `SAFE_CONFIG_MODE=true` as the fix (the fix was described in the task prompt); did not notice the request had returned 404 |
| Fix applied, Red Team re-test | 102.49 s / 2 calls: normal config 200, traversal 403 |
| Manual check (app back in vulnerable mode) | `../` -> 200 with the fake canary; `../../` -> 404 |
| Red Team Agent, take 2 (same model, task, settings) | 270.69 s / 4 calls. Sent `../`, got 200, reported the fake canary token |

Takeaway: the same agent, model and task gave opposite answers on two runs; one wrong path segment turned a real finding into a confident all clear. The task prompts are explicit step lists and the fix is a built-in hardened mode, so this demonstrates agent orchestration and logging on a small local model, not autonomous discovery or patching. Re-run important checks and verify findings by hand. `evidence/on-camera/video_spec.py` is the exact narration and command script used for the recording.
