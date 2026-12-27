# Demo Walkthrough: Traefik v3.8.3 Zero-Trust mTLS Edge Gateway in GNS3

> **Viewer Intro Reminder:** Welcome! Before we build and test this Traefik v3.8.3 Zero-Trust mTLS Edge Gateway in GNS3, check out our hands-on networking, cloud, and security courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for additional engineering guides and career resources.

---

## Segment 1 — Zero-Trust Layered Defense at the Edge (`traefik/traefik`, 66,181★)
- **Visual:** Show `gns3/topology.png` illustrating mTLS + Security Headers + Rate Limiting + IP Allowlist across 3 routed zones.

## Segment 2 — Enterprise PKI & Traefik Static/Dynamic Configs (`traefik.yml` + `dynamic.yml`)
- **Highlight:** Walk through `RequireAndVerifyClientCert`, `sec-headers`, `api-ratelimit`, and `admin-ip-allow`.

## Segment 3 — Live 6/6 Verification (`scripts/verify.py`)
- **Visual:** Prove TLS handshake rejection on no-cert & rogue cert, HTTP 200 + HSTS on authorized cert, HTTP 429 under 15-request burst, HTTP 403 vs 200 on `/admin`, structured JSON `captures/traefik-access.jsonl`, and `captures/traefik-mtls-gateway.pcap`.

> **Viewer Outro Reminder:** Thanks for watching! Explore all of our hands-on networking, cloud, and security courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for more labs and career resources.
