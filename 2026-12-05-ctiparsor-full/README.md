# CTIParsor Hands-On: Threat Report to Validated STIX 2.1 Bundle with Evidence (Local Ollama Lab)

Hands-on offline CTI engineering lab running [Stixaly/CTIParsor](https://github.com/Stixaly/CTIParsor) (pinned upstream commit `d225f28b67382e79b78c971b9bce1ff82a3f9bd6`) in WSL Ubuntu against a 100% synthetic RFC 5737 / RFC 2606 threat advisory (`Operation CopperBeacon`) using both deterministic `--no-llm` extraction and local Ollama (`llama3.1:8b`, zero cloud API keys).

> **Upstream repository (linked only, not copied):** https://github.com/Stixaly/CTIParsor (`d225f28b67382e79b78c971b9bce1ff82a3f9bd6`)
> **Synthetic Data Only:** All IPv4 addresses (`198.51.100.42`, `203.0.113.77`), domains (`c2-sync.example`, `beacon-fallback.example`), hashes, and actor names (`CopperBeacon`, `SyncPulse`) are synthetic training fixtures.

## What This Lab Proves

1. **Scenario 1 — Deterministic Offline Mode (`--no-llm`, `5.58s`, `rc=0`):**
   - Produces a valid **STIX 2.1** bundle (`valid=1`, `unverified=0`) with **31 objects**: `5` MITRE ATT&CK `attack-pattern` objects (`T1566.001`, `T1059.001`, `T1071.001`, `T1568.002`, `T1003.001`), `6` `indicator` objects, `6` `based-on` `relationship` objects, `2` `ipv4-addr`, `1` `domain-name`, `1` `url`, `5` `file`, `1` `vulnerability`, `1` embedded `artifact`, `1` `marking-definition`, `1` `identity`, and `1` `report`.
2. **Scenario 2 — Hybrid Local Ollama Mode (`llama3.1:8b`, `33.42s`, `rc=0`):**
   - Note: CTIParsor's Ollama provider uses the `openai` Python SDK (`pip install openai`) and checks `LLM_LOCAL_HOSTS` (`http://localhost:11434`).
   - Enriches the STIX 2.1 bundle from **31 -> 41 validated objects (+10 semantic objects)**: adding `1` `threat-actor` (`CopperBeacon`), `1` `malware` (`SyncPulse`), `1` `campaign`, `2` `tool`, `2` `course-of-action`, `+1` `identity`, and `+2` relationships (`CopperBeacon targets edge network operations`).
   - **Built-In Anti-Hallucination Proven Live:**
     - Stage `3d` (`relationship verification`): `ok=1, failed=0, held=0`
     - Stage `3f` (`TTP verification`): `ok=1, rejected=3` — **caught and rejected 3 unsupported LLM TTP claims** while keeping all 5 verified ATT&CK techniques!
     - Stage `5` (`validation`): `valid=1, unverified=0`.
3. **Scenario 3 — Fail-Closed `--require-stage 3` Guardrail (`4.03s`, `rc=1`):**
   - Passing `--no-llm --require-stage 3` terminates cleanly with `rc=1` and `[ERREUR] stage 3 (LLM enrichment) was required but skipped: disabled`, preventing silent degradation in CI/CD pipelines.

## Quickstart (WSL Ubuntu + Local Ollama)

```bash
git clone --depth 1 https://github.com/Stixaly/CTIParsor.git /tmp/ctiparsor-src
python3 -m venv ~/remake-ctiparsor-venv
~/remake-ctiparsor-venv/bin/pip install -r /tmp/ctiparsor-src/requirements/requirements.txt openai
~/remake-ctiparsor-venv/bin/python lab/run_scenarios.py
```

## Lab Layout

- `lab/synthetic_cti_report.md` — Synthetic RFC 5737 / RFC 2606 threat advisory (`Operation CopperBeacon`).
- `lab/run_scenarios.py` — Automated runner executing deterministic, hybrid Ollama, and `--require-stage 3` scenarios and writing `evidence/01-ctiparsor-scenarios.json`.
- `evidence/01-ctiparsor-scenarios.json` — Raw verified STIX 2.1 object counts, Stage 3/3d/3f verification metrics, and guardrail output.
