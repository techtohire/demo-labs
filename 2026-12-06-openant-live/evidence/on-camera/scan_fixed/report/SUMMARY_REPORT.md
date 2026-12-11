# app_fixed Security Analysis

**Repository:** Not available
**Language:** python
**Commit:** Not available
**Scan Mode:** Full
**Analysis Date:** 2026-12-08T08:05:29.166777+00:00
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
- Adjudicated in Stage 2: 5 of 6 analyzed units (0 downgraded, 0 upgraded)
- Stage 2 ran on the same model as Stage 1 and is not an independent instrument

## Results

| Outcome | Units |
|---|---|
| Vulnerable | 3 |
| Safe | 2 |
| Protected | 1 |
| Inconclusive | 0 |
| Needs review | 0 |
| Errored | 0 |
| Deduplicated away | 0 |


## Per-Step Durations

| Step | Duration |
|---|---|
| parse | 0.1s |
| app-context | 45.9s |
| enhance | 21.4m |
| analyze | 13.6m |
| verify | 16.9m |
| **Total** | **52.6m** |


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
| 2 | vulnerable | app.py:api_device | CWE-89 | high | verified |


## Not Confirmed

The following findings were not confirmed by Stage 2 (unverified, incomplete, reclassified, or not re-examined):

| # | Finding | Stage 2 |
|---|---|---|
| 1 | vulnerable | unverified |


## Skipped Steps

No steps were skipped.