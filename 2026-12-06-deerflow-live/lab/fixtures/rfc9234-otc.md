# Reference Note: RFC 9234 BGP Roles and OTC Attribute

## Purpose
RFC 9234 provides lightweight, protocol-native **route leak prevention and detection** without requiring PKI or cryptographic signing. It stops accidental propagation of routes learned from a provider or peer to another provider or peer (violating valley-free routing).

## BGP Roles (Negotiated in BGP OPEN)
Both peers configure their local business role on the eBGP session and exchange it via the BGP Role Capability in the `OPEN` message:
- **Provider** <-> **Customer**
- **Peer** <-> **Peer**
- **RS** (Route Server) <-> **RS-Client**

If the configured roles on the two sides of a session do not match one of these valid pairs, the BGP session fails to establish with a Role Mismatch notification, catching misconfigurations before routes are exchanged.

## Only To Customer (OTC) Attribute (Path Attribute Type 35)
OTC is an optional, transitive BGP path attribute carrying a 4-byte ASN. Once set, it marks a route as eligible **only** for export to Customers.

### Ingress Rules (Receiving a Route)
- If received from a **Customer** or **RS-Client** with the **OTC attribute present**, the route is a **route leak** and MUST be discarded.
- If received from a **Peer** with the **OTC attribute present** and its value does not match the Peer's ASN, the route is a **route leak** and MUST be discarded.
- If received from a **Provider**, **Peer**, or **RS** without OTC set, the receiver adds the remote peer's ASN in the OTC attribute.

### Egress Rules (Advertising a Route)
- When advertising to a **Customer**, **Peer**, or **RS-Client**, if OTC is not set, the sender sets OTC to its own ASN.
- A route that already has the **OTC attribute set** MUST NOT be advertised to a **Provider**, **Peer**, or **RS**.

## Operational Benefits
- **Incremental Deployment Value:** Even if only one side enforces roles/OTC or only a subset of peers adopt it, transitive OTC propagation helps downstream networks detect and drop leaked routes.
- **Complements RPKI ROV:** ROV blocks origin hijacks; RFC 9234 blocks route leaks. Together they address the two most common real-world BGP routing incidents with low router overhead.
