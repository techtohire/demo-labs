# Semgrep 1.188.0 Official MCP Server Local AppSec Audit Lab

Video: https://youtu.be/1Fb2IOMyEj0

**Upstream Project:** [semgrep/semgrep](https://github.com/semgrep/semgrep) (tested with `semgrep==1.188.0`, upstream commit `f769b01`)

This self-contained lab runs Semgrep's official built-in MCP server (`semgrep mcp -t stdio`, `SEMGREP_SEND_METRICS=off`) inside WSL Ubuntu alongside a 100% local Ollama model (`qwen3:8b`) to audit a synthetic Python NetOps inventory application we own, triage findings locally, apply fixes, and prove a clean `3 -> 0` rescan.

> **Upstream Repo Note:** Per repository policy, this folder contains only our own lab code, custom Semgrep rules, evidence, and documentation — no copy of the upstream repository is included. Install Semgrep directly from PyPI (`pip install semgrep`) or [https://github.com/semgrep/semgrep](https://github.com/semgrep/semgrep).

## Files

- [`lab/netops_app.py`](lab/netops_app.py) — Synthetic vulnerable NetOps inventory app (Line 12 f-string SQLi, Line 18 `subprocess.run(..., shell=True)`, Line 23 `yaml.UnsafeLoader`).
- [`lab/netops_app_fixed.py`](lab/netops_app_fixed.py) — Hardened version using parameterized `?` SQLite queries, `shell=False` argument list, `yaml.safe_load()`, and env-var secret lookup.
- [`lab/netops_rules.yaml`](lab/netops_rules.yaml) — Custom 3-rule NetOps Semgrep YAML policy (`netops-no-sqli-fstring`, `netops-no-shell-true`, `netops-no-unsafe-yaml`).
- [`lab/run_scenarios.py`](lab/run_scenarios.py) — Python MCP client harness exercising `semgrep mcp -t stdio` across 4 scenarios + local Ollama `qwen3:8b`.
- [`evidence/01-semgrep-mcp-scenarios.json`](evidence/01-semgrep-mcp-scenarios.json) — Raw MCP responses, findings, AST snippet, Ollama brief, and guardrail error output.

## Observed Live Results

| Scenario | Elapsed | Observed Result |
| :--- | :--- | :--- |
| **Scenario 1 (`semgrep_scan_with_custom_rule`)** | `0.39s` | Caught all 3 `ERROR` findings on `netops_app.py` (Lines 12, 18, 23; OSS engine, offline) |
| **Scenario 2 (`get_abstract_syntax_tree` + Ollama)** | `7.35s` | Returned live OCaml generic AST JSON + 1,376-char `qwen3:8b` Python remediation brief |
| **Scenario 3 (Hardened Rescan)** | `0.36s` | `netops_app_fixed.py` returned `findings_count: 0`, `is_error: false` (`3 -> 0` verified) |
| **Scenario 4 (Invalid YAML Guardrail)** | `0.35s` | Malformed rule cleanly returned `is_error: true` (Semgrep exit 7) without crashing stdio server |

## Quickstart (WSL2 Ubuntu / Linux)

```bash
# 1. Create isolated venv & install Semgrep + MCP SDK
python3 -m venv ~/remake-semgrep-venv
~/remake-semgrep-venv/bin/pip install semgrep mcp

# 2. Ensure Ollama is running locally with qwen3:8b
ollama pull qwen3:8b

# 3. Run the 4-scenario Semgrep MCP audit harness
~/remake-semgrep-venv/bin/python lab/run_scenarios.py
```
