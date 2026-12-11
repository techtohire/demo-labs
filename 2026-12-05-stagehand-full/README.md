# Stagehand 4.5.0 Firewall GUI Login & CSV Export Lab

Isolated loopback browser-agent lab running **Stagehand** (`@browserbasehq/stagehand 4.5.0`) against a self-owned synthetic Firewall Management GUI (**NetGate-FW 400** on `http://127.0.0.1:18560/login`) using local Chromium and local Ollama `llama3.1:8b` (`http://127.0.0.1:11434/api/chat`) via Stagehand v4's `ClientLLM` `model.generate` callback — zero Browserbase cloud keys, zero external network calls.

## Upstream Project

- Repository: https://github.com/browserbase/stagehand
- Pinned upstream commit tested: `e9c01b35120b944ed9fd92c5b86d1797ec577c87`
- Installed package version: `@browserbasehq/stagehand 4.5.0`

> Note: Per lab repository policy, upstream source code and `node_modules` are not mirrored in this folder. Install `@browserbasehq/stagehand`, `zod`, and `playwright` directly from npm.

## Lab Architecture

1. **Synthetic Target (`lab/firewall_gui.py`):** Self-owned loopback HTTP server (`127.0.0.1:18560`) serving `/login` and cookie-authenticated `/dashboard` containing two HTML tables: **NAT Port-Forwarding Table** (`4` rules) and **Firewall Filter Rules** (`5` rules).
2. **Credential-Safe Login (`lab/run_stagehand.mjs`):** Uses Stagehand v4's `observe()` to resolve the Username and Password XPath selectors, then calls `page.locator(selector).fill(...)` directly in Playwright so the firewall password (`LabFW-Audit-2026!`) **never reaches the LLM** (`credential_leaked_to_llm: false`), followed by `stagehand.act("click the Sign In button")`.
3. **Structured Extraction to CSV:** Calls `stagehand.extract()` with Zod v4 schemas against Ollama's native JSON-schema `format` parameter, exporting `evidence/nat_rules.csv` (`4/4` exact rows) and `evidence/firewall_rules.csv` (`5/5` exact rows).

## Setup & Reproduction

```bash
npm init -y
npm install @browserbasehq/stagehand zod playwright
python lab/run_scenarios.py
```

## Verified Evidence Summary

Raw outputs recorded in [`evidence/01-stagehand-scenarios.json`](evidence/01-stagehand-scenarios.json), [`evidence/nat_rules.csv`](evidence/nat_rules.csv), and [`evidence/firewall_rules.csv`](evidence/firewall_rules.csv):

| Metric | Observed Value |
| --- | --- |
| Stagehand / Upstream SHA | `@browserbasehq/stagehand 4.5.0` / `e9c01b3` |
| Local LLM | Ollama `llama3.1:8b` via `ClientLLM` `generate` (`7` JSON-schema calls) |
| Credential-Safe Login | `5.07s` (`observe` XPaths `input[1]` / `input[2]`, `credential_leaked_to_llm: false`) |
| Structured Table Extraction | `18.41s` total (`8.41s` NAT table + `9.91s` Firewall table) |
| NAT Rules Exported (`nat_rules.csv`) | `4 / 4` exact match (flagged `NAT-102` world-open WAN SSH `22/tcp`) |
| Firewall Rules Exported (`firewall_rules.csv`) | `5 / 5` exact match (flagged `FW-203` unlogged OOB Telnet `23/tcp`) |
