# Demo Walkthrough: Traefik v3.8.3 Zero-Trust mTLS, IPAllowList & RateLimit Edge Gateway

## Intro & Course Resources
Welcome to this hands-on GNS3 network security walkthrough! Before we configure strict mutual TLS, subnet IPAllowList middleware, and burst rate limiting in Traefik v3.8.3, be sure to check out our structured Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and career resources.

## 1. Architecture & Anti-Bypass Design
- Highlight `gns3/topology.png`: `Corp-Client` (`10.70.10.10`), `Guest-Untrusted` (`10.70.30.10`), `Traefik-Edge-GW` (`:443` mTLS + `iptables-nft FORWARD DROP`), and protected `Backend-API` (`172.16.70.10:8080`).
- Walk through `configs/edge-firewall.sh` and `configs/traefik-dynamic.yml` (`RequireAndVerifyClientCert` + `ipAllowList` + `rateLimit` + `headers`).

## 2. Live Provisioning & 6-Test Verification
```bash
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```
- Highlight all 6 passing tests: anti-bypass L3 drop, mTLS handshake rejection, `403` IPAllowList denial even with a stolen/valid cert on Guest, `200 OK` + hardened headers on Corp, `429` burst rate limiting, and encrypted `:443` wire PCAP (`cleartext_leak=False`).

## Outro & Next Steps
You now have a complete, repeatable GNS3 blueprint for layering mutual TLS, IPAllowList, rate limiting, and security headers in Traefik v3.8.3. Check out our full Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for more hands-on labs.
