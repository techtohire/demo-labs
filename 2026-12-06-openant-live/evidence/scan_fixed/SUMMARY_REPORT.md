# app_fixed Security Analysis

**Repository:** Not available
**Language:** python
**Commit:** Not available
**Scan Mode:** Full
**Analysis Date:** 2026-12-08T05:25:57.271117+00:00
**Application Type:** web_app
**Processing Level:** reachable

## Methodology

Two-stage analysis:
1. Stage 1: LLM-based vulnerability detection on filtered code units
2. Stage 2: Attacker simulation to verify exploitability

Attacker model: Remote attacker with browser access, no server-side access, no admin credentials.

## Pipeline Statistics

- Parsed: 6 units
- In scope after reachability filter: 6 of 6 units (0.0% pruned)
- Analyzed in Stage 1: 6 units
- Adjudicated in Stage 2: 4 of 6 analyzed units (0 downgraded, 0 upgraded)
- Stage 2 ran on the same model as Stage 1 and is not an independent instrument

## Results

| Outcome | Units |
|---|---|
| Vulnerable | 2 |
| Safe | 3 |
| Protected | 1 |
| Inconclusive | 0 |
| Needs review | 0 |
| Errored | 0 |
| Deduplicated away | 0 |


## Per-Step Durations

| Step | Duration |
|---|---|
| parse | 0.1s |
| app-context | 53.9s |
| enhance | 18.3m |
| analyze | 12.1m |
| verify | 12.0m |
| **Total** | **43.3m** |


## Per-Step Costs

| Step | Actual |
|---|---|
| parse | $0.00 |
| app-context | $0.00 |
| enhance | $0.00 |
| analyze | $0.00 |
| verify | $0.00 |
| **Total** | **$0.00** |


## Confirmed Vulnerabilities

| # | Vulnerability | Location | CWE | Severity | Verified |
|---|---|---|---|---|---|
| 1 | vulnerable | app.py:api_ping | CWE-78 | critical | verified |
| 2 | vulnerable | app.py:api_status | CWE-89 | critical | verified |


## Skipped Steps

No steps were skipped.