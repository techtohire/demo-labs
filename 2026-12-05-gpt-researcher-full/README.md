# GPT Researcher 0.17.0 Offline Local-Docs Network Brief Lab

Video: https://youtu.be/XpPP8si_ilk

**Upstream Project:** [assafelovic/gpt-researcher](https://github.com/assafelovic/gpt-researcher) (tested with `gpt-researcher==0.17.0`, upstream commit `38bfe68`)

This self-contained lab runs **GPT Researcher v0.17.0** completely offline against three synthetic RFC 5737 network engineering Markdown documents using local Ollama (`ollama:llama3.1:8b` for LLM and embeddings) and a loopback no-op custom retriever (`127.0.0.1:18505/search`) to enforce a true zero-web air-gap.

> **Upstream Repo Note:** Per repository policy, this folder contains only our own synthetic local docs, lab runner, evidence, and documentation — no copy of the upstream repository is included. Install `gpt-researcher` directly from PyPI (`pip install gpt-researcher`) or [https://github.com/assafelovic/gpt-researcher](https://github.com/assafelovic/gpt-researcher).

## Key Upstream Air-Gap Finding (`v0.17.0`)

In `gpt_researcher/skills/researcher.py:197`, `report_source="local"` still calls `_get_context_by_web_search(...)`, which triggers 1 initial search call against `RETRIEVER` per research run. Setting `RETRIEVER=custom` and `RETRIEVER_ENDPOINT=http://127.0.0.1:18505/search` (returning `[]` locally) intercepts every call cleanly on loopback (`noop_retriever_intercepted_calls: 2`, zero external packets).

## Files

- [`lab/local_docs/01-wan-architecture.md`](lab/local_docs/01-wan-architecture.md) — Synthetic AS 65100 WAN architecture (`ISP-A` 10G MPLS, `ISP-B` 2G DIA+IPsec, BFD `300ms x 3`).
- [`lab/local_docs/02-incident-postmortem-inc4409.md`](lab/local_docs/02-incident-postmortem-inc4409.md) — Synthetic `INC-4409` optical brownout (`-25.8 dBm`, `480 CRC/min`, `90s` BGP hold-timer blackhole).
- [`lab/local_docs/03-change-policy-sop.md`](lab/local_docs/03-change-policy-sop.md) — Synthetic `CAB-NET-014` SOP (`02:00-04:00 UTC Sunday`, RX `> -18.0 dBm`, `5%` prefix-loss rollback trigger).
- [`lab/run_scenarios.py`](lab/run_scenarios.py) — Automated 3-scenario runner + loopback no-op custom retriever.
- [`evidence/01-gpt-researcher-scenarios.json`](evidence/01-gpt-researcher-scenarios.json) — Raw timings, ground-truth checks, intercepted retriever count, and full generated Markdown reports.

## Observed Live Results (`63.45s` Total Offline)

| Scenario | Elapsed | Observed Result |
| :--- | :--- | :--- |
| **Scenario 1 (Cited WAN & INC-4409 Brief)** | `31.68s` | `2,604` chars, `7/7` ground-truth metrics verified, inline citations to all 3 `.md` files, `0` web URLs |
| **Scenario 2 (SFP+ Cutover Checklist)** | `26.06s` | `2,711` chars, exact window (`02:00-04:00 UTC`), RX (`-18.0 dBm`), BFD (`300ms x 3`), rollback (`5%` / `1%`), `0` web URLs |
| **Scenario 3 (Empty `DOC_PATH` Guardrail)** | `2.36s` | Failed closed cleanly: `ValueError: Failed to load any documents!` (`sources=0`) |
| **Air-Gap Interception** | — | `noop_retriever_intercepted_calls = 2` (zero external network traffic) |

## Quickstart

```powershell
# 1. Create isolated venv & install gpt-researcher + langchain-ollama
python -m venv .venv
.\.venv\Scripts\pip.exe install gpt-researcher langchain-ollama

# 2. Ensure Ollama is running locally with llama3.1:8b
ollama pull llama3.1:8b

# 3. Run all 3 offline local-doc scenarios
.\.venv\Scripts\python.exe lab\run_scenarios.py
```
