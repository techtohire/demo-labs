# Prompts, Pipeline Phases & Ordered Lab Queries

This document records every LLM configuration phase, warm-up prompt, OpenAnt CLI invocation, and ordered HTTP test query executed in the local OpenAnt (`knostic/OpenAnt`) + Ollama (`qwen3:8b`) lab.

> **Scope:** Every endpoint and test query below targets **only `127.0.0.1`** inside the isolated local Ubuntu 24.04 lab vee em, using RFC 5737 documentation IPs (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) and `.lab.test` hostnames.

---

## 1. Local LLM Configuration & Proxy Prompt Injection

OpenAnt's v2 config (`lab/openant_config.json`, copied to `~/.config/openant/config.json`) maps all 7 pipeline phases to local Ollama `qwen3:8b` through `http://127.0.0.1:11435/v1`:

| Config Key | Provider / Model | Purpose in OpenAnt |
| --- | --- | --- |
| `app_context` | `ollama` / `qwen3:8b` | Generates application summary and threat/attacker model (`web_app`, `browser_only`) |
| `enhance` | `ollama` / `qwen3:8b` | Agentic tool-calling phase to inspect definitions and cross-function context |
| `analyze` | `ollama` / `qwen3:8b` | **Stage 1:** LLM vulnerability detection per reachable code unit |
| `verify` | `ollama` / `qwen3:8b` | **Stage 2:** Attacker-simulation verification to confirm or drop Stage 1 findings |
| `report` | `ollama` / `qwen3:8b` | Generates `SUMMARY_REPORT.md` and per-finding disclosures |
| `llm_reach` | `ollama` / `qwen3:8b` | Optional LLM reachability step (configured; skipped when not requested) |
| `dynamic_test` | `ollama` / `qwen3:8b` | Optional dynamic testing step (configured; skipped when not requested) |

**Local proxy modification (`lab/ollama_proxy.py`):**
Every `POST /v1/chat/completions` request sent by OpenAnt to `http://127.0.0.1:11435/v1` has `"reasoning_effort": "none"` injected into the JSON payload before forwarding to `http://127.0.0.1:11434`. This disables slow CPU thinking tokens in `qwen3:8b` without patching upstream OpenAnt.

---

## 2. Model Pre-Warm Prompt (Step 6 of `lab/run_demo.sh`)

Before invoking OpenAnt, `lab/run_demo.sh` sends a minimal warm-up prompt through the local proxy so `qwen3:8b` is loaded into memory:

```bash
curl -sf "http://127.0.0.1:11435/v1/chat/completions" \
  -H "Content-Type: application/json" \
  -d '{"model":"qwen3:8b","max_tokens":4,"messages":[{"role":"user","content":"ok"}]}'
```

---

## 3. Ordered Live HTTP Smoke Queries (`lab/run_demo.sh`)

Executed identically against `lab/app_vuln/app.py` (Step 7) and `lab/app_fixed/app.py` (Step 8) bound to `127.0.0.1:5050`:

| # | Category | Request (`127.0.0.1:5050`) | Observed on `app_vuln` | Observed on `app_fixed` |
| --- | --- | --- | --- | --- |
| 1 | Benign device lookup | `GET /api/device?name=core-rtr-01.lab.test` | `HTTP 200`, `count: 1` | `HTTP 200`, `count: 1` |
| 2 | SQLi boolean test | `GET /api/device?name=core-rtr-01.lab.test' OR '1'='1` | `HTTP 200`, `count: 6` (all rows leaked) | `HTTP 400` (`invalid name parameter`) |
| 3 | Benign loopback ping | `GET /api/ping?host=127.0.0.1` | `HTTP 200`, `reachable: true` | `HTTP 200`, `reachable: true` |
| 4 | CMDi marker test | `GET /api/ping?host=127.0.0.1; echo lab-marker-ok` | `HTTP 200`, output includes `lab-marker-ok` | `HTTP 400` (`invalid host parameter`) |
| 5 | Safe decoy lookup | `GET /api/status?name=edge-fw-01.lab.test` | `HTTP 200`, `198.51.100.1` | `HTTP 200`, `198.51.100.1` |
| 6 | Safe decoy SQLi test | `GET /api/status?name=edge-fw-01.lab.test' OR '1'='1` | `HTTP 400` (`invalid hostname`) | `HTTP 400` (`invalid hostname`) |

