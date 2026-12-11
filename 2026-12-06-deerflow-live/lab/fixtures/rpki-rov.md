# Reference Note: RPKI Route Origin Validation (ROV)

## Purpose
RPKI Route Origin Validation (ROV, RFC 6811 / RFC 9319) prevents accidental and malicious BGP **origin hijacks** by verifying that the origin AS in a BGP `UPDATE` is cryptographically authorized to announce the IP prefix.

## How It Works
1. **ROAs (Route Origin Authorizations):** Prefix holders sign ROA objects in the Resource Public Key Infrastructure (RPKI) stating which origin ASN may announce a prefix and the maximum prefix length (`maxLength`).
2. **Relying Party (Validator):** Local RPKI validators fetch and cryptographically verify ROAs, producing a table of Validated ROA Payloads (VRPs).
3. **RTR Protocol (RFC 8210):** Border routers pull VRPs from local validators over the RPKI-to-Router (RTR) protocol and evaluate incoming eBGP routes.

## Validation States
Every incoming route is assigned one of three states:
- **Valid:** At least one VRP covers the prefix, matches the origin ASN, and satisfies `prefix_length <= maxLength`.
- **Invalid:** At least one VRP covers the prefix, but either the origin ASN does not match or the announced prefix is more specific than `maxLength`.
- **NotFound:** No VRP covers the prefix (no ROA published).

## Operational Best Practices
- **Drop Invalid:** Enforce inbound policy on all eBGP sessions to reject/drop `Invalid` routes. Monitor-only mode is only for initial rollout verification.
- **Accept NotFound Normally:** Treat `NotFound` routes according to normal routing policy; dropping `NotFound` breaks reachability for networks without ROAs.
- **Avoid Loose `maxLength`:** Per RFC 9319, set `maxLength` equal to the actual announced prefix length (for example, `/24` for a `/24`) to prevent forged-origin sub-prefix hijacks.
- **Redundant Validators:** Run at least two independent local RPKI validators so a single validator outage does not leave border routers without fresh VRP updates.

## Limitations
- ROV validates only the **origin AS** (the rightmost AS in `AS_PATH`). It does not validate intermediate transit hops or prevent route leaks.
