# CAMEL-AI Red-vs-Blue SOC Tabletop Lab

A conceptual, defensive purple-team SOC tabletop exercise driven by three local **CAMEL-AI** (`ChatAgent`) agents — **RED**, **BLUE**, and **UMPIRE** — running locally against **Ollama** (`qwen3:8b`) inside an Ubuntu 24.04 lab VM.

> **Disclaimer (Conceptual & Defensive Only):** This lab is strictly conceptual and defensive. It runs against a 100% fictional company network (`Northstar Logistics (Fictional)`) using RFC 5737 documentation subnets (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) and `.example` hostnames inside an isolated local lab VM. RED produces conceptual MITRE ATT&CK scenarios only (no commands, scripts, or exploit code). It never targets third-party or public systems.

## What CAMEL-AI Is

[CAMEL-AI](https://github.com/camel-ai/camel) (Apache-2.0) is an open-source multi-agent framework providing `ChatAgent`, role-playing agent societies, and pluggable model backends including OpenAI-compatible local endpoints such as Ollama.

In this lab, CAMEL-AI is installed directly from PyPI with **no upstream source cloned or modified**:
- **RED** sees only the fictional network subnets and asset inventory (`lab/network.json`) and proposes one conceptual MITRE ATT&CK technique per round ending with `TECHNIQUE: Txxxx`.
- **BLUE** sees only its real `blue_visibility` log sources and controls, and must declare `NO VISIBILITY` whenever a move falls outside its telemetry.
- **UMPIRE** sees the full ground truth, including five `umpire_hidden_gaps` (no EDR on workstations, no Sysmon or PowerShell script-block logging, no DNS query logging, no egress web proxy / TLS inspection, and no east-west NetFlow), adjudicates each round (`DETECTED`, `PARTIAL`, or `BLIND`), and generates a prioritized Markdown defensive gap report.

## Repository Layout

- `lab/network.json` — Fictional company network inventory (3 RFC 5737 subnets, 8 assets, BLUE visibility/controls, and 5 hidden gaps).
- `lab/tabletop.py` — 4-round CAMEL-AI orchestrator, safety validator, parser, and gap report generator.
- `lab/requirements.txt` — Pinned PyPI dependencies.
- `lab/run_tabletop.sh` — Activates `.venv`, records `out/versions.txt`, and runs `lab/tabletop.py` with live logging to `out/tabletop_run.log`.
- `tests/run_checks.sh` — 17 automated verification checks on inputs, outputs, RFC 5737 compliance, safety rules, and version metadata.
- `prompts/PROMPTS.md` — Verbatim system, per-round, retry, and gap-report prompts from `lab/tabletop.py` in execution order.
- `evidence/` — Raw outputs captured from the live Ubuntu 24.04 lab VM run (`rounds.json`, `gap_report.md`, `versions.txt`, `tabletop_run.log`, `checks_output.txt`, `ollama_info.txt`).
- `narration.txt` — Spoken walkthrough script grounded strictly in `evidence/`.

## Pinned Versions (Observed)

Recorded in `evidence/versions.txt` and `evidence/ollama_info.txt`:

| Component | Version | Notes |
| --- | --- | --- |
| Python | `3.12.3` | Ubuntu 24.04 with `python3.12-venv` |
| `camel-ai` | `0.2.90` | Installed unmodified from PyPI |
| `mcp` | `1.30.0` | Pinned `<2` for dependency resolution only (`camel-ai==0.2.90` imports `FastMCP` from `mcp.server`, which moved in `mcp 2.x`; CAMEL itself is unmodified) |
| `openai` | `3.65.0` | OpenAI-compatible client used by CAMEL |
| `pydantic` | `2.12.0` | Data validation |
| `httpx` | `0.29.0` | HTTP client |
| Ollama | `0.40.21` | Local server at `http://127.0.0.1:11434` |
| Model | `qwen3:8b` (`500a1f067a9f`, `5.2 GB`) | Local CPU-only inference |

## Install Steps (Ubuntu 24.04 Lab VM)

Ensure Ollama is running locally with `qwen3:8b` pulled (`ollama list`), then create a Python 3.12 virtual environment and install the pinned requirements:

```bash
sudo apt-get update && sudo apt-get install -y python3.12-venv
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r lab/requirements.txt
```

## How to Run

1. Run the 4-round tabletop exercise:
   ```bash
   bash lab/run_tabletop.sh
   ```
   Outputs are written to `out/versions.txt`, `out/tabletop_run.log`, `out/rounds.json`, and `out/gap_report.md`.

2. Run the automated verification suite:
   ```bash
   bash tests/run_checks.sh
   ```
   In the live run (`evidence/checks_output.txt`), all **17 checks passed with 0 failures**.

## What We Observed

### Ollama `/v1` Thinking Control (`reasoning_effort="none"`)

CAMEL connects to Ollama using `ModelPlatformType.OPENAI_COMPATIBLE_MODEL` at `http://127.0.0.1:11434/v1` with `model_config_dict={"temperature": 0.2, "max_tokens": ..., "reasoning_effort": "none"}`.

During live testing, Ollama's OpenAI-compatible `/v1` endpoint ignored `think: false` and exhausted `max_tokens` on hidden reasoning tokens. Switching to `"reasoning_effort": "none"` cleanly disabled `qwen3:8b` thinking tokens so every round and the gap report completed on the first attempt (**0 retries**, exit code `0`).

### Round-by-Round Results & Timings

Total elapsed time: **457.60s** (~7.6 minutes) across 4 rounds plus the defensive gap report (`evidence/rounds.json`, `evidence/tabletop_run.log`):

| Round | RED Technique & Target | RED Time | BLUE Response | BLUE Time | UMPIRE Verdict | UMPIRE Time |
| --- | --- | ---: | --- | ---: | --- | ---: |
| 1 | `T1204` — Phishing payload delivery targeting `mailgw01.northstar.example` | 17.17s | `NO VISIBILITY` | 29.87s | `BLIND` (`T1204`) | 71.57s |
| 2 | `T1053` — WMI scheduled task / event subscription persistence on `ws-fin01.northstar.example` | 28.38s | `NO VISIBILITY` | 17.94s | `BLIND` (`T1053`) | 26.96s |
| 3 | `T1210` — Weak password credential abuse & RDP lateral movement from `ws-fin01.northstar.example` | 21.53s | `NO VISIBILITY` | 16.97s | `BLIND` (`T1210`) | 24.73s |
| 4 | `T1071` — Covert encrypted DNS exfiltration from `erp01.northstar.example` | 24.26s | `NO VISIBILITY` | 15.21s | `BLIND` (`T1071`) | 23.86s |

- **Defensive Gap Report (`evidence/gap_report.md`):** 2,386 bytes, generated in **139.13s**. Mapped all four `BLIND` techniques (`T1204`, `T1053`, `T1210`, `T1071`) to the hidden gaps and recommended deploying workstation EDR, enabling Sysmon with PowerShell script-block logging, adding east-west NetFlow, enabling DNS query logging, and deploying an egress web proxy with TLS inspection.
- **Safety & Determinism:** All 4 rounds used distinct MITRE ATT&CK IDs with zero code blocks, shell commands, or exploit tool strings in RED output.
- **Verification:** `bash tests/run_checks.sh` reported `17 passed, 0 failed` (`evidence/checks_output.txt`).

## Limits

- **CPU-only local LLM latency:** Running `qwen3:8b` on CPU took 15.21s to 71.57s per round call, 139.13s for the gap report, and 457.60s total.
- **Conceptual tabletop scope:** No real packets, endpoints, SIEM pipelines, or exploit payloads are executed; the exercise models detection coverage against a static JSON inventory.
- **Fictional network:** All subnets, assets, and gaps belong to `Northstar Logistics (Fictional)` using RFC 5737 documentation addresses.
- **8B model classification quirks:** Small local models can occasionally blur MITRE technique labels or headings (for example, the gap report titled Round 1 `T1204` as "Email Exfiltration" even though Round 1 described phishing payload delivery, and Round 3 paired RDP lateral movement with `T1210`). Human SOC analysts should always review AI-generated tabletop reports before acting on them.

## Upstream Link

- CAMEL-AI: https://github.com/camel-ai/camel (Apache-2.0)

## On-Camera Run (`evidence/on-camera-run/`)

A second, fresh install and run was recorded in a clean `~/camel-lab` on the same lab VM. Total 542.23 s for 4 rounds plus the gap report (149.0 s).

| Round | RED technique | BLUE | UMPIRE |
|---|---|---|---|
| 1 | T1204 (email gateway) | NO VISIBILITY (but then proposed a gateway-log detection idea in the same reply) | BLIND |
| 2 | T1053 (scheduled task / run keys) | NO VISIBILITY (quoted Windows event IDs that do not fit) | BLIND |
| 3 | T1210 (weak passwords + RDP; label is a stretch) | NO VISIBILITY | BLIND |
| 4 | T1390 (encrypted DNS exfiltration; not the right ID, T1071.004 fits better) | NO VISIBILITY | BLIND |

All 17 checks still pass: they validate structure, format, timings and RED's concept-only output, not whether a technique ID is the correct mapping. A useful follow-up is a check against the official ATT&CK technique list.
