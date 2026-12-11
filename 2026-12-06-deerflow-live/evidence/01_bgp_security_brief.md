# BGP Security Brief for AS 65100

## 1) Current Provisional Status
AS 65100 has deployed RPKI ROV in **monitor-only mode** on `edge-r1.as65100.example` and `edge-r2.as65100.example`, receiving Validated ROA Payloads (VRPs) from `rpki-val1.as65100.example` and `rpki-val2.as65100.example` over RTR TCP port 3323. These routers log `Invalid` announcements but do **not** drop `Invalid` routes yet. BGPsec is not deployed on any border router. RFC 9234 (BGP Roles / OTC) is supported by border router OS but not yet enabled on any eBGP session [citation:as65100-profile.md].

## 2) RPKI ROV
AS 65100 has a ROA for `192.0.2.0/24` (origin AS 65100, maxLength `/24`). Customer AS 65200 has not yet published a ROA for `203.0.113.0/24`. The routers are configured to log `Invalid` routes but do not drop them yet. This setup allows for initial validation without enforcing strict policy, which is typical during deployment [citation:rpki-rov.md].

## 3) BGPsec
BGPsec is not deployed on any border router in AS 65100. The practical deployment limits of BGPsec, such as the all-or-nothing path requirement and operational complexity, make it a long-term roadmap item rather than a near-term deployment requirement [citation:bgpsec.md].

## 4) RFC 9234 OTC
RFC 9234 (BGP Roles / OTC) is supported by the border router OS, but it is not yet enabled on any eBGP session. This means that while the infrastructure is in place, the actual enforcement of BGP Roles and OTC attributes is pending. Enabling this will help prevent route leaks by ensuring that routes are only propagated to appropriate peers [citation:rfc9234-otc.md].
