# OpenAnt AI AppSec Agent vs a Vulnerable Flask App (Local Ollama Lab)

Video: https://youtu.be/nBo4Q1qUfu4

Hands-on lab walking through [Knostic OpenAnt](https://github.com/knostic/OpenAnt) (`openant-core 0.1.0`, pinned upstream commit `22c2003a1cc181a4a564ce55aba575f1a77afb85`) running 100% locally in WSL Ubuntu with Ollama (`llama3.1:8b`, `$0.00` cost, zero cloud API keys) against a self-owned synthetic Flask NetOps Diagnostics app.

> **Upstream repository (linked only, not copied):** https://github.com/knostic/OpenAnt (`22c2003a1cc181a4a564ce55aba575f1a77afb85`)
> **Authorization & Scope:** All static, adversarial verification, and Flask `test_client()` checks run exclusively against our own synthetic loopback Flask apps (`lab/vulnerable_app` and `lab/fixed_app`).

## What This Lab Proves

1. **Scenario 1 — Stage 1 Detection + Stage 2 Verification on `lab/vulnerable_app/app.py`:**
   - OpenAnt's Python parser extracts `4` analysis units (`3` Flask route handlers + `1` module unit) in `0.26s`.
   - Stage 1 (`analyze`) detects **all 3 intentional vulnerabilities** (`vulnerable: 3`, `safe: 1`):
     - `VULN-55de48` — `app.py:ping_device` (`CWE-78` OS Command Injection via `shell=True`, severity `high`, Stage 2 `agreed`)
     - `VULN-de96fb` — `app.py:lookup_device` (`CWE-89` SQL Injection via f-string SQLite query, severity `high`, Stage 2 `agreed`)
     - `VULN-88072f` — `app.py:read_backup` (Path Traversal via `os.path.join`, mapped as `CWE-94` by local 8B model, severity `critical`, Stage 2 `unverified` -> `needs_review`)
   - OpenAnt emits `pipeline_output.json`, `report/SUMMARY_REPORT.md`, and per-finding `report/disclosures/`, returning CI exit code `1`.
2. **Scenario 2 — Remediation & Rescan on `lab/fixed_app/app.py`:**
   - After remediating all three endpoints (allowlist regex + `shell=False` in `ping_device`, parameterized SQLite `?` query in `lookup_device`, and `SAFE_FILE_RE` + `Path.resolve().is_relative_to(BACKUP_ROOT)` in `read_backup`), OpenAnt clears **both** `ping_device` (`CWE-78`) and `lookup_device` (`CWE-89`) to `SAFE` (`3` safe, `1` vulnerable).
   - **Honest Local-Model Benchmark:** On `read_backup`, `llama3.1:8b` produces a false positive claiming no validation exists on `file` — demonstrating why OpenAnt itself prints a `same_model_verification: true` warning when Stage 1 and Stage 2 share the same small local model.
3. **Scenario 3 — Runtime Verification on `lab/fixed_app/app.py`:**
   - Flask `test_client()` proves `fixed_app` rejects SQLi (`400`), path traversal `../../etc/passwd` (`400`), and command injection `127.0.0.1;id` (`400`) while serving benign device (`200`, 1 row) and backup (`200`) requests cleanly.

## Quickstart (WSL Ubuntu + Local Ollama)

```bash
# 1. Install openant-core from upstream into an isolated venv
python3 -m venv ~/remake-openant-venv
~/remake-openant-venv/bin/pip install "git+https://github.com/knostic/OpenAnt.git#subdirectory=libs/openant-core" flask

# 2. Configure local Ollama provider (zero cloud API keys, $0 cost)
mkdir -p ~/.config/openant
cp lab/openant_config.json ~/.config/openant/config.json

# 3. Scan vulnerable_app (Stage 1 + Stage 2 verification + report)
~/remake-openant-venv/bin/openant scan ./lab/vulnerable_app \
  --language python --level all --verify --enhance-mode single-shot \
  --workers 1 --llm-config local-ollama --output /tmp/openant-vuln

# 4. Scan fixed_app and compare results
~/remake-openant-venv/bin/openant scan ./lab/fixed_app \
  --language python --level all --verify --enhance-mode single-shot \
  --workers 1 --llm-config local-ollama --output /tmp/openant-fixed
```

## Lab Layout

- `lab/vulnerable_app/app.py` — Self-owned Flask NetOps Diagnostics app with 3 intentional OWASP flaws (`CWE-78`, `CWE-89`, `CWE-22`).
- `lab/fixed_app/app.py` — Hardened version fixing all 3 endpoints.
- `lab/openant_config.json` — Hand-authored `$schema_version: 2` local Ollama provider config.
- `lab/run_scenarios.py` — Consolidates OpenAnt JSON artifacts and executes Flask `test_client()` runtime proofs.
- `evidence/01-openant-scenarios.json` — Raw verified metrics and findings from all 3 scenarios.
