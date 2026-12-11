# Convergence and Scalability Notes (SYNTHETIC lab note)

SYNTHETIC (self-written for the lab):

Convergence:
Both OSPF and IS-IS are link-state protocols and both support modern fast-convergence
tuning (fast hellos / BFD for sub-second failure detection, SPF throttling, LSP/LSA
pacing, incremental SPF). In practice, with BFD and tuned timers, both can achieve
sub-second reconvergence on a core link failure. Neither has a decisive convergence
advantage for a campus of this size; design and BFD matter more than protocol choice.

Scalability:
IS-IS tends to scale better in large, flat topologies: operators routinely run very
large single-level-2 domains, and the TLV design keeps the protocol lean. OSPF scales
well too, but large deployments usually require careful area design around area 0, and
re-homing areas as the network grows can be disruptive. For a target of ~300 routers,
both are feasible; IS-IS offers more headroom before a hierarchy redesign is forced.

IPv6 / dual-stack:
IS-IS carries IPv4 and IPv6 in one process via multi-topology (RFC 5308 adds IPv6
reachability TLVs). OSPF requires OSPFv3 for IPv6 (RFC 5340), effectively a second
protocol to operate and monitor alongside OSPFv2. For a dual-stack core, IS-IS reduces
operational duplication.
