# AS 65100 Network Profile and Peering Inventory (Fictional)

## Organization Overview
- **ASN:** AS 65100 (ExampleNet Regional, fictional lab network)
- **Originated Prefix:** `192.0.2.0/24` (core infrastructure and edge services)
- **Customer Prefix:** `203.0.113.0/24` (originated by downstream customer AS 65200)

## Edge Routers and Validators
| Hostname | Role | Loopback (RFC 5737) | Notes |
| --- | --- | --- | --- |
| `edge-r1.as65100.example` | Primary eBGP border router | `192.0.2.1/32` | Connects to Transit A, IXP, and Customer |
| `edge-r2.as65100.example` | Secondary eBGP border router | `192.0.2.2/32` | Connects to Transit B and Bilateral Peer |
| `rpki-val1.as65100.example` | Primary RPKI Relying Party | `192.0.2.10/32` | RTR service on TCP port 3323 |
| `rpki-val2.as65100.example` | Secondary RPKI Relying Party | `192.0.2.11/32` | RTR service on TCP port 3323 |

## eBGP Peering Inventory
| Neighbor Hostname | Peer ASN | Local Router | Peering Link (RFC 5737) | Expected RFC 9234 Local Role |
| --- | --- | --- | --- | --- |
| `transit-a.example` | AS 65101 | `edge-r1.as65100.example` | `198.51.100.0/30` | Customer (peer is Provider) |
| `transit-b.example` | AS 65102 | `edge-r2.as65100.example` | `198.51.100.4/30` | Customer (peer is Provider) |
| `rs1.ixp.example` | AS 65150 | `edge-r1.as65100.example` | `198.51.100.64/26` | RS-Client (peer is RS) |
| `peer1.as65160.example` | AS 65160 | `edge-r2.as65100.example` | `198.51.100.8/30` | Peer (peer is Peer) |
| `cust-gw1.as65200.example` | AS 65200 | `edge-r1.as65100.example` | `198.51.100.12/30` | Provider (peer is Customer) |

## Current Deployment Status (Provisional)
- **RPKI ROV:** Deployed in **monitor-only mode** on `edge-r1.as65100.example` and `edge-r2.as65100.example`. Both routers receive Validated ROA Payloads (VRPs) from `rpki-val1.as65100.example` and `rpki-val2.as65100.example` over RTR TCP port 3323 and log `Invalid` announcements, but do **not** drop `Invalid` routes yet.
- **ROA Coverage:** A ROA exists for `192.0.2.0/24` (origin AS 65100, maxLength `/24`). Customer AS 65200 has not yet published a ROA for `203.0.113.0/24`.
- **BGPsec:** Not deployed on any border router.
- **RFC 9234 (BGP Roles / OTC):** Supported by border router OS, but not yet enabled on any eBGP session.
