# Microsoft AutoGen Change Advisory Board (CAB) Multi-Agent Lab

Isolated offline lab running **Microsoft AutoGen** (`autogen-agentchat 0.7.5` + `autogen-ext[openai]`) as a three-agent Change Advisory Board (`RoundRobinGroupChat`) against local Ollama `llama3.1:8b` (`http://127.0.0.1:11434/v1`).

## Upstream Project

- Repository: https://github.com/microsoft/autogen
- Pinned upstream commit tested: `8390985108cb1e3881f5f7297765758d8ad2540c`
- Installed package version: `autogen-agentchat 0.7.5`

> Note: Per lab repository policy, upstream source code is not mirrored in this folder. Install `autogen-agentchat` and `autogen-ext[openai]` directly from PyPI or the upstream repository above.

## Lab Architecture

Three `AssistantAgent` participants inside `RoundRobinGroupChat` with composite termination (`TextMentionTermination("CAB_APPROVE") | TextMentionTermination("CAB_REJECT") | MaxMessageTermination(6)`):

1. **NetworkEngineer** — summarizes the proposed BGP/ACL change, blast radius, and rollback plan.
2. **SecurityReviewer** — audits the change strictly against three mandatory NetOps/SecOps rules:
   - Rule 1: No wildcard `permit ip any any` on edge ingress ACLs
   - Rule 2: eBGP peering must include `maximum-prefix` limits and peer authentication (MD5 or TCP-AO)
   - Rule 3: Explicit tested rollback steps must be documented
3. **CABChair** — issues `CAB_REJECT` with required remediations if any rule fails, or `CAB_APPROVE` if all three pass.

## Setup & Reproduction

```bash
python3 -m venv ~/remake-autogen-venv
~/remake-autogen-venv/bin/pip install autogen-agentchat "autogen-ext[openai]"
~/remake-autogen-venv/bin/python lab/run_scenarios.py
```

## Verified Evidence Summary

Raw output recorded in [`evidence/01-autogen-cab-scenarios.json`](evidence/01-autogen-cab-scenarios.json):

| Scenario | Change Request | Elapsed | Messages | Stop Reason | Decision |
| --- | --- | --- | --- | --- | --- |
| Scenario 1 (Unsafe) | `CR-2026-041` (`permit ip any any`, no auth, no max-prefix, no rollback) | `9.32s` | `4` | `Text 'CAB_REJECT' mentioned` | `CAB_REJECT` (3/3 FAIL) |
| Scenario 2 (Hardened) | `CR-2026-042` (TCP/179 scoped ACL + `deny ip any any log`, TCP-AO, `max-prefix 50`, `configure replace`) | `11.44s` | `4` | `Text 'CAB_APPROVE' mentioned` | `CAB_APPROVE` (3/3 PASS) |
