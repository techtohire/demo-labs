# app_vuln Security Analysis

**Repository:** Not available  
**Language:** python  
**Commit:** Not available  
**Scan Mode:** Full  
**Analysis Date:** 2026-12-09T03:20:28.679777+00:00  
**Application Type:** web_app — if `context_source` is "none" AND the app_type value is itself "unknown", render "unknown (not determined — no application context was generated)". An EXPLICIT operator-supplied app_type (e.g. from --app-type) must be rendered as given: an explicit assertion is never overridden by the absent-context rule.  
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
- Adjudicated in Stage 2: 3 of 6 analyzed units (0 downgraded, 0 upgraded)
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
| app-context | 12.9s |
| enhance | 16.7s |
| analyze | 1.6m |
| verify | 9.6s |
| **Total** | **2.2m** |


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

No vulnerabilities were confirmed by Stage 2.


## Not Confirmed

The following findings were not confirmed by Stage 2 (unverified, incomplete, reclassified, or not re-examined):

| # | Finding | Stage 2 |
|---|---|---|
| 1 | vulnerable | unverified |
| 2 | vulnerable | unverified |
| 3 | vulnerable | unverified |


## Coverage

- Test files skipped: 0 (python)  
- Symlinks refused: 0  
- Directories unreadable: 0  

## Skipped Steps

- Step: llm-reachability  
  Reason: not_requested  

- Step: dynamic-test  
  Reason: not_requested  

---

This is an incremental scan. Only the 0/0 unit(s) overlapping changes between [NOT PROVIDED] and [NOT PROVIDED] were analyzed. Findings on unchanged units inherit the most recent prior verdict and are not re-examined here.