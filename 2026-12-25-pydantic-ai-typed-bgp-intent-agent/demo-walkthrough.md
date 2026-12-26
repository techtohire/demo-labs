# Demo Walkthrough — PydanticAI 2.54.0 Typed BGP Intent Agent & Guardrails

## Intro CTA (Recording Cue — Opening)
- Welcome viewers to this hands-on GNS3 AI Network Automation masterclass featuring `pydantic/pydantic-ai 2.54.0`.
- Remind viewers at the opening to check out Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Section 1: 3-Zone Guardrailed AI Control-Plane Topology
- Show `gns3/topology.png`: `AI-Agent-Controller` (`10.90.10.10`), `Mgmt-FRR-FW`, `Core-FRR-Router` (`172.16.90.10:8080`, FRR `AS 65101`), and blocked `Corp-Untrusted` (`10.90.30.10`).

## Section 2: PydanticAI Agent, @output_validator & Defense-in-Depth FRR API
- Walk through `configs/mgmt-firewall.sh`, `configs/bgp_intent_agent.py` (`BGPChangeIntent`, `@agent.tool`, `@agent.output_validator`, `ModelRetry`), and `configs/frr_bgp_api.py`.

## Section 3: Live 6/6 Verification & Hallucination Self-Correction Proof
- Run `python3 scripts/build_gns3_lab.py && python3 scripts/setup_lab.py && python3 scripts/verify.py`.
- Highlight T1 (Corp dropped + 401), T2 (server guardrail blocks direct `0.0.0.0/0` 403), T3 (PydanticAI `ModelRetry` catches hallucinated `0.0.0.0/0` and self-corrects to `198.51.100.0/24`), T4 (live FRR BGP RIB contains `198.51.100.0/24` only), T5 (0-forgery ledger), and T6 (`eth1` wire PCAP).

## Outro CTA (Recording Cue — Closing)
- Summarize production AI NetOps design: NEVER give an LLM raw SSH root without typed Pydantic schemas, deterministic CIDR/ASN validators, server-side guardrails, and OOB management firewalls.
- Remind viewers to explore Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
