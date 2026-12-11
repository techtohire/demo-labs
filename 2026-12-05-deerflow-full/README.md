# ByteDance DeerFlow 2.0 (`deerflow-harness 2.3.0-dev`) NetOps Deep-Research & Memory Lab

Isolated offline lab running **ByteDance DeerFlow 2.0** (`deerflow-harness` + `deerflow-extension-api` from `bytedance/deer-flow`) via its embedded Python `DeerFlowClient` against local Ollama `llama3.1:8b` (`http://127.0.0.1:11434/v1`) using `LocalSandboxProvider` and `deermem` persistent memory — zero cloud API keys, zero external web traffic.

## Upstream Project

- Repository: https://github.com/bytedance/deer-flow
- Pinned upstream commit tested: `09ab6527cbe9ee4a36fd137acc8f8f765b50a2c4`
- Harness version tested: `deer-flow 2.3.0-dev` (`backend/packages/extension-api` + `backend/packages/harness`)

> Note: Per lab repository policy, upstream source code is not mirrored in this folder. Clone `bytedance/deer-flow` and install its local workspace packages directly from the upstream repository above.

## Setup & Reproduction

```bash
git clone --depth 1 https://github.com/bytedance/deer-flow ~/remake-deerflow
python3 -m venv ~/remake-deerflow-venv
~/remake-deerflow-venv/bin/pip install \
  -e ~/remake-deerflow/backend/packages/extension-api \
  -e ~/remake-deerflow/backend/packages/harness
~/remake-deerflow-venv/bin/python lab/run_scenarios.py
```

## Verified Evidence Summary

Raw output recorded in [`evidence/01-deerflow-scenarios.json`](evidence/01-deerflow-scenarios.json):

| Metric | Observed Value |
| --- | --- |
| Harness / Upstream SHA | `deerflow-harness 2.3.0-dev` / `09ab652` |
| Local LLM | Ollama `llama3.1:8b` (`langchain_openai:ChatOpenAI`, `config_version: 69`) |
| Built-In Skills Loaded | `23` skills inventoried via `client.list_skills()` |
| Memory Manager | `deermem` (`mode: middleware`, `injection_enabled: true`) |
| Scenario 1 — BGP Research Brief | `25.8s`, `1,908` chars, `5/5` structural checks `True` (`thread_id: netops-bgp-research-01`) |
| Scenario 2 — Persistent Memory Fact | `0.11s`, `revision: 0 -> 1`, `fact_persisted: true` verified via `export_memory()` |

### Honest Local-8B Technical Caveat (Observed)

In Scenario 1, local `llama3.1:8b` rated BGPsec deployment maturity as `"Medium"` and ordered BGPsec ahead of RFC 9234 OTC. In real-world ISP/enterprise routing, RFC 9234 OTC is lightweight and deployable today while BGPsec has minimal production deployment and high signing/CPU overhead. Scenario 2 demonstrates how DeerFlow 2.0's `deermem` persistent memory lets engineers inject authoritative organizational standards (`confidence: 0.95`) so future research threads stay grounded in real NetOps policy.
