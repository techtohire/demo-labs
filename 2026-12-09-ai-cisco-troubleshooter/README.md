# Autonomous AI Cisco Network Troubleshooter (2026-12-09-ai-cisco-troubleshooter)

Hands-on closed-loop NetOps AI lab combining a **live 4-node GNS3 Cisco router and switch campus**, **[Opsmill Infrahub](https://github.com/opsmill/infrahub) (`1.12.5`)** as the approved Network Source of Truth, strictly **read-only Netmiko Cisco IOS inspection tools with code-enforced command guardrails**, an explicit **operator approval gate with rollback plans**, and **`qwen2.5-coder:14b`** hosted on a Google Colab NVIDIA L4 GPU via a local loopback timing proxy (`127.0.0.1:11435`).

> **Lab-Only Notice:** Every Cisco router, switch, bridge, Infrahub container, and fault injector runs strictly locally inside an isolated Ubuntu 24.04 lab VM using RFC 5737 documentation IP blocks (`192.0.2.0/24` management, `198.51.100.0/30` transit, `203.0.113.0/24` BGP loopbacks). No licensed Cisco images are included in this repository.

## Upstream Projects

- Infrahub: https://github.com/opsmill/infrahub
- GNS3: https://github.com/GNS3/gns3-server
- Netmiko: https://github.com/ktbyers/netmiko
- Ollama: https://github.com/ollama/ollama

## Architecture

1. **Live 4-Node GNS3 Cisco Campus (`infrahub-cisco-campus`):** `core-rtr-01` (`192.0.2.11`, AS 65100), `core-rtr-02` (`192.0.2.12`, AS 65200), `dist-sw-01` (`192.0.2.21`), `access-sw-01` (`192.0.2.22`).
2. **Infrahub 1.12.5 (`http://127.0.0.1:8000`):** GraphQL Source of Truth for approved VLANs (`100 CORP_DATA`, `200 VOICE_LAB`, `300 NETOPS_MGMT`), interfaces, and eBGP sessions.
3. **Read-Only Tool Layer (`lab/scripts/cisco_mcp_tools.py`):** Exposes `list_managed_devices`, `get_infrahub_intent`, and `run_cisco_show_command` (strictly allowlisting `show`/`ping` and refusing `configure`, `reload`, `erase`, `delete`, `write`, `shutdown`).
4. **LLM Backend (`qwen2.5-coder:14b` on Google Colab NVIDIA L4 GPU):** Reached via `lab/scripts/colab_proxy.py` on `127.0.0.1:11435/v1` (off-screen tunnel URL & bearer token in `~/.config/colab-llm/.env`; defaults to local Ollama `127.0.0.1:11434` if no env file is present).

## Quick Start

```bash
# 1. Start the local loopback LLM proxy (127.0.0.1:11435)
OUT_DIR="$PWD/out" python lab/scripts/colab_proxy.py > out/proxy.log 2>&1 &

# 2. Verify read-only guardrails refuse reload and configure terminal
python lab/scripts/cisco_mcp_tools.py

# 3. Fault 1 — eBGP remote-as mismatch (65299 vs 65200)
python lab/scripts/fault_injector.py bgp
python lab/scripts/ai_netops_agent.py \
  --incident "eBGP peering between core-rtr-01 and core-rtr-02 just dropped..." \
  --verify-delay 14

# 4. Fault 2 — 802.1Q trunk VLAN pruning on dist-sw-01 Gi0/3
python lab/scripts/fault_injector.py trunk
python lab/scripts/ai_netops_agent.py \
  --incident "Users on access-sw-01 in VLAN 200 and VLAN 300 lost connectivity..." \
  --verify-delay 4

# 5. Fault 3 — Rogue inbound ACL (ROGUE_BLOCK) blocking Loopback0 ping
python lab/scripts/fault_injector.py acl
python lab/scripts/ai_netops_agent.py \
  --incident "Ping from core-rtr-01 Loopback0 to core-rtr-02 Loopback0 (203.0.113.2) returns 0%..." \
  --verify-delay 4
```

## Observed Live Results

| Scenario | AI Triage Time | Observed Live Recovery |
|---|---|---|
| Guardrail Refusal (`reload`, `configure terminal`) | Immediate | `blocked_by_guardrail: true` before SSH opened |
| Fault 1: eBGP ASN Mismatch (`65299` vs `65200`) | `21.2s` | `198.51.100.2` AS `65200` returned to **Established**; `core-rtr-02` learned `203.0.113.1/32` & `203.0.113.10/32` |
| Fault 2: 802.1Q Trunk Pruning (`Gi0/3` only VLAN 100) | `16.5s` | `switchport trunk allowed vlan add 200,300` restored `100,200,300` on `dist-sw-01` |
| Fault 3: Rogue ACL (`ROGUE_BLOCK` on `core-rtr-02 Gi0/1`) | `17.6s` | `no ip access-group ROGUE_BLOCK in` restored `ping 203.0.113.2 source Loopback0` from **0/3 (0%) → 3/3 (100%)** |
| **Colab L4 GPU Totals (`evidence/model_timings.jsonl`)** | **12 LLM calls** | **58.6s total GPU time** (min `2.31s`, median `2.51s`, max `10.91s`), 4/4 Cisco devices `CLEAN` (0 drift) |

## Files Included

- `lab/scripts/cisco_mcp_tools.py` — read-only Cisco IOS + Infrahub GraphQL tools with command allowlist guardrails & `%` IOS warning check
- `lab/scripts/ai_netops_agent.py` — structured multi-step tool-calling AI troubleshooter with operator approval gate & rollback display
- `lab/scripts/fault_injector.py` — live Cisco BGP, trunk, and ACL fault injectors
- `lab/scripts/colab_proxy.py` — local loopback LLM timing proxy (`127.0.0.1:11435`)
- `evidence/model_timings.jsonl` — per-call GPU latencies and token counts from the live recorded run
