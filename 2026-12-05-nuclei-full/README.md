# Nuclei v3.11.1 + Local AI Agent Hands-On Lab (Authorized Isolated 127.0.0.1 Target Only)

Video: https://youtu.be/Kz7z_gWmyrY
> **Strict Authorization Notice:** Every scan in this lab targets ONLY an isolated synthetic web application we own running on `http://127.0.0.1:18190`. Never scan systems you do not own or lack written authorization to test.

## Upstream Repository
- **Repo:** https://github.com/projectdiscovery/nuclei
- **Engine Version / Pinned Commit:** `v3.11.1` (`a716951fdc2b24e184016852681941beacd036e6`)
- **Upstream Copy:** Included under `upstream/nuclei/` (without `.git`).

## What This Lab Proves
- Validates 4 custom YAML templates with `nuclei -validate` (`exit=0`) and proves malformed YAML (`INVALID_VERB`) is rejected cleanly (`exit=1`).
- Runs `projectdiscovery/nuclei:latest` (`v3.11.1`) against our vulnerable local synthetic NetOps portal (`http://127.0.0.1:18190`), returning **4 structured JSONL findings**:
  - `lab-env-exposure` (**HIGH**) on `/.env`
  - `lab-debug-api-unauth` (**HIGH**) on `/api/v1/debug/metrics`
  - `lab-git-head-exposure` (**MEDIUM**) on `/.git/HEAD`
  - `lab-missing-sec-headers` (**INFO**) on `/`
- Proves CI/CD severity gating (`-severity high` isolates exactly the **2** blocking High exposures).
- Generates a 2,883-character prioritized AppSec remediation & CI/CD gating plan locally using Ollama `qwen3:8b`.
- Restarts the local target in `--hardened` mode and re-runs Nuclei, proving **4 -> 0 findings**.

## Quick Start (Isolated 127.0.0.1 Lab)
```bash
docker pull projectdiscovery/nuclei:latest
python -u lab/run_scenarios.py
```

## Contents
- `upstream/nuclei/` — Pinned upstream source (`a716951`).
- `lab/target_app.py` — Stdlib Python HTTP target bound strictly to `127.0.0.1:18190` (supports vulnerable and `--hardened` modes).
- `lab/templates/` — 4 custom multi-matcher Nuclei YAML templates.
- `lab/run_scenarios.py` — Full validate -> scan -> severity-gate -> Ollama triage -> hardened rescan -> invalid-YAML runner.
- `evidence/01-nuclei-scenarios.json` — Raw captured JSONL findings, Ollama remediation plan, and verification outputs.
