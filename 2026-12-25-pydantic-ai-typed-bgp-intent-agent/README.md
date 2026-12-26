# PydanticAI 2.54.0 Typed BGP Intent Agent with ModelRetry & Multi-Layer FRR Guardrails

Watch the demo: https://www.youtube.com/watch?v=eMaDwbTavBs

## Overview

GNS3 Live Masterclass #88 — PydanticAI Typed BGP Agent

Hands-on GNS3 live lab walkthrough covering AI Network Automation with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/pydantic/pydantic-ai

Connecting an LLM directly to production BGP routers without deterministic schema guardrails risks catastrophic default-route hijacks or supernet leaks. In this 4-node, 3-zone air-gapped GNS3 lab, a type-safe PydanticAI 2.54.0 agent with ModelRetry self-correction is blocked from applying a hallucinated 0.0.0.0/0 hijack, server-side guardrails on the FRR router reject the forgery with HTTP 403, and only the approved 198.51.100.0/24 prefix is applied live into FRR bgpd — verified in the live BGP RIB, the change ledger, and wire packet captures.

## Contents

- `README.md`
- `demo-walkthrough.md`
- `pydantic-ai-typed-bgp-intent-agent-chapters.txt`
- `pydantic-ai-typed-bgp-intent-agent-youtube-description.txt`
- `scripts/build_gns3_lab.py`
- `scripts/setup_lab.py`
- `scripts/verify.py`
- `configs/bgp_intent_agent.py`
- `configs/frr_bgp_api.py`
- `configs/mgmt-firewall.sh`
- `gns3/pydantic-ai-typed-bgp-intent-agent.gns3`
- `gns3/pydantic-ai-typed-bgp-intent-agent.gns3project`
- `gns3/topology.json`
- `gns3/topology.png`

These files accompany the video on the Network Technician channel.
