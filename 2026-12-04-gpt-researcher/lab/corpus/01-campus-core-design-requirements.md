# Campus Core IGP Selection - Design Requirements (SYNTHETIC lab note)

NOTE: This document is a self-written synthetic design note created for a lab demonstration.
It describes a fictional campus and contains no real organization, address, or proprietary data.

## Context
We are selecting the interior gateway protocol (IGP) for a new three-tier campus
core (two collapsed-core switches, ~40 distribution switches, dual-stack IPv4/IPv6).
The incumbent is a mix of static routes and one legacy OSPF area. We want a single,
modern, link-state IGP for the core.

## Requirements
- R1 Fast convergence: sub-second reconvergence on a core link failure is required.
- R2 Scalability: must scale cleanly to ~300 routers over the next five years without
     a painful area/level redesign.
- R3 Dual-stack: must carry both IPv4 and IPv6 with minimal operational duplication.
- R4 Multivendor: the core mixes two switch vendors; the IGP must interoperate.
- R5 Operational familiarity: the NOC already operates OSPF; retraining cost matters.
- R6 Extensibility: ability to carry future information (e.g. segment routing) without
     a forklift protocol change is a plus.
- R7 Security: neighbor authentication must be supported.

## Decision owners
Network architecture team. Final recommendation to be delivered as a cited brief.
