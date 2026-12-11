# Wazuh MCP Server v5.1.1 Hands-On Lab (AI SOC Triage & Scoped JWT Auth)

Video: https://youtu.be/iv02qI1aTIE

## Upstream Repository
- **Repo:** https://github.com/gensecaihq/Wazuh-MCP-Server
- **Version / Pinned Commit:** `v5.1.1` (`5fa9b0e726711a1b6ab426e590c661e988578e06`)
- **Upstream Copy:** Included under `upstream/Wazuh-MCP-Server/` (2.21 MB without `.git`).

## What This Lab Proves
- Runs `gensecaihq/Wazuh-MCP-Server` v5.1.1 over stateless Streamable HTTP (**MCP `2026-07-28`**) against an isolated loopback Wazuh Manager 4.14.11 HTTPS API (`127.0.0.1:55001`) and Wazuh Indexer OpenSearch simulator (`127.0.0.1:19200`).
- Exchanges an API key for a scoped `wazuh:read` JWT Bearer token exposing **41 read-only SIEM tools** while hiding `wazuh_block_ip`.
- Correlates Level 12 SSH brute-force + root login (`198.51.100.44`, MITRE `T1110.001`/`T1078`) and Level 10 `/etc/sudoers` FIM (`T1548.003`) on `edge-fw-01.lab.internal` with Critical `CVE-2024-6387` (`openssh-server 1:9.6p1-3ubuntu13`).
- Detects disconnected Agent `003` (`db-core-03.lab.internal`, Rocky Linux 9.4) and confirms cluster health (`wazuh-master`).
- Generates a 1,675-character SOC incident brief locally using Ollama `qwen3:8b` with zero cloud egress.
- Verifies negative security guardrails: unauthenticated `POST /mcp` -> `401 Unauthorized`, legacy `GET /sse` -> `410 Gone`, and direct `wazuh_block_ip` call with `wazuh:read` -> refused (`Insufficient permissions`).

## Quick Start (Isolated 127.0.0.1 Lab)
```bash
python -m venv .venv
.venv/Scripts/pip install -e ./upstream/Wazuh-MCP-Server fastapi uvicorn httpx cryptography
.venv/Scripts/python -u lab/run_scenarios.py
```

## Contents
- `upstream/Wazuh-MCP-Server/` — Pinned upstream source (`5fa9b0e`).
- `lab/sim_wazuh.py` — Loopback Wazuh Manager 4.14.11 HTTPS + Wazuh Indexer simulator with synthetic RFC 5737 telemetry.
- `lab/run_scenarios.py` — End-to-end test runner covering `/health`, `/ready`, JWT exchange, Scenarios 1–3, Ollama SOC triage, and edge cases.
- `evidence/02-wazuh-scenarios.json` — Raw captured MCP tool outputs, Ollama SOC brief, and guardrail test results.
