# app_vuln Security Analysis

**Repository:** Not available
**Language:** python
**Commit:** Not available
**Scan Mode:** Full
**Analysis Date:** 2026-12-08T04:32:36.863939+00:00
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
- Adjudicated in Stage 2: 6 of 6 analyzed units (0 downgraded, 0 upgraded)
- Stage 2 ran on the same model as Stage 1 and is not an independent instrument

## Results

| Outcome | Units |
|---|---|
| Vulnerable | 3 |
| Safe | 3 |
| Protected | 0 |
| Inconclusive | 0 |
| Needs review | 0 |
| Errored | 0 |
| Deduplicated away | 0 |


## Per-Step Durations

| Step | Duration |
|---|---|
| parse | 0.1s |
| app-context | 1.4m |
| enhance | 17.9m |
| analyze | 11.7m |
| verify | 15.6m |
| **Total** | **46.5m** |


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
| 1 | vulnerable | app.py:api_ping | CWE-78 | high | verified |
| 2 | vulnerable | app.py:api_device | CWE-89 | critical | verified |


## Not Confirmed

The following findings were not confirmed by Stage 2 (unverified, incomplete, reclassified, or not re-examined):

| # | Finding | Stage 2 |
|---|---|---|
| 1 | vulnerable | unverified |


## Coverage

- test files skipped: python: 0
- symlinks skipped: 0
- directories unreadable: 0
- parse errors: []
- excluded languages: {}
- degraded: false

## Skipped Steps

No steps were skipped.

---

## Vulnerabilities

| ID         | Name         | Location              | CWE ID | Severity | Verified   | Language |
|------------|--------------|-----------------------|--------|----------|------------|----------|
| VULN-58cf2d | VULNERABLE   | app.py:api_ping       | 78     | high     | static     | python   |
| VULN-1b489d | VULNERABLE   | app.py:api_device     | 89     | critical | static     | python   |
| VULN-6c7049 | SAFE         | app.py:__module__     | 0      | high     | static     | python   |

## Durations

- parse: 0.09
- app-context: 81.0
- enhance: 1071.42
- analyze: 701.44
- verify: 935.64

## Costs

- parse: 0.0
- app-context: 0.0
- enhance: 0.0
- analyze: 0.0
- verify: 0.0

