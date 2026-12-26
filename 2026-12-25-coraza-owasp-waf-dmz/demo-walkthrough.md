# Recording Walkthrough: OWASP Coraza Layer 7 WAF & CRS v4 Routed DMZ Protection Lab

## Intro CTA (Required at Beginning)
> Welcome to Network Technician! In this comprehensive hands-on Network Security masterclass, we are deploying OWASP Coraza WAF with the full OWASP Core Rule Set v4 inside a live FRR eBGP routed GNS3 perimeter, backed by an anti-bypass Linux nftables firewall. Before we launch five real OWASP Top 10 attacks and prove zero malicious payloads reach our backend API, be sure to check out our structured hands-on courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional guides and career resources.

## Key Demo Sequence
1. Explain the 5-node eBGP routed topology (`gns3/topology.svg`) and why Layer 3/4 anti-bypass `nftables` is mandatory in front of every Layer 7 WAF.
2. Walk through `configs/Caddyfile` (`order coraza_waf first`, `load_owasp_crs`, `SecRuleEngine On`, JSON audit logging) and `configs/WAF-GW-nftables.sh`.
3. Run `python3 scripts/verify.py`:
   - Confirm FRR eBGP `AS 65090` ↔ `AS 65091` Established & Caddy `http.handlers.waf` listening on `:80`.
   - Prove direct `WAN-Client -> App-Backend:8080` bypass is dropped by `nftables` (`packets 9 bytes 540`).
   - Show legitimate `/api/health` and `/api/search?q=network+security` returning `HTTP 200 OK`.
   - Fire 5 OWASP Top 10 attacks (SQLi, XSS, Path Traversal/LFI, OS Command Injection, Log4Shell JNDI) — all 5 blocked with `HTTP 403 Forbidden`.
   - Inspect dual-side proof: `App-Backend /api/stats` confirms `total_hits: 2` (ZERO attacks reached backend!) and `captures/coraza-audit.jsonl` logs 15 unique OWASP CRS v4.31.0 Rule IDs (`930100`, `932160`, `941100`, `942100`, `944150`, `949110`).
4. Review `captures/coraza-waf-blocks.pcap` and discuss Paranoia Levels (PL1–PL4), false-positive tuning, and production WAF scaling.

## Outro CTA (Required at End)
> Thank you for watching this complete Network Technician OWASP Coraza WAF masterclass! For structured hands-on courses in network security, firewalls, and cloud engineering, check out our Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional guides and career resources. Subscribe, hit the bell, and we will see you in the next live GNS3 masterclass!
