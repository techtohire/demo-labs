# Recording-Ready Demo Walkthrough: OAuth2-Proxy v7.15.6 Zero-Trust OIDC / JWT Gateway

## Intro & Viewer Resources
- **On screen:** Show `gns3/topology.png` and `https://github.com/oauth2-proxy/oauth2-proxy` (`15,530★`).
- **Narration cue:**
  > Welcome! Before we build this live Zero-Trust Identity-Aware Proxy lab in GNS3, check out our full networking, cloud, and security engineering courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional resources.
  > Today we are deploying **OAuth2-Proxy v7.15.6** in front of an internal admin application across a 3-zone routed GNS3 network — combining an `Edge-FRR` default-DROP Zero-Trust firewall with live RS256 OIDC JWKS cryptographic JWT validation and email-domain policy enforcement!

## Segment 1: 3-Zone Zero-Trust Architecture
- Highlight `WAN-Client` (`10.250.10.10`), `Edge-FRR` (default-DROP `iptables-nft` ACL), `OAuth2-Proxy-GW` (`172.16.250.10:4180`), and `Internal-App-IdP` (`10.250.30.10` hosting RS256 OIDC IdP `:5556` + `Internal-Admin-App` `:8080`).

## Segment 2: Config Deep Dive
- Inspect `configs/edge-frr-zt-acl.sh` (`wan_bypass_drop` blocking direct WAN→Internal `:8080`)
- Inspect `configs/oauth2-proxy.cfg` (`provider = "oidc"`, `skip_jwt_bearer_tokens = true`, `email_domains = ["corp.example"]`, `pass_user_headers = true`)
- Inspect `configs/oidc_idp.py` & `configs/internal_admin_app.py`.

## Segment 3: Live 6-Check Verification
```bash
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py | tee captures/verify-output.txt
```
- Highlight every security boundary:
  1. Direct WAN bypass dropped by `Edge-FRR` (`wan_bypass_drop`)
  2. Unauthenticated WAN request blocked fail-closed by OAuth2-Proxy
  3. Forged RS256 JWT AND valid `attacker@evil.example` JWT both rejected
  4. Valid `alice@corp.example` RS256 JWT verified via live JWKS, proxied to `:8080` with `X-Forwarded-Email`, returning `200 OK`!
  5. Wire-level DMZ PCAP + OAuth2-Proxy identity audit logs exported to `captures/`.

## Outro & Viewer Resources
- **Narration cue:**
  > That's 6 out of 6 live Zero-Trust checks verified end-to-end in GNS3! Be sure to explore our complete Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for more hands-on labs and engineering guides. Thanks for watching!
