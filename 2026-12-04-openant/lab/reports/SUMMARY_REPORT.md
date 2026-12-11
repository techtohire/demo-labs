# vulnflask Security Analysis

**Repository:** Not available  
**Language:** python  
**Commit:** 079a9c3a18cc32d0aa41a8cef67d9185df7c8f42  
**Scan Mode:** Full  
**Analysis Date:** 2026-12-05T01:06:06.963856+00:00  
**Application Type:** web_app  
**Processing Level:** reachable

## Methodology

Two-stage analysis:
1. Stage 1: LLM-based vulnerability detection on filtered code units
2. Stage 2: Attacker simulation to verify exploitability

Attacker model: Remote attacker with browser access, no server-side access, no admin credentials.

## Pipeline Statistics

- Parsed: 5 units
- In scope after reachability filter: 5 of 5 units (0.0% pruned)
- Analyzed in Stage 1: 5 units
- Adjudicated in Stage 2: 2 of 5 analyzed units (0 downgraded, 0 upgraded)
- Stage 2 ran on the same model as Stage 1 and is not an independent instrument

## Results

| Outcome | Units |
|---|---|
| Vulnerable | 2 |
| Safe | 3 |
| Protected | 0 |
| Inconclusive | 0 |
| Needs review | 0 |
| Errored | 0 |
| Deduplicated away | 0 |


## Per-Step Durations

| Step | Duration |
|---|---|
| parse | 0.0s |
| app-context | 1.6s |
| enhance | 8.8s |
| analyze | 1.8s |
| verify | 2.8s |
| **Total** | **15.0s** |


## Per-Step Costs

| Step | Actual |
|---|---|
| parse | $0.00 |
| app-context | $0.00 |
| enhance | $0.05 |
| analyze | $0.03 |
| verify | $0.01 |
| **Total** | **$0.09** |


## Confirmed Vulnerabilities

| # | Vulnerability | Location | CWE | Severity | Verified |
|---|---|---|---|---|---|
| 1 | vulnerable | app.py:ping | CWE-78 | critical | verified |
| 2 | vulnerable | app.py:lookup | CWE-89 | critical | verified |


## Coverage

### Discovery

- python:
  - Directories excluded: 2
  - Named exclusions:
    - .git (1) — example: .git
    - .venv (1) — example: .venv
  - Excluded dir names overflow: 0

- Test files skipped (python): 0
- Symlinks refused: 0
- Directories unreadable: 0
- No parse errors
- No languages excluded
- Analysis not degraded

## Skipped Steps

- llm-reachability: not_requested
- dynamic-test: not_requested