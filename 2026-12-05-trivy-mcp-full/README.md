# Trivy MCP Server v0.0.20 Hands-On Lab (Local AI CVE & Dockerfile Triage)

Video: https://youtu.be/mT0JlUuFiLI

## Upstream Repository
- **Repo:** https://github.com/aquasecurity/trivy-mcp
- **Plugin / Trivy Version / Pinned Commit:** `trivy-mcp v0.0.20` / Trivy CLI `0.77.0` (embedded lib `v0.68.2`) / commit `076c9b4ed23b460a598ba6b3fe644ad73e737113`
- **Upstream Copy:** Included under `upstream/trivy-mcp/` (without `.git`).

## What This Lab Proves
- Installs official Aqua `trivy plugin install mcp` (`v0.0.20`) inside `aquasec/trivy:latest` (`0.77.0`) and runs over Streamable HTTP bound strictly to `127.0.0.1:18091/mcp` exposing all **6 tools** (`scan_filesystem`, `scan_image`, `scan_repository`, `findings_list`, `findings_get`, `trivy_version`).
- **Scenario 1 (Two-Step Batch Store CVE Triage):** Calls `scan_filesystem` (`fixedOnly=true`, `CRITICAL/HIGH`) on `sample_app/requirements.txt` -> `batch_id` + compact `findings_list` isolating **1 CRITICAL** (`CVE-2020-14343` in `PyYAML 5.3.1 -> 5.4`) and **8 HIGH** (`CVE-2023-30861` in `Flask 2.2.2 -> 2.3.2` + 7 `urllib3 1.26.5 -> 2.8.0` CVEs).
- **Scenario 2 (Dockerfile Misconfigs):** Catches `DS002` (**HIGH**, root user) and `DS026` (**LOW**, no `HEALTHCHECK`) on `sample_app/Dockerfile`, then re-scans `sample_app_fixed/Dockerfile` -> `counts: {}` (**0 findings**).
- **Scenario 3 (Local Ollama `qwen3:8b`):** Generates a 4,304-character DevSecOps triage table & CI workflow on localhost.
- **Edge Cases & Observed Quirks:** Verifies JSON-RPC `-32603` errors on missing `targetType` and nonexistent paths, and documents two real v0.0.20 upstream quirks (camelCase `batchID` assertion in `findings_list` and short hash `i` lookup in `findings_get`).

## Quick Start (Isolated 127.0.0.1 Lab)
```bash
docker pull aquasec/trivy:latest
docker run --rm -v /tmp/trivy-mcp-cache:/root/.trivy aquasec/trivy:latest plugin install mcp
python -u lab/run_scenarios.py
```

## Contents
- `upstream/trivy-mcp/` — Pinned upstream source (`076c9b4`).
- `lab/sample_app/` & `lab/sample_app_fixed/` — Synthetic vulnerable Python requirements + vulnerable/hardened Dockerfiles.
- `lab/run_scenarios.py` — End-to-end Streamable HTTP runner + Ollama CVE triage + edge-case tests.
- `evidence/01-trivy-mcp-scenarios.json` — Raw captured Trivy MCP responses and Ollama report.
