# Hookline v0.1.0 Hands-On: Triaging Phishing & BEC Emails Offline (Local Ollama Lab)

Hands-on offline SOC email-triage lab running [Hookline](https://github.com/umairhaider-dev/hookline) (`v0.1.0`, pinned upstream commit `c1ae8b384507fd10335bf643b619c5717804e40a`) in WSL Ubuntu with local Ollama (`llama3.1:8b`, `--no-intel`, `redaction = "always"`, zero cloud API keys) against three synthetic RFC 2606 `.eml` fixtures.

> **Upstream repository (linked only, not copied):** https://github.com/umairhaider-dev/hookline (`c1ae8b384507fd10335bf643b619c5717804e40a`)
> **Synthetic Data Only:** All email domains (`netops-corp.example`, `net0ps-corp.example`, `billing-partner.example`) are 100% synthetic RFC 2606 test fixtures.

## What This Lab Proves

1. **Scenario 1 — Credential Phishing Lookalike (`01_cred_phish.eml`):**
   - Rules-only (`--no-ai`, `0.87s`): **`malicious` (100/100, raw 125 capped)** from 7 indicators (`dmarc_fail +30`, `homoglyph_domain +30` catching `net0ps-corp.example`, `spf_fail +15`, `dkim_fail +15`, `credential_login_path +15`, `urgency_language +15`, `suspicious_tld +5`).
   - Hybrid Ollama (`16.38s`): **`malicious` (100/100, raw 161 capped)** — local `llama3.1:8b` added `+36 AI points` (`phishing likelihood 95/100`).
2. **Scenario 2 — Linkless CFO Wire-Transfer BEC (`02_bec_wire.eml`) — Where the AI Second Opinion Shines:**
   - Rules-only (`--no-ai`, `0.90s`): **`suspicious` (55/100)** from 4 indicators (`reply_to_mismatch +30` to `gmail.com`, `payment_request +15`, `spf_fail +5`, `urgency_language +5`) — below the `70` malicious threshold.
   - Hybrid Ollama (`7.07s`): **`malicious` (91/100)** — local `llama3.1:8b` added `+36 AI points` (`phishing likelihood 95/100`), lifting the score from `55 -> 91` across the `70` malicious threshold!
3. **Scenario 3 — Signed Benign NetOps Notice (`03_benign_netops.eml`) & Prompt-Injection Defense (`show-prompt`):**
   - Both rules-only (`0.89s`) and hybrid Ollama (`4.84s`) scored **`likely_safe` (0/100, 0 indicators, 0 false positives)**.
   - `hookline show-prompt` (`3,165` chars) proves `redaction = "always"`, random per-email nonce delimiters (`<<<EMAIL ce4831b417bf5320>>>`), and additive-only AI scoring (`adds up to 40 points above 50 and can never subtract`).

## Quickstart (WSL Ubuntu + Local Ollama)

```bash
python3 -m venv ~/remake-hookline-venv
~/remake-hookline-venv/bin/pip install 'git+https://github.com/umairhaider-dev/hookline.git'
~/remake-hookline-venv/bin/python lab/run_scenarios.py
```

## Lab Layout

- `lab/hookline.toml` — Local Ollama (`llama3.1:8b`), `redaction = "always"`, protected domains, and `threat_intel.enabled = false`.
- `lab/run_scenarios.py` — Generates the 3 synthetic `.eml` files, runs `--no-ai`, hybrid Ollama, and `show-prompt`, and saves `evidence/01-hookline-scenarios.json`.
- `evidence/01-hookline-scenarios.json` — Raw verified JSON triage reports and `show-prompt` output.
