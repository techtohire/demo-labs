# Network-Engineering Decision Brief: OSPF vs. IS-IS for Northbridge Campus Network

## Introduction

The Northbridge Campus Network is undergoing a critical phase of expansion and modernization, requiring a strategic decision on the Interior Gateway Protocol (IGP) to be deployed. This brief compares OSPF and IS-IS based on the local Northbridge Campus Network documents, focusing on operational, licensing, and architectural considerations. The goal is to recommend the most suitable IGP for the network's long-term stability and scalability.

## Operational and Architectural Considerations

### OSPF: Dual-Stack and Scalability

OSPFv2 and OSPFv3 are included in the Base License across all 42 core, border, and distribution routers, with no incremental licensing cost ([hardware-and-licensing.txt](hardware-and-licensing.txt)). The Northbridge Campus Network's current footprint includes 18 buildings, with a planned expansion to 40 buildings, increasing the number of distribution routers from 36 to 80 ([ops-and-sla-requirements.txt](ops-and-sla-requirements.txt)). OSPF is well-suited for this scale, as modern control planes can handle 40–100 routers in a single area ([ospf-assessment.txt](ospf-assessment.txt)).

The Northbridge Campus Network design proposes a single backbone area (`Area 0.0.0.0`) for the core routers and optional stub or totally stubby areas for each district. This design minimizes SPF calculation scope while maintaining a contiguous core ([ospf-assessment.txt](ospf-assessment.txt)).

### IS-IS: Licensing and Hardware Constraints

IS-IS is available as an Advanced License feature on certain hardware, but its deployment is constrained by hardware and licensing costs. Enabling IS-IS on the 24 `DistroStack D3600` units requires an upgrade to the Advanced Routing Tier at **$1,800 per switch**, totaling **$43,200** ([hardware-and-licensing.txt](hardware-and-licensing.txt)). Additionally, the 12 legacy `DistroStack D2400` units do not support IS-IS and will reach end-of-support in Year 3, necessitating replacement at a cost of **$114,000 per unit** ([hardware-and-licensing.txt](hardware-and-licensing.txt)).

## Licensing and Cost Implications

| IGP       | Base License | Advanced License | Cost Implications |
|----------|--------------|------------------|-------------------|
| OSPF     | Included     | Not Required     | No incremental cost |
| IS-IS    | Not Included | Required         | $1,800 per switch ($43,200 total) |

The cost of deploying IS-IS is significantly higher than OSPF, especially considering the need to replace legacy hardware and upgrade licenses. The Northbridge Campus Network's budget constraints and the availability of OSPF in the Base License make it a more cost-effective option ([hardware-and-licensing.txt](hardware-and-licensing.txt)).

## Automation and Telemetry Constraints

Both OSPF and IS-IS must support automated configuration templating and deterministic telemetry for IPv4 and IPv6. However, OSPF is more widely supported and has a larger ecosystem of tools and scripts, which aligns with the Northbridge Campus Network's automation and telemetry requirements ([ops-and-sla-requirements.txt](ops-and-sla-requirements.txt)).

## Recommendation

Given the operational scalability, licensing cost, and automation compatibility, OSPF is the recommended IGP for the Northbridge Campus Network. IS-IS, while a viable option, incurs significant licensing and hardware replacement costs, which may not be feasible within the current budget and timeline.

## References

- campus-topology.txt
- hardware-and-licensing.txt
- ops-and-sla-requirements.txt
- ospf-assessment.txt
- isis-assessment.txt
