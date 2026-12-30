# Demo Walkthrough — LLDAP v0.6.4 Segmented Zero-Trust LDAPv3 & NetOps RBAC Lab

## Intro
- Welcome viewers to this hands-on Zero-Trust Identity & Network Operations RBAC lab powered by **LLDAP v0.6.4** (`lldap/lldap`, 6,744 stars on GitHub) running live inside GNS3.
- Before diving in, remind viewers to check out full networking and cloud security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Step 1: Architecture & Zone Segmentation
- Show `gns3/topology.png`. Highlight the three isolated subnets (`Workstation Zone`, `Firewall & NetOps Gateway Zone`, and `Identity Zone`).
- Explain why exposing LDAP (`:3890`) or identity admin APIs (`:17170`) directly to workstation subnets creates lateral movement and directory-enumeration risk.

## Step 2: Inspect Firewall Hairpin Policy & LLDAP Configuration
- Walk through `configs/edge_firewall_policy.sh` (`iptables -P FORWARD DROP`, explicit allow for client-to-gateway API and gateway-to-LLDAP directory queries, explicit drop on direct client-to-identity traffic).
- Walk through `configs/lldap_config.toml` (`ldap_base_dn = "dc=netops,dc=lab"`, SQLite persistence, LDAPv3 listener, and GraphQL admin API).

## Step 3: Live Firewall Bypass Test & GraphQL Provisioning
- Run `scripts/setup_lab.py` and `scripts/verify.py`.
- Highlight Check 1 proving direct client TCP connections to the identity server drop at the edge firewall.
- Highlight Check 2 showing GraphQL provisioning of `netops_admins` and `netops_readonly` groups plus fail-closed `401 Unauthorized` responses on missing or invalid credentials.

## Step 4: Live RFC 4511 LDAPv3 RBAC Enforcement
- Walk through `configs/netops_gateway.py` performing real ASN.1 BER LDAPv3 Simple Bind + group search on every request.
- Show Check 3: `readonly-auditor` reads BGP peer status (`200 OK`) but is blocked from resetting BGP sessions (`403 Forbidden`), while `netops-admin` executes the reset cleanly (`resets_executed=1`).

## Step 5: Instant Incident-Response Group Revocation & Wire PCAP Proof
- Show Check 4: executing `removeUserFromGroup` via LLDAP GraphQL instantly revokes admin privileges without restarting the gateway — the very next BGP reset call returns `403 Forbidden`.
- Show Check 5 & Check 6: `captures/gateway_audit.json` confirms `resets_executed=1` stayed immutable, and `captures/lldap_identity_zone.pcap` proves real LDAPv3 and GraphQL traffic with zero WAN leakage (`wan_pkts=0`).

## Outro
- Recap how lightweight Rust LDAP + strict L3 segmentation eliminates static shared passwords and stale privilege caches in network operations.
- Remind viewers to check out Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
