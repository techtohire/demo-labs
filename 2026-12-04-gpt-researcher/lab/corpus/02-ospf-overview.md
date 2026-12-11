# OSPF Overview (SYNTHETIC summary + public RFC 2328 excerpt)

SYNTHETIC SUMMARY (self-written for the lab):
OSPF (Open Shortest Path First) is a link-state IGP that runs directly over IP
(protocol number 89). It organizes the network into areas connected through a
backbone area 0; all inter-area traffic transits the backbone. Routers within an
area share a synchronized link-state database and run the Dijkstra SPF algorithm.
OSPFv2 carries IPv4; IPv6 requires OSPFv3 (a separate protocol instance / address
family). OSPF is very widely deployed in enterprise campuses and is the protocol
most enterprise NOC staff already know. Neighbor authentication is supported.
Area design is comparatively rigid: growth is managed by adding areas, and the
area-0 backbone must remain contiguous.

PUBLIC-DOMAIN EXCERPT (RFC 2328, "OSPF Version 2", J. Moy, 1998 - public standard):
"OSPF is a link-state routing protocol. It is designed to be run internal to a
single Autonomous System. Each OSPF router maintains an identical database
describing the Autonomous System's topology. From this database, a routing table
is calculated by constructing a shortest-path tree."
