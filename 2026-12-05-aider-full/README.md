# Aider 0.86.2 Local NetOps CLI Development Lab

Video: https://youtu.be/JLBfOoHcDGI

**Upstream Project:** [Aider-AI/aider](https://github.com/Aider-AI/aider) (tested with `aider-chat==0.86.2`, upstream commit `5dc9490`)

This self-contained lab runs **Aider v0.86.2** completely offline against local Ollama (`ollama_chat/llama3.1:8b` on `http://127.0.0.1:11434`, `AIDER_ANALYTICS=false`) to build, test, and extend a Python Cisco IOS configuration security auditor CLI inside an isolated Git repository.

> **Upstream Repo Note:** Per repository policy, this folder contains only our own lab runner, evidence, and documentation — no copy of the upstream repository is included. Install Aider directly from PyPI (`pip install aider-chat`) or [https://github.com/Aider-AI/aider](https://github.com/Aider-AI/aider).

## Files

- [`lab/run_scenarios.py`](lab/run_scenarios.py) — End-to-end automated harness that initializes an isolated Git repo (`netaudit_repo`) with synthetic RFC 5737 Cisco IOS configs (`edge-rtr-01.cfg`, `core-sw-01.cfg`), a starter `audit_cli.py`, and 5 pytest specs (`tests/test_audit_cli.py`), then runs:
  1. **Baseline Pytest:** Proves 4 of 5 unit tests fail (`returncode=1`).
  2. **Scenario 1 (`--auto-test` + `--read`):** Aider implements `NET001` (Telnet on VTY, HIGH), `NET002` (default SNMP `public`/`private`, HIGH), and `NET003` (missing `service password-encryption`, MEDIUM), auto-commits `76158bc`, and passes 5/5 pytest checks.
  3. **Scenario 2 (`--no-auto-commits`):** Aider adds a `--summary` flag (`SUMMARY: total=3 high=2 medium=1`) while leaving `M audit_cli.py` uncommitted for `git diff` review, and all 5 pytest checks stay green.
- [`evidence/01-aider-scenarios.json`](evidence/01-aider-scenarios.json) — Raw captured stdout, pytest outputs, JSON CLI runs, `git diff`, `git log --stat`, and generated `audit_cli.py`.

## Observed Live Results

| Step | Observed Result |
| :--- | :--- |
| **Baseline Pytest** | `4 failed, 1 passed in 0.46s` (`returncode=1`) |
| **Scenario 1 (Build + `--auto-test`)** | `66.06s`, `1.9k sent, 765 received`, auto-committed `76158bc` (`+24/-2`), `5 passed in 0.25s`; CLI returns `exit=1` (3 findings) on `edge-rtr-01.cfg` and `exit=0` (`[]`) on `core-sw-01.cfg` |
| **Scenario 2 (`--no-auto-commits`)** | `41.09s`, `1.4k sent, 606 received`, `M audit_cli.py` left uncommitted (`+5 lines` in `git diff`), prints `SUMMARY: total=3 high=2 medium=1`, `5 passed in 0.34s` |
| **Guardrail (`--read`)** | `sample_configs/edge-rtr-01.cfg` and `tests/test_audit_cli.py` remained byte-for-byte untouched |

## Quickstart

```powershell
# 1. Create isolated venv & install aider-chat + pytest
python -m venv .venv
.\.venv\Scripts\pip.exe install aider-chat pytest

# 2. Ensure Ollama is running locally with llama3.1:8b
ollama pull llama3.1:8b

# 3. Run the automated Aider NetOps CLI lab
.\.venv\Scripts\python.exe lab\run_scenarios.py
```
