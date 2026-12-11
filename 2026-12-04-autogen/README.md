# AutoGen — a 4-agent Change Advisory Board (planner/risk_reviewer/implementer/auditor) reviews a NetOps VLAN+ACL change with a real rejection-and-revision loop

Companion lab for the Network Technician video: https://youtu.be/hLhxBwykfKM

- Upstream project: https://github.com/microsoft/autogen
- Upstream source copy: `upstream/autogen/` (copied from https://github.com/microsoft/autogen at commit `06da36080c503cdce95b46c77b14ae6c60409fc0`; tag pyautogen-v0.10.0 (latest release; exact version unknown))
- Pinned ref: `06da36080c503cdce95b46c77b14ae6c60409fc0`

## What the demo does

Four specialized AI agents run a network Change Advisory Board using Microsoft's open-source multi-agent framework, AutoGen. A planner drafts a VLAN and access-list change, a risk reviewer checks it against a written change policy, an implementer turns the approved plan into exact device configuration plus a rollback plan, and an auditor applies the change to simulated switches and verifies the result. The whole workflow is driven by handoffs: each agent does its part and hands the shared conversation to the next, and - crucially - the reviewer can hand work backward, which is how a real rejection-and-revision loop happens on screen. Every agent is GPT-4o and every handoff is real AutoGen. On screen throughout: the two core switches are simulated on the loopback interface and every address and config is synthetic. No real network is touched.

AutoGen's "Swarm" pattern gives each agent a list of the other agents it may hand off to; when an agent finishes, it emits a handoff and AutoGen routes control to the named agent along with the full shared transcript, until a termination condition ends the run. That makes the pipeline an explicit, inspectable chain of specialists rather than a black box.

The run: the planner drafts a first-pass guest-WiFi VLAN change, but (against a five-rule policy only the reviewer holds) it picks a VLAN ID outside the approved range, writes an overly broad permit, omits logged denies to the management and data subnets, gives a vague rollback, and never applies the ACL inbound. The risk reviewer checks it rule by rule, replies REJECTED with four specific reasons, and hands it back. The planner revises to fix every reason; the reviewer APPROVES and hands off to the implementer, which produces the exact IOS-style config for both switches (named extended ACL with logged denies to the management and data subnets, then a permit scoped to the guest subnet) plus a concrete rollback. The auditor then uses a tool to apply the config to both simulated switches over the loopback interface, reads back each device's state and an automated compliance check, and confirms all six policy checks pass on each before issuing its verdict.

Disclosures shown on screen: this is a synthetic lab; the two core switches are simulated by a small loopback program that holds each switch's VLANs and ACLs, accepts config, and answers show commands; all addressing uses the reserved documentation ranges. The agent reasoning and the AutoGen handoffs are entirely real and captured from a live run.

## What is synthetic or shimmed

All targets, data and devices in this lab are synthetic or run only on your own machine (loopback, documentation IP ranges, `.test`/`.example` names). Anything that was patched, shimmed or mocked to make the demo run is described in the Installation and Run sections below and in the video.

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: Python 3.13 (as recorded in the run notes)
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Python 3.13 venv (uv). OPENAI_API_KEY (box injects it). Model gpt-4o. NO Docker.
- PACKAGES: `autogen-agentchat`==0.7.5 + `autogen-ext[openai]` (import namespace `autogen_agentchat` / `autogen_ext`).
  Classes: from autogen_agentchat.agents import AssistantAgent; from autogen_agentchat.teams import Swarm;
  from autogen_agentchat.conditions import TextMentionTermination, MaxMessageTermination;
  from autogen_agentchat.messages import HandoffMessage, ToolCallRequestEvent, ToolCallExecutionEvent;
  from autogen_ext.models.openai import OpenAIChatCompletionClient.

### Install steps (as used in the demo)

**Install**

`uv venv venv --python 3.13 && uv pip install autogen-agentchat "autogen-ext[openai]"`
INSTALL TRAP: do NOT `pip install ag2` — PyPI `ag2` 1.4.0 is a NAME-COLLISION package (Agent/Task/Toolkit API, imports
as `ag2`, NOT AutoGen). The real AutoGen/AG2 uses the `autogen*` namespaces. Use Microsoft's autogen-agentchat as above.

### Versions recorded

- Upstream: `06da36080c503cdce95b46c77b14ae6c60409fc0` (tag pyautogen-v0.10.0 (latest release; exact version unknown))
- Python / Node / tool versions mentioned in the notes: `Python 3.13`
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run (lab + tool)**

1. Lab (all loopback, synthetic, RFC5737; built by me):
   - `lab/devices.py`: an IOS-style switch model (parses vlan/name/ip access-list extended/permit-deny/interface/
     ip address/ip access-group in) + show_vlan_brief + show_acls + a `compliance(dev)` policy check. compliance()
     accepts ANY new guest VLAN in the approved range 50-79 (not just one hard-coded id — important: the agents pick
     their own id, e.g. 55 or 60), requires an ACL applied inbound, logged denies to mgmt 198.51.100.0/24 AND data
     192.0.2.0/24, and no 'permit ip any any'.
   - `lab/devsim.py`: a ThreadingTCPServer on 127.0.0.1:9191 holding two switches (core-sw-1, core-sw-2). Protocol over
     a socket: first line `APPLY <device>` then the config block then `---END---` (returns apply_log + show_vlan_brief
     + show_ip_access_lists + compliance_ok + compliance_checks as JSON), or `SHOW <device>`. Start it, RECORD THE PID
     to out/devsim.pid, and stop it by that pid (pkill gotcha: devsim.py is a bare-script cmdline). RESET it (restart)
     before each real run so device state is clean.
2. `lab/cab.py`: 4 AssistantAgents (gpt-4o, temperature 0.3):
   - planner (handoffs=[risk_reviewer]) — gets ONLY the change intent (not the policy), drafts a first-pass plan, and
     on a handback revises to fix every listed reason.
   - risk_reviewer (handoffs=[planner, implementer]) — holds the 5-rule policy; replies 'REJECTED'+numbered reasons and
     hands to planner, or 'APPROVED' and hands to implementer. Strict.
   - implementer (handoffs=[auditor]) — emits the exact IOS config for both switches (logged mgmt+data denies, a permit
     SCOPED to the guest subnet — NOT any/any) + a rollback plan.
   - auditor (tools=[apply_and_verify], reflect_on_tool_use=True) — calls the tool for core-sw-1 and core-sw-2, reads the
     compliance result, writes a verdict, ends with 'AUDIT COMPLETE'.
   Swarm(participants=[planner, risk_reviewer, implementer, auditor],
         termination_condition=TextMentionTermination("AUDIT COMPLETE") | MaxMessageTermination(40)); run via
   `team.run_stream(task=INTENT)`, print HandoffMessage/ToolCall events -> out/cab_run.log.

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `upstream/autogen/`: copy of the upstream repository (no `.git`) at `06da36080c503cdce95b46c77b14ae6c60409fc0`.
- Upstream files removed from the copy because they contain secret-scanner-style test fixtures (fake keys/tokens/private keys shipped in the upstream tests or examples); get them from the upstream repo at the pinned commit:
  - `autogen/dotnet/samples/dev-team/docs/github-flow-getting-started.md`