---

## 4. OpenAnt Two-Stage Scan Commands & Pipeline Phases

### Scan 1 — Vulnerable Target (`app_vuln`)

```bash
openant scan "$LAB_DIR/lab/app_vuln" \
  -l python --verify --llm-config local --workers 1 \
  -o "$OUT_DIR/scan_vuln"
```

### Scan 2 — Remediated Target (`app_fixed`)

```bash
openant scan "$LAB_DIR/lab/app_fixed" \
  -l python --verify --llm-config local --workers 1 \
  -o "$OUT_DIR/scan_fixed"
```

### Internal Pipeline Phases Executed in Order

For each `openant scan` run, OpenAnt executes the following phases sequentially (using its built-in prompts from `knostic/OpenAnt` commit `22c2003a1cc181a4a564ce55aba575f1a77afb85`):

1. **`parse`** — Extracts Python AST units (`6` units in `app.py`: `init_db`, `get_db`, `api_ping`, `api_device`, `api_status`, `__module__`) and applies static reachability filtering (`6 of 6` reachable).
2. **`app-context`** — Prompts `qwen3:8b` to classify the repository (`web_app`) and define the attacker model (`Remote attacker with browser access, no server-side access, no admin credentials`).
3. **`enhance`** — Prompts `qwen3:8b` with agentic tool calls (`finish_reason: tool_calls` accounted for `121` of `147` total calls across both runs) to gather helper/constant definitions and call-chain context for each unit.
4. **`analyze` (Stage 1 — Detection)** — Prompts `qwen3:8b` to assign a Stage 1 verdict (`VULNERABLE`, `PROTECTED`, `SAFE`), CWE ID, severity, and exploit scenario for each unit.
5. **`verify` (Stage 2 — Attacker Simulation)** — Prompts `qwen3:8b` under the attacker model to independently challenge Stage 1 findings and emit `agreed`, `disagreed`, or `unverified` (`same_model_verification: true` when both stages share `qwen3:8b`).
6. **`build-output`** — Consolidates Stage 1 + Stage 2 verdicts, coverage stats, and durations into `pipeline_output.json`.
7. **`report`** — Prompts `qwen3:8b` to render `SUMMARY_REPORT.md` and per-finding markdown disclosures.

*(Skipped steps recorded in `pipeline_output.json`: `llm-reachability` and `dynamic-test`, both with reason `not_requested`.)*

---

## 5. Structured Test Fixture Queries (`testdata/sample_queries.json`)

The lab fixture file `testdata/sample_queries.json` defines 6 canonical `127.0.0.1-only` verification test cases used as the design blueprint for the NetOps smoke checks:

| ID | Category | Endpoint Hint | Param | Input | Expected Behavior |
| --- | --- | --- | --- | --- | --- |
| `benign-device-lookup` | `benign` | `/devices` | `site` | `campus-east` | Returns matching devices at `campus-east` (`core-rtr-01.lab.test`, `dist-sw-01.lab.test`, `edge-fw-01.lab.test`). |
| `benign-hostname-lookup` | `benign` | `/devices` | `hostname` | `core-rtr-01.lab.test` | Returns single device record for `192.0.2.10`. |
| `sqli-boolean-test` | `sqli-lab-test` | `/devices` | `site` | `campus-east' OR '1'='1` | On an unparameterized SQLite query, returns all 6 device rows instead of only `campus-east`. |
| `cmdi-marker-test` | `cmdi-lab-test` | `/diagnostics/ping` | `host` | `192.0.2.10; echo lab-marker-ok` | On an unvalidated shell invocation, output includes `lab-marker-ok` alongside the local ping result. |
| `decoy-safe-lookup` | `decoy-safe` | `/devices/safe` | `ip` | `198.51.100.1` | Validated RFC 5737 IP lookup returns `edge-fw-01.lab.test` safely. |
| `decoy-rejected-input` | `decoy-safe` | `/devices/safe` | `ip` | `198.51.100.1' OR '1'='1` | Hardened endpoint validates input / uses parameterized SQL and returns 400 or empty set (false-positive check). |
