# IS-IS Overview (SYNTHETIC summary + public RFC 1195 excerpt)

SYNTHETIC SUMMARY (self-written for the lab):
IS-IS (Intermediate System to Intermediate System) is a link-state IGP that runs
directly over the data-link layer (OSI CLNS), not over IP. It uses a two-level
hierarchy (Level 1 intra-area, Level 2 inter-area/backbone). Because routing
information is carried in TLVs (type-length-value structures), IS-IS is highly
extensible: new capabilities (IPv6 reachability, multi-topology, segment routing)
are added as new TLVs without changing the base protocol. A single IS-IS process
can carry IPv4 and IPv6 together (multi-topology), avoiding a second protocol
instance. IS-IS is the IGP of choice in many very large service-provider cores
because of its flat-area scalability and extensibility. Neighbor authentication is
supported. It is less common in enterprise campuses, so operational familiarity in
enterprise NOCs is often lower than OSPF.

PUBLIC-DOMAIN EXCERPT (RFC 1195, "Use of OSI IS-IS for Routing in TCP/IP and Dual
Environments", R. Callon, 1990 - public standard):
"This document describes an integrated routing protocol, based on the OSI
Intra-Domain IS-IS Routing Protocol, which may be used as an interior gateway
protocol (IGP) to support TCP/IP as well as OSI. This allows a single routing
protocol to be used to support pure IP environments, pure OSI environments, and
dual environments."
