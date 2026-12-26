# PydanticAI 2.54.0 Type-Safe AI BGP Intent Agent & Guardrail Gate in GNS3

- **Featured Open-Source Project:** [`pydantic/pydantic-ai`](https://github.com/pydantic/pydantic-ai) (**21,952★**, `2.54.0`, Python type-safe AI agent framework with schema validation & automated `ModelRetry` self-correction)
- **Category:** AI Network Automation
- **YouTube Channel Validation:** Verified 0 prior videos on `https://www.youtube.com/@networktechnician1141`
- **GNS3 Project:** `ag-demo-pydantic-ai-typed-bgp-intent-agent`

## Overview & Learning Objectives
Connecting an LLM directly to production BGP routers without deterministic schema guardrails risks catastrophic `0.0.0.0/0` default-route hijacks or supernet leaks. In this 4-node, 3-zone air-gapped GNS3 lab, you will:

1. Isolate `Core-FRR-Router` (`172.16.90.10:8080`, running real FRR `bgpd` in `AS 65101`) behind `Mgmt-FRR-FW` (`iptables-nft` default-drop `FORWARD`) so `Corp-Untrusted` (`10.90.30.10`) is dropped cold and unauthenticated API calls return `HTTP 401`.
2. Build a **type-safe `pydantic-ai 2.54.0` Network Automation Agent** (`BGPChangeIntent`) equipped with an `@agent.tool` that queries live FRR BGP RIB state and an `@agent.output_validator` that intercepts hallucinated `0.0.0.0/0` hijacks via `ModelRetry`, forcing deterministic self-correction to approved `198.51.100.0/24`.
3. Enforce **server-side defense-in-depth** on `Core-FRR-Router` (`HTTP 403 REJECTED` on any direct `0.0.0.0/0` attempt), apply the validated `198.51.100.0/24` prefix live into FRR `bgpd`, verify the live BGP RIB and immutable change ledger, and inspect routed agent API traffic in `captures/pydantic-ai-bgp.pcap`.

## Topology
![PydanticAI Typed BGP Intent Agent Topology](gns3/topology.png)

## Replication Paths
### Option A: Import Portable GNS3 Project
Import [`gns3/pydantic-ai-typed-bgp-intent-agent.gns3project`](gns3/pydantic-ai-typed-bgp-intent-agent.gns3project) in GNS3, start nodes, and run `python3 scripts/setup_lab.py`.

### Option B: Build from Scratch via REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Cleanup
Stop all nodes and close `ag-demo-pydantic-ai-typed-bgp-intent-agent` in GNS3 when finished.
