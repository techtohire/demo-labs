# ApexHunter Hands-On: Agentic Beacon-to-Breach Threat Hunting (Offline DuckDB + Ollama Lab)

Hands-on offline SOC threat-hunting lab running [ApexHunter](https://github.com/bogdanticu88/ApexHunter) (pinned upstream commit `340325973895c3ce04c3f9ffda29c48fc5021693`) against synthetic RFC 5737 forensic logs (`dns_events.csv` and `sysmon_logs.csv`) using DuckDB SQL + local Ollama (`llama3.1:8b`, zero cloud API keys, 100% offline).

> **Upstream repository (linked only, not copied):** https://github.com/bogdanticu88/ApexHunter (`340325973895c3ce04c3f9ffda29c48fc5021693`)
> **Synthetic Data Only:** All IP addresses (`198.51.100.x`, `192.0.2.x`, `203.0.113.x`) and domains (`*.corp.example`, `*.c2-sim.example`) use RFC 5737 / RFC 2606 documentation ranges.

## What This Lab Proves

1. **Scenario 0 — Real Upstream Bugs Caught & Documented (`commit 3403259`):**
   - `apexhunter/loader.py:38` (`DataLoader.load_all()`) omits `return self.conn` when `data_dir` exists, causing `'NoneType' object has no attribute 'execute'` on every SQL step. Our runner documents the bug live and applies a 1-line runtime shim (`return self.conn`) without mutating upstream git.
   - `apexhunter/reporter.py:51` calls `json.dump()` without `default=str`, so DuckDB `Timestamp` columns must be cast with `CAST(timestamp AS VARCHAR)` in YAML SQL queries.
2. **Scenario 1 — Incident Beacon-to-Breach Hunt (`6.18s`, `$0.00`):**
   - `step_1_dns_beacon`: `1` hit on `198.51.100.42` (7 repetitive `*.c2-sim.example` queries) -> exports `target_host=198.51.100.42`.
   - `step_2_process_pivot`: `2` Sysmon hits -> exports `suspect_host_name=wkstn-fin-42` (`winword.exe -> powershell.exe -enc -> beacon_agent.exe` to `203.0.113.77:8443`).
   - `step_3_llm_triage`: `14` joined rows -> local Ollama `llama3.1:8b` returns `is_suspicious: true`, `confidence: 95`, recommends isolating `wkstn-fin-42` and blocking `203.0.113.77:8443`, and writes a `2,197`-char Markdown report with Mermaid execution flow and MITRE ATT&CK Navigator JSON (`T1071.001`, `T1568.002`, `T1059.001`).
3. **Scenario 2 — Clean Baseline Verification (`0.17s`, `0` LLM calls):**
   - Running the exact same 3-step playbook against `data_clean/` returns `0` hits at `step_1_dns_beacon` and short-circuits cleanly with zero false positives.

## Quickstart (WSL Ubuntu + Local Ollama)

```bash
python3 -m venv ~/remake-apexhunter-venv
~/remake-apexhunter-venv/bin/pip install 'git+https://github.com/bogdanticu88/ApexHunter.git'
~/remake-apexhunter-venv/bin/python lab/run_scenarios.py
```

## Lab Layout

- `lab/beacon_to_breach.yaml` — 3-step DuckDB SQL + Ollama threat-hunting playbook with `output_vars` chaining and `CAST(timestamp AS VARCHAR)`.
- `lab/run_scenarios.py` — Generates RFC 5737 incident + clean CSV datasets, reproduces the upstream `loader.py:38` bug, runs both hunts with the 1-line runtime shim, and writes `evidence/01-apexhunter-scenarios.json`.
- `evidence/01-apexhunter-scenarios.json` — Raw verified execution telemetry, LLM triage JSON, and Markdown report excerpts.
