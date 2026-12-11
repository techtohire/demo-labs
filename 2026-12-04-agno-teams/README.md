# Agno multi-agent Teams — NetOps config-review board (2026-12-04)

Companion lab for the Network Technician video: https://youtu.be/jUsojcujsWg

- Upstream project: https://github.com/agno-agi/agno
- Upstream source copy: `upstream/agno/` (copied from https://github.com/agno-agi/agno at commit `2a536810bb49ee76ec7484fa8acf28e68c07086a`; tag v3.3.0)
- Pinned ref: `2a536810bb49ee76ec7484fa8acf28e68c07086a`

## What the demo does

A hands-on walkthrough of Agno, an open-source framework for building agents and teams of agents. We build a three-agent "change-review board" - a planner, a config-reviewer, and a compliance-checker - and point it at synthetic router and firewall configs that break a written security policy. Running in coordinate mode, a team leader delegates each part of the job to the right specialist, and we trace the actual agent-to-agent handoffs so you can see three separate agents hand work to each other, not one model doing it all. The members find the misconfigurations, map them to the policy with severities and pass/fail, and the leader synthesizes a single change report with a findings table and an ordered remediation plan.

Everything is a safe lab: the device configs are synthetic and built locally, all addresses come from the documentation ranges reserved for examples, and no real device or network is ever touched. The multi-agent handoffs shown are real, captured from the run.

## What is synthetic or shimmed

- `lab/inputs/edge-rtr1.cfg` — synthetic Cisco-style router config with planted violations: plaintext `enable password`, `no service password-encryption`, `snmp-server community public RW`, `permit ip any any` ACL, telnet VTY lines, unauthenticated NTP, no logging host. All addresses RFC5737 (192.0.2.0/24 LAN, 198.51.100.0/24 MGMT, 203.0.113.0/24 WAN).
- `lab/inputs/edge-fw1.cfg` — synthetic iptables-style firewall: default-ACCEPT chains, telnet (23) open from 0.0.0.0/0, FORWARD any->any, no deny logging.
- `lab/inputs/security-policy.md` — 7-rule baseline (SSH only/no telnet; SNMPv3 only/no communities/no RW; encrypted passwords; default-deny/no permit-any-any; mgmt plane restricted to the mgmt subnet; logging incl. deny logging; authenticated NTP).
- `lab/driver.py` — the 3 agents + the coordinate Team; captures handoffs to trace.json and writes change_report.md.

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: Python 3.11 (as recorded in the run notes)
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Python 3.11+ virtualenv.
- `pip install agno openai` (we used agno 3.3.0).
- `OPENAI_API_KEY` in the environment (your machine already has one). We used `OpenAIChat(id="gpt-4.1")`.
- No other API keys needed. No local model required (unlike the ApexHunter demo).

### Install steps (as used in the demo)

**Install steps**

```
python3 -m venv agno-venv
./agno-venv/bin/pip install -U agno openai
```

### Versions recorded

- Upstream: `2a536810bb49ee76ec7484fa8acf28e68c07086a` (tag v3.3.0)
- Python / Node / tool versions mentioned in the notes: `Python 3.11`
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run steps**

- Imports: `from agno.agent import Agent`, `from agno.team import Team`, `from agno.models.openai import OpenAIChat`.
- Define 3 member Agents, each with `name`, `role`, `model=OpenAIChat(id="gpt-4.1")`, and focused `instructions`.
- Build `Team(name=..., members=[planner, configreviewer, compliancechecker], model=OpenAIChat(id="gpt-4.1"), mode="coordinate", ...)`.
- Call `result = team.run(task)` where `task` embeds the policy + both configs inline.
- Read handoffs from `result.messages` (tool_calls named `delegate_task_to_member`), member work from `result.member_responses`, final answer from `result.get_content_as_string()`.

## Files

- No lab sources survived this demo's cleanup, so this folder holds only this README and the upstream source copy. The Installation and Run sections above are reconstructed from the run notes.
- `upstream/agno/`: copy of the upstream repository (no `.git`) at `2a536810bb49ee76ec7484fa8acf28e68c07086a`.
- Upstream files removed from the copy because they contain secret-scanner-style test fixtures (fake keys/tokens/private keys shipped in the upstream tests or examples); get them from the upstream repo at the pinned commit:
  - `agno/libs/agno/agno/knowledge/remote_content/github.py`
  - `agno/libs/agno/tests/unit/knowledge/test_github_loader.py`
  - `agno/libs/agno/tests/unit/knowledge/test_remote_content_config.py`
