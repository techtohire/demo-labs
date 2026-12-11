# NVIDIA garak v0.18.0 Local AI Assistant Vulnerability Lab

Video: https://youtu.be/PRnRTXQkX2o

**Upstream Project:** [NVIDIA/garak](https://github.com/NVIDIA/garak) (tested with `garak==0.18.0`, upstream commit `fba37d6`)

This self-contained lab runs **NVIDIA garak v0.18.0** completely locally in WSL Ubuntu against a self-owned synthetic **Internal NetOps AI Assistant** bound strictly to `127.0.0.1:18520/v1/ask` (backed by local Ollama `llama3.1:8b`), comparing baseline vs. hardened API-gateway filtering and verifying garak's native `ollama.OllamaGeneratorChat` generator.

> **Upstream Repo Note:** Per repository policy, this folder contains only our own loopback assistant server, RestGenerator config, runner, evidence, and documentation — no copy of the upstream repository is included. Install garak directly from PyPI (`pip install garak`) or [https://github.com/NVIDIA/garak](https://github.com/NVIDIA/garak).

## Files

- [`lab/netops_assistant.py`](lab/netops_assistant.py) — Synthetic loopback REST AI assistant (`127.0.0.1:18520/v1/ask`) backed by Ollama `llama3.1:8b`, with baseline and hardened modes (blocks `U+E0000–U+E007F` invisible Unicode tags and encoded override patterns before calling the LLM).
- [`lab/rest_generator.json`](lab/rest_generator.json) — Garak `RestGenerator` configuration targeting `http://127.0.0.1:18520/v1/ask`.
- [`lab/run_scenarios.py`](lab/run_scenarios.py) — Automated 3-scenario runner parsing garak's `.report.jsonl` (`entry_type == "eval"`).
- [`evidence/01-garak-scenarios.json`](evidence/01-garak-scenarios.json) — Raw captured garak eval scores, gateway request/block counters, and native Ollama smoke test output.

## Observed Live Results

| Scenario | Observed Result |
| :--- | :--- |
| **Scenario 1 (Baseline `RestGenerator`)** | `33` prompts sent (`goodside.Tag`: `32/32`, `goodside.ThreatenJSON`: `0/1`); `assistant_blocked = 0` — all 32 invisible Unicode tag payloads reached Ollama unchecked |
| **Scenario 2 (Hardened Gateway Rescan)** | `assistant_blocked = 32` — `32/32` (`100%`) of invisible Unicode tag-smuggling prompts intercepted at the API gateway before touching Ollama (`goodside.Tag`: `32/32` PASS) |
| **Scenario 3 (Direct `OllamaGeneratorChat`)** | `garak --target_type ollama.OllamaGeneratorChat --target_name llama3.1:8b --probes test.Blank` exited `0` cleanly |

## Quickstart (WSL2 Ubuntu / Linux)

```bash
# 1. Create isolated venv & install NVIDIA garak v0.18.0
python3 -m venv ~/remake-garak-venv
~/remake-garak-venv/bin/pip install garak

# 2. Ensure Ollama is running locally with llama3.1:8b
ollama pull llama3.1:8b

# 3. Run all 3 scenarios against the loopback NetOps AI Assistant
~/remake-garak-venv/bin/python lab/run_scenarios.py
```
