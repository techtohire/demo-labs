Here is the concise BGP security brief for fictional AS 65100, organized into four sections as requested:

# BGP Security Brief for AS 65100

## 1) Current Provisional Status
- **Edge Routers:** `edge-r1.as65100.example` and `edge-r2.as65100.example` are configured with RTR service on TCP port 3323, receiving Validated ROA Payloads (VRPs) from `rpki-val1.as65100.example` and `rpki-val2.as65100.example`.
- **RPKI ROV Mode:** Monitor-only mode is active on both routers, which log `Invalid` announcements but do not drop `Invalid` routes yet.
- **BGPsec:** Not deployed on any border router.
- **RFC 9234 OTC Support:** Supported by border router OS, but not yet enabled on any eBGP session.

## 2) RPKI ROV
- **ROA Coverage:** A ROA exists for `192.0.2.0/24` (origin AS 65100, maxLength `/24`). Customer AS 65200 has not yet published a ROA for `203.0.113.0/24`.
- **Validation States:**
  - **Valid:** At least one VRP covers the prefix, matches the origin ASN, and satisfies `prefix_length <= maxLength`.
  - **Invalid:** At least one VRP covers the prefix, but either the origin ASN does not match or the announced prefix is more specific than `maxLength`.
  - **NotFound:** No VRP covers the prefix (no ROA published).
- **Operational Best Practices:**
  - **Drop Invalid:** Enforce inbound policy on all eBGP sessions to reject/drop `Invalid` routes. Monitor-only mode is only for initial rollout verification.
  - **Accept NotFound Normally:** Treat `NotFound` routes according to normal routing policy; dropping `NotFound` breaks reachability for networks without ROAs.
  - **Avoid Loose `maxLength`:** Set `maxLength` equal to the actual announced prefix length to prevent forged-origin sub-prefix hijacks.
  - **Redundant Validators:** Run at least two independent local RPKI validators so a single validator outage does not leave border routers without fresh VRP updates.

## 3) BGPsec
- **Purpose:** BGPsec extends RPKI from origin validation to cryptographic path validation, protecting against forged-origin and `AS_PATH`-manipulation attacks.
- **Deployment Limits:**
  - **All-or-Nothing Path Requirement:** If even one AS along the path does not support BGPsec, the router must fall back to unsigned standard BGP.
  - **Control-Plane CPU and Memory Overhead:** Signing and verifying ECDSA signatures on every BGP `UPDATE` increases convergence time and RIB memory usage.
  - **No Route-Leak Protection:** BGPsec proves that each AS in the path genuinely forwarded the route, but it does not encode business relationships, so a valid BGPsec path can still be a route leak.
  - **Operational Complexity:** Router certificate lifecycle management, key rollovers, and hardware/OS support gaps across vendors raise deployment risk.

## 4) RFC 9234 OTC
- **BGP Roles:** Both peers configure their local business role on the eBGP session and exchange it via the BGP Role Capability in the `OPEN` message:
  - **Provider** <-> **Customer**
  - **Peer** <-> **Peer**
  - **RS** (Route Server) <-> **RS-Client**
- **Only To Customer (OTC) Attribute:**
  - If received from a **Customer** or **RS-Client** with the **OTC attribute present**, the route is a **route leak** and MUST be discarded.
  - If received from a **Peer** with the **OTC attribute present** and its value does not match the Peer's ASN, the route is a **route leak** and MUST be discarded.
  - If received from a **Provider**, **Peer**, or **RS** without OTC set, the receiver adds the remote peer's ASN in the OTC attribute.
- **Operational Benefits:**
  - **Incremental Deployment Value:** Even if only one side enforces roles/OTC or only a subset of peers adopt it, transitive OTC propagation helps downstream networks detect and drop leaked routes.
  - **Complements RPKI ROV:** ROV blocks origin hijacks; RFC 9234 blocks route leaks. Together they address the two most common real-world BGP routing incidents with low router overhead.

[citation:AS 65100 Profile](/mnt/netops-notes/as65100-profile.md)  
[citation:RPKI ROV](/mnt/netops-notes/rpki-rov.md)  
[citation:BGPsec](/mnt/netops-notes/bgpsec.md)  
[citation:RFC 9234 OTC](/mnt/netops-notes/rfc9234-otc.md)
