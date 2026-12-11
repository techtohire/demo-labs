# iac-scanner v0.5.0 Local Terraform Security & Fix Review Lab

Video: https://youtu.be/AbjltiRUAoc

**Upstream Project:** [alphacrack/iac-scanner](https://github.com/alphacrack/iac-scanner) (tested with `iac-scanner==0.5.0`, upstream commit `639f90a`)

This self-contained lab runs **iac-scanner v0.5.0** 100% locally with Ollama (`llama3.1:8b` via `IAC_ANALYSIS_MODEL` and `IAC_FIX_MODEL`, zero cloud keys) against a synthetic vulnerable AWS Terraform module, generating JSON + SARIF 2.1.0 reports, testing `--fail-on high` CI gating, verifying non-destructive `fixed/` output, and re-scanning the AI-generated fix to prove why human review and `terraform validate` remain essential.

> **Upstream Repo Note:** Per repository policy, this folder contains only our own synthetic Terraform fixture, runner, evidence, and documentation — no copy of the upstream repository is included. Install `iac-scanner` directly from PyPI (`pip install "iac-scanner[local]"`) or [https://github.com/alphacrack/iac-scanner](https://github.com/alphacrack/iac-scanner).

## Files

- [`lab/vulnerable_tf/main.tf`](lab/vulnerable_tf/main.tf) — Synthetic AWS Terraform module with open SSH (`0.0.0.0/0`), public-read S3 bucket, and unencrypted publicly accessible RDS PostgreSQL with hardcoded password.
- [`lab/run_scenarios.py`](lab/run_scenarios.py) — Automated 3-scenario harness (`--provider ollama --format both --fail-on high`, rescan of `fixed/main.tf`, and zero-AI `--scan-only` mode).
- [`evidence/01-iac-scanner-scenarios.json`](evidence/01-iac-scanner-scenarios.json) — Raw captured findings, SARIF byte count, `fixed/main.tf` preview, rescan findings, and `--scan-only` output.

## Observed Live Results (`54s` Total Local Runtime)

| Scenario | Elapsed | Observed Result |
| :--- | :--- | :--- |
| **Scenario 1 (Vulnerable Scan + Fix + SARIF)** | `37.02s` | `5` findings (`3 HIGH`, `1 MEDIUM`, `1 LOW`), `9,265`-byte SARIF 2.1.0, `exit=1` (`--fail-on high`), original `main.tf` untouched |
| **Scenario 2 (Rescan AI `fixed/main.tf`)** | `14.48s` | Narrowed SSH to `10.0.0.0/16` and S3 ACL to `private`, but rescan caught 2 real AI fix imperfections: leaked `<user_iac>` tag on line 2 and 1 remaining `HIGH` hardcoded DB password (`exit=1`) |
| **Scenario 3 (Zero-AI `--scan-only`)** | `2.61s` | Completed with `0` LLM calls, wrote `scan-report.json`, `exit=0` |

## Quickstart

```powershell
# 1. Create isolated venv & install iac-scanner[local]
python -m venv .venv
.\.venv\Scripts\pip.exe install "iac-scanner[local]"

# 2. Ensure Ollama is running locally with llama3.1:8b
ollama pull llama3.1:8b

# 3. Run all 3 scenarios
.\.venv\Scripts\python.exe lab\run_scenarios.py
```
