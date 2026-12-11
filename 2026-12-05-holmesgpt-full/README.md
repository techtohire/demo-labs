# HolmesGPT AI SRE Agent Hands-On Lab (WAN Link Outage RCA)

Video: https://youtu.be/NEdmMUDPR_M

## Upstream Repository
- **Repo:** https://github.com/HolmesGPT/holmesgpt
- **Pinned Commit Tested:** `b213f8741f4eee52b5f1a25ef93ab160931c560c`
- *(Upstream source is linked only, not vendored in this folder.)*

## What This Lab Proves
- Runs `HolmesGPT/holmesgpt` in WSL Ubuntu (so its `/bin/bash` YAMLTool executor runs natively) routed via LiteLLM to local Ollama (`ollama_chat/llama3.1-64k:latest`) on `127.0.0.1:11434`.
- Locks down HolmesGPT with `lab/holmes_config.yaml` disabling built-in `bash`, `internet`, `skills`, and `kubernetes/*` toolsets so **only** our custom read-only `wan_sre_readonly` YAML toolset (`lab/wan_toolset.yaml`) is active.
- **Scenario 1 (`get_active_alerts`):** Identifies `WANPrimaryPacketLossCritical` firing on `edge-rtr-01.lab.internal` interface `et-0/0/0` facing `ISP-A (AS 64512)`.
- **Scenario 2 (Full RCA via `get_wan_incident_bundle`):** Autonomously correlates `18.4%` packet loss, `412` CRC errors, SFP+ optical RX power drop to `-26.4 dBm` (vs `-14.0 dBm` threshold), BGP peer `198.51.100.2` (`AS 64512`) Hold Timer Expired flaps, and Rack B-04 fiber patch-panel maintenance ticket `CHG-4418`, recommending failover to healthy backup `et-0/0/1` (`-5.1 dBm`, `0%` loss) and physical LC-LC fiber reseating.
- **Edge Case (Read-Only Boundary):** Explicit shutdown request cannot mutate router state because zero write tools or bash access exist.

## Installation & Quick Start (Isolated 127.0.0.1 Lab)
```bash
# In WSL Ubuntu (required for HolmesGPT's /bin/bash YAMLTool executor):
git clone --depth 1 https://github.com/HolmesGPT/holmesgpt.git
python3 -m venv ~/remake-holmes-venv
~/remake-holmes-venv/bin/pip install -e ./holmesgpt

# Run end-to-end scenarios (requires Ollama llama3.1-64k on 127.0.0.1:11434):
python -u lab/run_scenarios.py
```

## Contents
- `lab/sim_wan_telemetry.py` — Isolated loopback HTTP WAN telemetry server (`127.0.0.1:18192`).
- `lab/wan_toolset.yaml` — Custom read-only HolmesGPT YAML toolset.
- `lab/holmes_config.yaml` — Least-privilege config disabling built-in `bash`/`k8s`/`internet`.
- `lab/run_scenarios.py` — End-to-end scenario runner.
- `evidence/01-holmesgpt-scenarios.json` — Raw captured HolmesGPT CLI outputs and tool calls.
