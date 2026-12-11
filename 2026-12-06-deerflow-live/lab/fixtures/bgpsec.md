# Reference Note: BGPsec (RFC 8205)

## Purpose
BGPsec (RFC 8205) extends RPKI from origin validation to **cryptographic path validation**. It protects against forged-origin and `AS_PATH`-manipulation attacks where an attacker prepends a valid origin AS to a hijacked announcement.

## How It Works
- Each BGPsec-capable router holds an RPKI **Router Certificate** tied to its ASN.
- Before advertising a prefix to an eBGP neighbor, the router digitally signs the prefix, its own ASN, the target peer's ASN, and all prior signatures in a `BGPsec_Path` attribute (replacing the standard `AS_PATH` on BGPsec sessions).
- Receiving routers verify the chain of signatures back to the origin AS using public keys distributed via RPKI.

## Practical Deployment Limits
Despite strong cryptographic guarantees, BGPsec has minimal real-world internet deployment because of major operational constraints:
1. **All-or-Nothing Path Requirement:** If even one AS along the path does not support BGPsec, the router must fall back to unsigned standard BGP. Partial deployment yields almost no end-to-end path security.
2. **Control-Plane CPU and Memory Overhead:** Signing and verifying ECDSA signatures on every BGP `UPDATE` increases convergence time and RIB memory usage, especially during full-table churn.
3. **No Route-Leak Protection:** BGPsec proves that each AS in the path genuinely forwarded the route, but it does not encode business relationships (provider, customer, peer), so a valid BGPsec path can still be a route leak.
4. **Operational Complexity:** Router certificate lifecycle management, key rollovers, and hardware/OS support gaps across vendors raise deployment risk.

## Recommendation for Regional Networks
- Prioritize **RPKI ROV (drop Invalid)** and **RFC 9234 (BGP Roles / OTC)** first; both deliver immediate value with partial deployment.
- Track vendor BGPsec support as a long-term roadmap item rather than a near-term deployment requirement.
