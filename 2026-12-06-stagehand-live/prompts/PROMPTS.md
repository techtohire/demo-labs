# Stagehand Prompts & Schemas (In Execution Order)

Every natural-language instruction sent to Stagehand in `lab/stagehand_audit.py`, listed in exact execution order with its target scope, schema, Ollama parameters, and observed results from `evidence/timings.json` and `evidence/demo_run.log`.

## Common Local LLM Configuration

All calls are routed through `OllamaAuditClient` in `lab/stagehand_audit.py` to local Ollama (`http://127.0.0.1:11434/api/chat`) with:

- `model`: `"qwen3:8b"` (`8.2B`, `Q4_K_M`, digest `500a1f067a9f782620b`)
- `think`: `false` (disables Qwen3 chain-of-thought reasoning; verified `thinking_chars=0` on all 5 calls)
- `stream`: `false`
- `keep_alive`: `"15m"`
- `options`: `{"temperature": 0, "num_ctx": 4096}`
- `format`: Native Ollama JSON Schema derived from Stagehand's `LLMStructuredGenerateParams`
- Privacy guard: Every serialized outbound JSON payload is checked against the firewall password before transmission (`password_leaked=false` on all 5 calls).

---

## 1. Observe Login Form (`observe_login` — LLM Call #1)

- **Stagehand API:** `stagehand.observe(OBSERVE_LOGIN_PROMPT, page=page, timeout=180_000)`
- **Target Page:** `http://127.0.0.1:18080/login` (after `page.wait_for_selector("#login-form")`)
- **Exact Prompt:**
  ```text
  Find the username text input field, the password input field, and the Sign In submit button on this firewall login page.
  ```
- **Expected Input / Output:**
  - Input: Page accessibility tree from `/login` (no credentials are ever included in the prompt or page value).
  - Expected Output: 3 actionable elements corresponding to the username field, password field, and Sign In button.
- **Observed Result (`evidence/timings.json`):**
  - Wall time: `19.284s` (`prompt_eval=0.221s`, `eval=18.811s`), `653 -> 97` tokens, `request_bytes=3597`, `thinking_chars=0`, `password_leaked=false`.
  - Returned selectors:
    - `username`: `xpath=/html[1]/body[1]/main[1]/section[1]/form[1]/div[1]/input[1]`
    - `password`: `xpath=/html[1]/body[1]/main[1]/section[1]/form[1]/div[2]/input[1]`
    - `submit`: `xpath=/html[1]/body[1]/main[1]/section[1]/form[1]/button[1]`
- **Next Deterministic Step (No LLM):** `page.locator(user_sel).fill(username)`, `page.locator(pass_sel).fill(password)`, `page.locator(submit_sel).click()`.

---

## 2. Extract NAT Rules Table (`extract_nat` — LLM Calls #2 & #3)

- **Stagehand API:** `stagehand.extract(EXTRACT_NAT_PROMPT, NatRulesTable, page=page, locator=page.locator("#nat-rules-table"), timeout=420_000)`
- **Target Page & Scope:** `http://127.0.0.1:18080/nat`, scoped to `#nat-rules-table`
- **Exact Prompt:**
  ```text
  Extract every row from the NAT Rules table with exact values for id, type, src_cidr, dst_ip, translated_ip, protocol, port, and comment.
  ```
- **Pydantic Schema (`NatRulesTable`):**
  - `rules: list[NatRule]` — `"All rows from the NAT Rules table in order"`
  - `NatRule` fields (all `str`):
    - `id` — `"Rule identifier such as NAT-101"`
    - `type` — `"NAT type: DNAT, SNAT, or MASQUERADE"`
    - `src_cidr` — `"Source CIDR"`
    - `dst_ip` — `"Destination IP address"`
    - `translated_ip` — `"Translated IP address"`
    - `protocol` — `"Protocol such as tcp, udp, or any"`
    - `port` — `"Port number or any"`
    - `comment` — `"Rule comment"`
- **Expected Output:** 5 rows (`NAT-101` through `NAT-105`) written to `out/nat_rules.csv`, matching `lab/fixtures/expected_nat.csv` byte-for-byte.
- **Observed Result (`evidence/timings.json`):**
  - Call #2 (extraction): `122.239s` (`prompt_eval=0.239s`, `eval=121.779s`), `1759 -> 493` tokens, `request_bytes=5380`, `thinking_chars=0`, `password_leaked=false`.
  - Call #3 (Stagehand internal verification): `2.920s` (`prompt_eval=0.239s`, `eval=2.348s`), `841 -> 12` tokens, `request_bytes=3124`, `thinking_chars=0`, `password_leaked=false`.
  - Parity: `5/5` rows, `header_match=true`, `exact_match=true`.

---

## 3. Extract Firewall Rules Table (`extract_firewall` — LLM Calls #4 & #5)

- **Stagehand API:** `stagehand.extract(EXTRACT_FW_PROMPT, FirewallRulesTable, page=page, locator=page.locator("#firewall-rules-table"), timeout=420_000)`
- **Target Page & Scope:** `http://127.0.0.1:18080/firewall`, scoped to `#firewall-rules-table`
- **Exact Prompt:**
  ```text
  Extract every row from the Firewall Rules table with exact values for id, zone_src, zone_dst, src_cidr, dst_cidr, protocol, port, action, and description.
  ```
- **Pydantic Schema (`FirewallRulesTable`):**
  - `rules: list[FirewallRule]` — `"All rows from the Firewall Rules table in order"`
  - `FirewallRule` fields (all `str`):
    - `id` — `"Rule identifier such as FW-201"`
    - `zone_src` — `"Source security zone"`
    - `zone_dst` — `"Destination security zone"`
    - `src_cidr` — `"Source CIDR"`
    - `dst_cidr` — `"Destination CIDR"`
    - `protocol` — `"Protocol such as tcp, udp, or any"`
    - `port` — `"Port number or any"`
    - `action` — `"Rule action: allow or deny"`
    - `description` — `"Rule description"`
- **Expected Output:** 6 rows (`FW-201` through `FW-206`) written to `out/firewall_rules.csv`, matching `lab/fixtures/expected_firewall.csv` byte-for-byte.
- **Observed Result (`evidence/timings.json`):**
  - Call #4 (extraction): `143.809s` (`prompt_eval=0.246s`, `eval=143.274s`), `1882 -> 570` tokens, `request_bytes=5828`, `thinking_chars=0`, `password_leaked=false`.
  - Call #5 (Stagehand internal verification): `2.951s` (`prompt_eval=0.231s`, `eval=2.360s`), `970 -> 12` tokens, `request_bytes=3608`, `thinking_chars=0`, `password_leaked=false`.
  - Parity: `6/6` rows, `header_match=true`, `exact_match=true`.
