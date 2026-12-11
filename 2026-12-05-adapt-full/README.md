# Cisco ADAPT Multi-Agent Network Troubleshooting Local Lab

Video: https://youtu.be/pkarZl4nPQQ

**Upstream Project:** [cisco-ie/adapt](https://github.com/cisco-ie/adapt) (tested at upstream commit `fdcc52b`)

This self-contained lab exercises Cisco's open-source **ADAPT** (AI-Driven Action Planner & Troubleshooter) 5-agent LangGraph + PydanticAI workflow and FastAPI Alert Queue completely locally in WSL Ubuntu using Ollama (`llama3.1-64k:latest` / `qwen3:8b`) with `LOGFIRE_SEND_TO_LOGFIRE=false` and zero cloud API keys.

> **Upstream Repo Note:** Per repository policy, this folder contains only our own lab runner, evidence, and documentation — no copy of the upstream repository is included. Clone ADAPT directly from [https://github.com/cisco-ie/adapt](https://github.com/cisco-ie/adapt).

## Files

- [`lab/run_scenarios.py`](lab/run_scenarios.py) — Automated 3-scenario harness:
  1. **Scenario 1 (`bgp_neighbor_down`):** Runs ADAPT's built-in NCS 5508 BGP Neighbor Down fixture with read-only Golden Rules (`fault_summary_node` -> `init_deps`).
  2. **Scenario 2 (`interface_flap`, `adaptive_mode=True`):** Traverses 5 live LangGraph nodes (`fault_summary_node -> init_deps -> action_planner -> action_router -> action_executor`), generating approval-gated diagnostic (`requires_approval=False`) and config (`requires_approval=True`) steps.
  3. **Scenario 3 (`alert_queue.py` FastAPI on `127.0.0.1:18510`):** Verifies `POST /alert` persisting valid RFC 5737 JSONL (`HTTP 200`) and rejecting malformed JSON (`HTTP 400`).
- [`evidence/01-adapt-scenarios.json`](evidence/01-adapt-scenarios.json) — Raw captured LangGraph node states, streamed Markdown outputs, honest local-8B `ActionAnalysisReport` retry trace, and FastAPI Alert Queue responses.

## Observed Live Results

| Scenario | Observed Result |
| :--- | :--- |
| **Scenario 1 (`bgp_neighbor_down`)** | `FaultSummary` validated (`NCS5508-1`, `High`, `bgp_state: Down`); `init_deps` loaded 6-device inventory (`CSR1000v`, `ios 16.9.3`, `reachable=True`) |
| **Scenario 2 (`interface_flap`)** | 5 LangGraph nodes traversed; generated 2 strictly read-only `show` steps obeying Golden Rules (`Step 1` auto-executed in Simulation Mode, `Step 2` flagged `requires_approval=True`); local 8B hit `UnexpectedModelBehavior` on deeply nested `ActionAnalysisReport` (use 32B+ or frontier model for `REASONER_MODEL`) |
| **Scenario 3 (`POST /alert` API)** | Valid RFC 5737 alert -> `HTTP 200 {"status":"success"}` written to `workbench/alert_queue.txt`; invalid JSON -> `HTTP 400 {"status":"error",...}` |

## Quickstart (WSL2 Ubuntu / Linux)

```bash
# 1. Clone ADAPT locally and install into an isolated venv
git clone --depth 1 https://github.com/cisco-ie/adapt.git /tmp/remake-adapt-src
python3 -m venv ~/remake-adapt-venv
~/remake-adapt-venv/bin/pip install -r /tmp/remake-adapt-src/requirements.txt

# 2. Ensure Ollama is running locally with llama3.1-64k:latest
# 3. Run the automated 3-scenario harness
~/remake-adapt-venv/bin/python lab/run_scenarios.py
```
