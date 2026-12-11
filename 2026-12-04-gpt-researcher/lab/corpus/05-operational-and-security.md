# Operational and Security Considerations (SYNTHETIC lab note)

SYNTHETIC (self-written for the lab):

Operational familiarity:
The NOC already runs OSPF day to day. Choosing OSPF minimizes retraining and leverages
existing runbooks, monitoring templates, and troubleshooting skill. Choosing IS-IS
introduces a learning curve (NET addressing, levels, CLNS concepts) and a period of
lower operator confidence.

Multivendor interoperability:
Both OSPF and IS-IS are mature IETF standards and interoperate across the two core
switch vendors in scope. No protocol-level blocker for either.

Security:
Both support cryptographic neighbor authentication (e.g. HMAC-based). Either can meet
requirement R7. Authentication should be enabled on all core adjacencies regardless of
the protocol chosen.

Extensibility / future-proofing:
IS-IS's TLV model makes it the more future-proof choice for carrying new information
(such as segment routing) without a protocol change. OSPF has extensions too, but they
are generally bolted on rather than native to the encoding.
