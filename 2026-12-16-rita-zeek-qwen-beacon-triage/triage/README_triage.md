# AI Beacon Triage & VyOS 1.5 Containment (`triage/`)

Python triage and human-in-the-loop containment toolkit for the isolated Zeek + RITA v5 + local LLM (`qwen4-35b-a3b`) lab.

## Modules

- `models.py` — Pydantic data models for normalized RITA+Zeek candidate flows (`RitaExportPayload`), strict LLM JSON verdicts (`LIKELY_BEACON` / `BENIGN_PERIODIC` / `NEEDS_REVIEW`), and a transparent **VyOS 1.5 syntax & targeting validator** (`validate_vyos_commands`). Any mistake made by the LLM (legacy VyOS 1.3/1.4 `firewall name` syntax, wrong IP/CIDR, out-of-range rule number, blocking a benign flow, missing `protocol` with port, or extra `commit`/`save` wrapper lines) is preserved and surfaced explicitly rather than silently hidden.
- `llm_client.py` — OpenAI-compatible client reading `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL` from `~/rita-lab/.env` (or `--env-file`). Always sends `"chat_template_kwargs": {"enable_thinking": false}`, retries transient errors with exponential backoff (never switches models), and applies `SecretRedactor` to every error message, log line, and saved JSON file.
- `prompts.py` — Exact system and user prompt templates sent to `qwen4-35b-a3b`. Does not leak ground-truth labels so the model must reason from RITA timing/size metrics and Zeek `conn.log` / `http.log` / `dns.log` evidence.
- `vyos_fw.py` — Netmiko (`device_type="vyos"`) manager for `vyos-r1` (`10.20.0.1`) using VyOS 1.5 `firewall ipv4 forward filter` syntax (`show_firewall`, `apply_commands`, `apply_block`, `rollback_block`, and packet/byte counter parsing).
- `triage.py` — End-to-end CLI with light-theme-friendly `rich` output and interactive human approval gate (`[y/N]`).

## Firewall Convention on `vyos-r1`

- Hook: `firewall ipv4 forward filter` with `default-action accept`
- Rule `10`: baseline `accept` for `state established` and `state related`
- Rules `100`–`199`: AI triage containment drops (`action drop`, `source address`, `destination address`, `description`, `log`)

## CLI Usage (on `sensor` inside `~/rita-lab`)

```bash
# 1. Check LLM API connectivity (URL and key are never printed)
~/rita-lab/.venv/bin/python triage/triage.py health

# 2. Run AI triage on RITA+Zeek export JSON and save redacted raw + parsed output
~/rita-lab/.venv/bin/python triage/triage.py analyze \
  --input /tmp/rita_export.json \
  --save-json /tmp/triage_result.json

# 3. Review proposed VyOS 1.5 rule and approve interactively ([y/N])
~/rita-lab/.venv/bin/python triage/triage.py apply \
  --input /tmp/triage_result.json \
  --rule 100

# 4. Verify beacon is blocked in fresh Zeek logs & VyOS counters increment,
#    while normal portal (198.51.100.20) and benign periodic (198.51.100.30) still work
~/rita-lab/.venv/bin/python triage/triage.py verify \
  --rule 100 \
  --window 50 \
  --save-json /tmp/verify_result.json

# 5. Roll back containment rule 100 and optionally confirm beacon restores
~/rita-lab/.venv/bin/python triage/triage.py rollback \
  --rule 100 \
  --verify-restore
```

## Security & Hygiene Guarantees

- `LLM_BASE_URL` and `LLM_API_KEY` are loaded only from `.env` (mode `600`) or environment variables and scrubbed by `SecretRedactor` before anything is printed or written to disk.
- Only RFC 1918 and RFC 5737 lab addresses are permitted in generated containment rules.
- Only rules in `100`–`199` can be applied or rolled back; baseline `rule 10` is never modified.
- Interactive approval (`[y/N]`) is required by default; `--yes` is opt-in for automated test suites.
