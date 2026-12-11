# Network-Engineering Decision Brief: OSPF vs. IS-IS for the Northbridge Campus Network

## Introduction

The Northbridge Campus Network is undergoing a critical phase of expansion and modernization, requiring a robust and scalable Interior Gateway Protocol (IGP) to support its growing infrastructure. The decision between OSPF (Open Shortest Path First) and IS-IS (Intermediate System to Intermediate System) is pivotal for ensuring operational efficiency, cost-effectiveness, and future scalability. This brief evaluates the two protocols based on the Northbridge Campus Network's architectural, operational, and financial requirements, drawing on the provided local documents.

## Technical Considerations

### OSPF: Dual-Stack and Scalability

OSPF is a link-state protocol that supports both IPv4 and IPv6, making it a natural fit for the Northbridge Campus Network's dual-stack requirements. According to the **ospf-assessment.txt** document, OSPFv2 and OSPFv3 are included in the Base License across all 42 core, border, and distribution routers, with no incremental licensing cost ([ospf-assessment.txt](#ospf-assessment.txt)). This is a significant advantage, as it simplifies the licensing model and reduces initial costs.

The **campus-topology.txt** document outlines the current network footprint, which includes 18 buildings and is set to expand to 40 buildings by Year 3. OSPF's ability to support a single backbone area (`Area 0.0.0.0`) with optional stub areas for scalability aligns well with the network's expansion plans ([campus-topology.txt](#campus-topology.txt)). However, the **hardware-and-licensing.txt** document notes that the 12 legacy `DistroStack D2400` units do not support IS-IS and lack RFC 5838 OSPFv3 Address Families, which may necessitate dual-stack OSPF processes until their Year-3 refresh ([hardware-and-licensing.txt](#hardware-and-licensing.txt)).

### IS-IS: Scalability and Licensing

IS-IS is another link-state protocol that offers similar scalability and performance characteristics as OSPF. However, the **hardware-and-licensing.txt** document highlights that enabling IS-IS on the 24 `DistroStack D3600` units requires upgrading from the Base Routing license to the Advanced Routing Tier at **$1,800 per switch** ([hardware-and-licensing.txt](#hardware-and-licensing.txt)). This represents a significant financial investment, especially considering the potential need for additional licenses for the 12 `DistroStack D2400` units if IS-IS is to be supported.

## Operational and Financial Analysis

### Licensing Costs

The **hardware-and-licensing.txt** document clearly states that OSPFv2 and standard OSPFv3 are included in the Base License, with no incremental cost ([hardware-and-licensing.txt](#hardware-and-licensing.txt)). In contrast, IS-IS requires an Advanced Routing Tier license, which adds to the operational expenditure. For the 24 `DistroStack D3600` units, this would cost **$43,200** in total, while the 12 `DistroStack D2400` units would require **$114,000** in hardware and **$21,600** in licenses if IS-IS is selected ([hardware-and-licensing.txt](#hardware-and-licensing.txt)).

### Automation and Telemetry

The **ops-and-sla-requirements.txt** document emphasizes the need for an IGP that supports automated configuration templating and deterministic neighbor-state telemetry for both IPv4 and IPv6 ([ops-and-sla-requirements.txt](#ops-and-sla-requirements.txt)). OSPF's widespread adoption and extensive tooling make it a more viable option for automation and telemetry, which is crucial for the Northbridge Campus Network's operations.

## Recommendation

Given the Northbridge Campus Network's dual-stack requirements, the existing hardware support for OSPF, and the significant financial implications of adopting IS-IS, **OSPF is the recommended IGP**. OSPF's inclusion in the Base License, its support for dual-stack operation, and its scalability make it the optimal choice for the current and future network architecture.

## References

- campus-topology.txt
- hardware-and-licensing.txt
- ops-and-sla-requirements.txt
- ospf-assessment.txt

- fake-bgp-study.txt
- https://example.com/ospf-guide
