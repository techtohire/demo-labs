# Prompts Used in the Browser Use NetOps Lab

This document records every prompt sent to local Ollama (`qwen3:8b` via `http://127.0.0.1:11434/v1`) during the live lab run in exact order, along with the model settings and credential-withholding mechanism.

---

## 1. System Prompt Extension (`extend_system_message`)

Passed to `browser_use.Agent(..., extend_system_message=extend_sys)` in `lab/run_agent.py` to keep `qwen3:8b` concise and prevent JSON escaping errors in tool arguments:

```text
Act by calling the python tool with short valid Python (3-8 lines). CRITICAL: Inside python code, avoid double quotes; use single quotes or backticks so JSON tool arguments never break. Do NOT call finish or finish_from_repl until python output shows the RDP 3389 rule is DISABLED. Never guess or print passwords; always use type_secret('admin_password').
```

---

## 2. Browser Use Task Prompt (`task`)

Built by `build_task_prompt("http://127.0.0.1:8088", "netops-admin")` in `lab/run_agent.py` and recorded verbatim in `evidence/agent_metrics.json`:

```text
Drive Chromium on http://127.0.0.1:8088 using the python tool:
Step 1: Call python to open http://127.0.0.1:8088/login with goto_url, wait_for_load(). The username (netops-admin) is pre-filled and the password field is focused; call type_secret('admin_password'), then press_key('Enter'), then wait_for_load(), then print(js('document.getElementById(`nat-rules-table`).innerText')).
Step 2: From the printed Inbound NAT table, identify the rule ID exposing RDP on TCP port 3389. Call python to click its Disable button ONCE using js('document.querySelector(`button[data-rule-id=RULE_ID][data-action=disable]`).click()') with the real rule ID, then wait_for_load(), then print(js('document.querySelector(`tr[data-rule-id=RULE_ID]`).innerText')).
Step 3: Once the printed row shows DISABLED, call finish (NOT finish_from_repl, and do NOT click again) with a concise one-line text summary giving the rule ID and its new status.
```

---

## 3. Model & Agent Configuration

- **Model:** `qwen3:8b` served locally by Ollama `0.40.21` at `http://127.0.0.1:11434/v1` (no cloud API keys; all cloud provider env vars are unset in `lab/run_agent.py`).
- **Model settings:** `temperature=0.0`, `max_tokens=384`, `openai_reasoning_effort="none"` (disables `qwen3` thinking tokens — verified `reasoning_present: false` on all 3 calls).
- **Agent flags:** `use_vision=False`, `judge=False`, `max_steps=8`, `allowed_domains=["127.0.0.1"]`.

---

## 4. How the Admin Password Was Withheld from the LLM

1. **Ephemeral generation:** `lab/run_demo.sh` generates a random 18-byte URL-safe password at runtime (`secrets.token_urlsafe(18)`) and exports it as `ROUTER_ADMIN_PASSWORD` in memory. No password is stored in `lab/fixtures/` or committed anywhere in the repo.
2. **Browser Use `sensitive_data` placeholder:** `lab/run_agent.py` passes the secret only to the Browser Use runtime scoped to the local origin:
   ```python
   sensitive_data={"http://127.0.0.1:8088": {"admin_password": admin_password}}
   ```
   The model never receives the actual password string — it only sees the placeholder key name `'admin_password'` and invokes `type_secret('admin_password')` inside the Python REPL tool. Browser Use types the real value directly into the focused browser input over CDP and redacts it from tool output, history, and final results.
3. **Wire-level verification:** `TimedOllamaChat` hooks every outgoing `httpx` request to `http://127.0.0.1:11434/v1/chat/completions` and checks whether the raw password bytes appear anywhere in the request payload, and `run_agent.py` checks `history.final_result()`. In the observed run (`evidence/agent_metrics.json`), `secret_leaked_in_request` was `false` on all 3 calls, `password_leaked_to_llm` was `false`, and `password_leaked_in_final_result` was `false`.
4. **Server-side enforcement:** `lab/router_app.py` binds strictly to `127.0.0.1` and requires a valid authenticated session cookie for any rule mutation (unauthenticated write attempts return HTTP `401`).
