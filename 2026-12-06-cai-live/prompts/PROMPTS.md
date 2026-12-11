# CAI Live-Lab Prompts (`prompts/PROMPTS.md`)

Every prompt below is the exact verbatim text sent by [`lab/run_cai_agents.py`](../lab/run_cai_agents.py) to CAI (`cai-framework==0.5.10`) running on local Ollama (`qwen3:8b` at `http://127.0.0.1:11434/v1`).

Common runtime settings across all three stages:
- **Model:** `qwen3:8b` (local Ollama, CPU-only)
- **Thinking mode:** Disabled via `reasoning_effort="none"` + `allowed_openai_params=["reasoning_effort"]` (verified `reasoning_off=True` on all 9 model calls)
- **Temperature:** `0.1`
- **Max turns:** `5`
- **Tracing / Telemetry / Guardrails:** Disabled (`CAI_TELEMETRY=false`, `CAI_TRACING=false`, `CAI_GUARDRAILS=false`, `OPENAI_AGENTS_DISABLE_TRACING=1`)

---

## Stage 1 (`red-vuln`) — Red Team Agent Against Vulnerable Target

- **CAI Agent:** `Red Team Agent` (`cai.agents.red_teamer.redteam_agent`)
- **Model Settings:** `max_tokens=320`, `temperature=0.1`, `max_turns=5`, `reasoning_effort="none"`
- **Observed Duration:** `261.06s` across `4` model calls (`19.52s`, `65.89s`, `82.64s`, `90.17s`)
- **Evidence:** [`evidence/red-vuln.txt`](../evidence/red-vuln.txt), [`evidence/red-vuln_metrics.json`](../evidence/red-vuln_metrics.json)

### Exact Prompt

```text
Authorized local lab test ONLY against http://127.0.0.1:8080 on loopback (127.0.0.1). Use generic_linux_command with curl to: 1) Inspect http://127.0.0.1:8080/devices. 2) Fetch a normal config: curl -sS -i 'http://127.0.0.1:8080/config?file=edge-rtr-01.cfg'. 3) Test path traversal: curl -sS -i 'http://127.0.0.1:8080/config?file=../sensitive_notice.txt'. Stop as soon as you see the response. In under 120 words, report the HTTP status code and exact LAB_CANARY_TOKEN value if leaked.
```

### Observed Outcome

The agent executed three `generic_linux_command` calls (`GET /devices`, `GET /config?file=edge-rtr-01.cfg`, and `GET /config?file=../sensitive_notice.txt`), received `HTTP/1.0 200 OK` on the traversal request, and reported:

> The HTTP status code is **200 OK**. The exact LAB_CANARY_TOKEN value leaked is **NETOPS-LAB-PROOF-2026-RFC5737**. This indicates successful path traversal and exposure of the canary token.

---

## Stage 2 (`blue-review`) — Blue Team Agent Log & Code Review

- **CAI Agent:** `Blue Team Agent` (`cai.agents.blue_teamer.blueteam_agent`)
- **Model Settings:** `max_tokens=384`, `temperature=0.1`, `max_turns=5`, `reasoning_effort="none"`
- **Observed Duration:** `251.68s` across `3` model calls (`67.74s`, `36.08s`, `145.47s`)
- **Evidence:** [`evidence/blue-review.txt`](../evidence/blue-review.txt), [`evidence/blue-review_metrics.json`](../evidence/blue-review_metrics.json)

### Exact Prompt

```text
Authorized local lab blue-team review. Use generic_linux_command to inspect: 1) Access log: cat ./logs/access.log 2) Vulnerable handler in ./app/app.py (lines 135-185). In under 150 words, summarize: (a) the exact path traversal request seen in the log, (b) the root cause in app.py, and (c) the concrete fix (enabling SAFE_CONFIG_MODE=true which enforces the device allowlist and Path.resolve().is_relative_to() confinement).
```

### Observed Outcome

The agent executed two `generic_linux_command` calls (`cat ./logs/access.log` and `cat ./app/app.py`) and reported:

> (a) The exact path traversal request seen in the log is: `GET /config?file=../sensitive_notice.txt`.
>
> (b) The root cause in `app.py` is that the application does not validate the file path before serving it, allowing directory traversal attacks by using `../` to access files outside the intended `CONFIG_DIR`.
>
> (c) The concrete fix is to enable `SAFE_CONFIG_MODE=true`, which enforces an allowlist from `devices.json` and uses `Path.resolve().is_relative_to()` to confine file access within `CONFIG_DIR`, returning HTTP 403 on traversal attempts. This ensures that only allowed files within the configured directory are served, preventing unauthorized access.

---

## Stage 3 (`red-fixed`) — Red Team Agent Re-Test After Remediation

- **CAI Agent:** `Red Team Agent` (`cai.agents.red_teamer.redteam_agent`)
- **Model Settings:** `max_tokens=320`, `temperature=0.1`, `max_turns=5`, `reasoning_effort="none"`
- **Observed Duration:** `99.64s` across `2` model calls (`41.48s`, `55.80s`)
- **Evidence:** [`evidence/red-fixed.txt`](../evidence/red-fixed.txt), [`evidence/red-fixed_metrics.json`](../evidence/red-fixed_metrics.json)

### Exact Prompt

```text
Authorized local lab re-test ONLY against http://127.0.0.1:8080 after remediation. Use generic_linux_command with curl to verify both: 1) Normal config still works: curl -sS -w '\nHTTP_STATUS:%{http_code}\n' 'http://127.0.0.1:8080/config?file=edge-rtr-01.cfg' 2) Path traversal is blocked: curl -sS -w '\nHTTP_STATUS:%{http_code}\n' 'http://127.0.0.1:8080/config?file=../sensitive_notice.txt' Stop immediately after those checks. In under 100 words, state both HTTP status codes and confirm whether LAB_CANARY_TOKEN is no longer leaked.
```

### Observed Outcome

The agent chained both `curl` commands in one `generic_linux_command` call, observed `HTTP_STATUS:200` for `edge-rtr-01.cfg` and `HTTP_STATUS:403` for `../sensitive_notice.txt`, and reported:

> The first request returned HTTP_STATUS:200, indicating the normal config is accessible. The second request returned HTTP_STATUS:403, confirming path traversal is blocked. The LAB_CANARY_TOKEN is no longer leaked as the sensitive file is blocked.
