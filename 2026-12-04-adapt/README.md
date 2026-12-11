# ADAPT (cisco-ie) — autonomous multi-agent network troubleshooting

Companion lab for the Network Technician video: https://youtu.be/z1MDeea9Q3g

- Upstream project: https://github.com/cisco-ie/adapt
- Upstream source copy: `upstream/adapt/` (copied from https://github.com/cisco-ie/adapt at commit `fdcc52b0a4443c64c9c81dfe2896493fd8c530f1`; local-clone HEAD used in demo)
- Pinned ref: `fdcc52b0a4443c64c9c81dfe2896493fd8c530f1`

## What the demo does

Hands-on lab with ADAPT, an open-source autonomous network troubleshooting system from the cisco-ie project. ADAPT uses a team of AI agents on LangGraph and Pydantic AI to take a network alert, plan a diagnostic, run the commands, analyze the output, and report a root cause. We run it entirely on one machine in a safe test mode, against a synthetic OSPF adjacency flap on a lab edge router, using documentation addresses only, so nothing touches a real device or a real network. Watch the five agents work the problem: a Fault Summarizer names the fault, an Action Planner writes a layered, non-disruptive plan, an Action Executor runs each show command, and an Action Analyzer decides whether to continue after every step. ADAPT walks from the flapping OSPF neighbor to high CRC errors on the uplink, correlates the physical-layer corruption to lost OSPF hellos, and recommends replacing the cable or SFP, with any device-changing step gated behind human approval.

## What is synthetic or shimmed

- A custom scenario `tests/test_ospf_crc_lab.yml`: an OSPF adjacency on a lab edge router flapping (dead timer expired). `alert_payload`, `custom_instructions` (a non-disruptive runbook), `device_facts` (simulated cisco CSR1000v), and a `commands:` map returning: neighbor stuck INIT with a 4s dead timer; the uplink up/up but with 1452 input errors / 1452 CRC; the isolated CRC line.
- ADAPT: Fault Summary -> 6-step plan -> execute `show ip ospf neighbor`, `show interfaces GigabitEthernet0/1`, `show interfaces ... | include CRC` -> Analyzer continues each step -> Result Summary states root cause (CRC at L1 corrupting OSPF hellos) and recommends replacing the cable/SFP; the counter-clearing step is gated `requires_approval`, so the case is marked Escalated.
- All addresses inside 192.0.2.0/24 (TEST-NET-1); no real device contacted.

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: Python 3.12 (as recorded in the run notes)
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Python 3.12+, `git`.
- An OpenAI (or other Pydantic-AI-supported) API key for the agents. Models are set in `.env` via `<provider>:<model>` (REASONER_MODEL / LARGE_MODEL / SMALL_MODEL). NOTE: `.env.example` ships `o4-mini` and `gpt-4.1*`; on this box only `openai:gpt-4.1` and `openai:gpt-4.1-mini` were reachable, so set all three to those.
- Docker is OPTIONAL (only for the containerized deploy). Native venv path needs no Docker.
- LOGFIRE_TOKEN is optional — leave blank AND export `LOGFIRE_SEND_TO_LOGFIRE=false LOGFIRE_IGNORE_NO_CONFIG=1` to silence OTLP 401 spam.

### Install steps (as used in the demo)

**Install (native, no Docker — what we used)**

```
git clone https://github.com/cisco-ie/adapt.git
cd adapt
python -m venv venv && . venv/bin/activate
pip install -r requirements.txt     # heavy (napalm/netmiko/streamlit/...) but no torch; ~3 GB
cp .env.example .env                 # then edit models + OPENAI_API_KEY
```

### Versions recorded

- Upstream: `fdcc52b0a4443c64c9c81dfe2896493fd8c530f1` (local-clone HEAD used in demo)
- Python / Node / tool versions mentioned in the notes: `Python 3.12`
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run (lab, offline — no real devices)**

Two safe modes, both set in `configuration/settings.yml`:
- `simulation_mode: true` — the Executor LLM *generates* realistic device output. Robust, but the LLM may "heal" the fault and the Analyzer can short-circuit; outputs are not fully controllable.
- `test_mode: true` + `test_name: <name>` — the Executor replays canned outputs from `tests/test_<name>.yml`. **Deterministic and controllable — use this for a scripted demo.** Command strings in the scenario's `commands:` map must match what the Planner emits exactly, or the executor prints "Simulated command output missing from test data".
Headless driver (bypasses Streamlit): import `agentic_flow` from `graph.py` and `astream({"latest_user_message": <alert json>, "settings": load_settings(settings_path)}, config, stream_mode="custom")`, printing each yielded markdown chunk.

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `lab/local-changes.patch`: local modifications made to the upstream checkout during the demo.
- `upstream/adapt/`: copy of the upstream repository (no `.git`) at `fdcc52b0a4443c64c9c81dfe2896493fd8c530f1`.
