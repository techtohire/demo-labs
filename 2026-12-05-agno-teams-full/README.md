# Agno Teams (agno 3.3.0) Multi-Agent Cisco IOS Config Audit Lab

Isolated offline lab running **Agno** (`agno 3.3.0`) `Team(delegate_to_all_members=True)` with three specialist `Agent` members (`BGPAuditor`, `ACLAuditor`, `MgmtHardeningAuditor`) coordinated by a `Team` Leader against local Ollama `llama3.1:8b` (`http://127.0.0.1:11434/v1`).

## Upstream Project

- Repository: https://github.com/agno-agi/agno
- Pinned upstream commit tested: `f7425ab03e2ab41f0f4384e93df7022283f48b27`
- Installed package version: `agno 3.3.0`

> Note: Per lab repository policy, upstream source code is not mirrored in this folder. Install `agno` and `openai` directly from PyPI or the upstream repository above.

## Lab Architecture

`Team(name="NetOpsConfigAuditTeam", delegate_to_all_members=True, store_member_responses=True)` fans out each synthetic Cisco IOS edge router configuration to three specialist `Agent` members and synthesizes a unified leader report:

1. **BGPAuditor** — instructed to audit `router bgp` peer authentication (TCP-AO / MD5) and `maximum-prefix` limits.
2. **ACLAuditor** — instructed to audit `ip access-list extended EDGE-IN` for wildcard `permit ip any any` vs. scoped TCP/179 + explicit deny.
3. **MgmtHardeningAuditor** — instructed to audit `line vty` (SSHv2-only vs. Telnet) and `snmp-server` (SNMPv3 authPriv vs. SNMPv2c `public`).

## Setup & Reproduction

```bash
python3 -m venv ~/remake-agno-venv
~/remake-agno-venv/bin/pip install agno openai
~/remake-agno-venv/bin/python lab/run_scenarios.py
```

## Verified Evidence Summary

Raw output recorded in [`evidence/01-agno-teams-scenarios.json`](evidence/01-agno-teams-scenarios.json):

| Scenario | Elapsed | Members Executed | Observed Findings |
| --- | --- | --- | --- |
| Scenario 1 (Vulnerable IOS Config) | `29.27s` | `3 / 3` | Flagged `snmp-server community public`, overly permissive `EDGE-IN` (`permit ip any any`), and `transport input telnet` on VTY |
| Scenario 2 (Hardened IOS Config) | `34.74s` | `3 / 3` | Confirmed SNMPv3 authPriv, SSH-only VTY, scoped TCP/179 + `deny ip any any log`, and `maximum-prefix 50 80 restart 5` |

### Honest Local-8B Engineering Caveats (Observed)

1. **Role-scope drift without pre-slicing:** Under `delegate_to_all_members=True`, each member received the full router config and `llama3.1:8b` reviewed all sections generically instead of staying strictly inside its assigned stanza. Pre-slice configs in Python (or pass per-stanza tools) before delegating.
2. **Free-text verdict omission:** Without `output_schema` (Pydantic structured output), the Team Leader omitted the exact `OVERALL_VERDICT: PASS/FAIL` sentinel token in both runs (`verdict: "UNKNOWN"`).
3. **TCP-AO blind spot:** On Scenario 2, `llama3.1:8b` missed the newer IOS-XE `neighbor ... ao BGP_KEYCHAIN` syntax and still suggested adding MD5/BGP auth — proving why deterministic config parsers belong beside LLM review.
