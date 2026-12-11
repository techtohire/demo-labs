# OpenAI Agents SDK — multi-agent HANDOFFS for network change management

Companion lab for the Network Technician video: https://youtu.be/J6nDyUn7yl8

- Upstream project: https://github.com/openai/openai-agents-python
- Upstream source copy: `upstream/openai-agents-python/` (copied from https://github.com/openai/openai-agents-python at commit `24c238d28c9910d78d6166a91ddb3cc3c3b2efd0`; tag v0.26.2)
- Pinned ref: `24c238d28c9910d78d6166a91ddb3cc3c3b2efd0`

## What the demo does

A hands-on look at an open-source multi-agent framework, the OpenAI Agents SDK, where a handoff is a built-in primitive: one agent calls a handoff tool and the framework transfers the conversation and the work to another agent with its own job. Every handoff is a recorded event, so the transfers you see are literal, not narration over a fixed script.

We build a real network change-management workflow from four agents. An intake agent parses a change request, a config agent drafts a Cisco change from a synthetic baseline, a reviewer agent checks it against policy, and an approver produces the final method of procedure and rollback plan. The reviewer catches a genuine miss in the first draft, an access list that relied on the implicit deny instead of an explicit deny-and-log line, and hands it back to the config agent once; the config agent fixes it and the reviewer then approves. The full chain is intake to config to review, back to config, to review again, to approver: six real handoffs across four agents. Everything runs on synthetic data over loopback with no real devices; the change request and router baseline are made up for the lab.

## What is synthetic or shimmed

All targets, data and devices in this lab are synthetic or run only on your own machine (loopback, documentation IP ranges, `.test`/`.example` names). Anything that was patched, shimmed or mocked to make the demo run is described in the Installation and Run sections below and in the video.

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: Python 3.10 (as recorded in the run notes)
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Python 3.10+, a venv.
- `OPENAI_API_KEY` in the environment (the SDK uses OpenAI by default). Model set per-agent (gpt-4.1 here).
- `pip install openai-agents` (pulls in pydantic, the openai client, etc.).

### Install steps (as used in the demo)

**Install**

```
python3 -m venv venv && ./venv/bin/pip install openai-agents
export OPENAI_API_KEY=...        # CHANGE_MODEL env overrides the model (default gpt-4.1)
```

### Versions recorded

- Upstream: `24c238d28c9910d78d6166a91ddb3cc3c3b2efd0` (tag v0.26.2)
- Python / Node / tool versions mentioned in the notes: `Python 3.10`
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run**

```
./venv/bin/python lab/run_change.py      # writes out/run.json (handoff chain + captures + final MOP)
```

**Lab plan (what the video shows)**

- Scenario: change request CR-2048 — harden remote mgmt on a synthetic branch router BR-EDGE-1
  (restrict SSH to NOC subnet 203.0.113.0/28, disable Telnet, SSH v2). Baseline is intentionally insecure
  (transport input telnet ssh; ip ssh version 1). Documentation addresses only; no real device, loopback only.
- Four agents, each with one job and a handoff to the next:
  Intake (parse request) -> Config (draft IOS from baseline) -> Review (policy check) -> Approver (MOP+rollback).
  Review's handoffs include Config (send back) AND Approver (forward), so it can loop.
- Real run chain: Intake -> Config -> Review -> Config -> Review -> Approver (6 handoffs). Review caught a
  genuine model miss: draft #1 relied on the implicit ACL deny and omitted an explicit `deny ip any any log`
  (policy P4), so Review handed it back to Config once; Config added the line; Review then approved.
- Approver produced: FINAL CONFIG, a numbered MOP (pre-checks, apply steps, verification), and a ROLLBACK
  that returns the router to baseline (transport input ssh telnet; ip ssh version 1).

## Files

- No lab sources survived this demo's cleanup, so this folder holds only this README and the upstream source copy. The Installation and Run sections above are reconstructed from the run notes.
- `upstream/openai-agents-python/`: copy of the upstream repository (no `.git`) at `24c238d28c9910d78d6166a91ddb3cc3c3b2efd0`.
