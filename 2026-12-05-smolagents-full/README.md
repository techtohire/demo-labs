# smolagents 1.26.0 CodeAgent Hands-On: Network Forensics on a Packet Capture (Local Ollama Lab)

Video: https://youtu.be/fPrKSM2c9Zk

Hands-on offline network-forensics lab running [HuggingFace smolagents](https://github.com/huggingface/smolagents) (`v1.26.0`, pinned upstream commit `c2398ddc6c9236b812e1299a82cdf86b8753cc4b`) `CodeAgent` with local Ollama (`qwen3:8b`, zero cloud API keys) against a synthetic RFC 5737 PCAP generated with Scapy.

> **Upstream repository (linked only, not copied):** https://github.com/huggingface/smolagents (`c2398ddc6c9236b812e1299a82cdf86b8753cc4b`)
> **Synthetic Data Only:** All IPv4 addresses (`198.51.100.x`, `192.0.2.x`, `203.0.113.77`) and domains (`*.corp.example`, `c2-sync.example`) are 100% synthetic RFC 5737 / RFC 2606 packet fixtures.

## What This Lab Proves

1. **Scenario 1 — Autonomous `CodeAgent` PCAP Forensics (`147.28s`, 6 Steps, Local `qwen3:8b`):**
   - `CodeAgent` writes and executes real Python code inside smolagents' restricted AST `LocalPythonExecutor`, invoking three read-only Scapy `@tool` functions (`pcap_overview`, `pcap_http_beacons`, `pcap_syn_scans`).
   - Autonomously self-corrects JSON key assumptions across Steps 1–6 (`19,725` input / `6,112` output tokens) and returns exact verified forensics:
     - **Total packets:** `20`
     - **Compromised host:** `198.51.100.42`
     - **HTTP C2 Beacon:** `203.0.113.77:8080`, exact `60.0s` interval (`0.0s` stdev)
     - **Internal TCP SYN Scan:** `198.51.100.50` across 7 ports (`22, 23, 80, 443, 445, 3389, 8443`)
     - **3 concrete containment actions** (isolate `198.51.100.42`, block `203.0.113.77:8080`, drop scan traffic to `198.51.100.50`)
2. **Scenario 2 — `LocalPythonExecutor` AST Sandbox Guardrail:**
   - Attempting `import os; os.system('id')` inside `LocalPythonExecutor(additional_authorized_imports=["json"])` is blocked deterministically with `InterpreterError: Import of os is not allowed`.

## Quickstart (WSL Ubuntu + Local Ollama)

```bash
python3 -m venv ~/remake-smolagents-venv
~/remake-smolagents-venv/bin/pip install 'smolagents[openai]' scapy
~/remake-smolagents-venv/bin/python lab/run_scenarios.py
```

## Lab Layout

- `lab/run_scenarios.py` — Generates `netops_incident.pcap` with Scapy, runs `CodeAgent` + `LocalPythonExecutor` guardrail check, and writes `evidence/01-smolagents-scenarios.json`.
- `evidence/01-smolagents-scenarios.json` — Raw verified forensics output and AST sandbox block proof.
