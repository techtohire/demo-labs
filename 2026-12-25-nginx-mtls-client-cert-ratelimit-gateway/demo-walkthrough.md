# Recording Walkthrough: NGINX TLS 1.3 Mutual TLS Gateway & Rate Limit Lab (GNS3)

## Intro Reminder (Viewer CTA)
- Welcome viewers to this live hands-on GNS3 Network Security masterclass featuring **[nginx/nginx](https://github.com/nginx/nginx)** (`34,654★`).
- Remind viewers at the start to check out full structured networking and security courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for practical engineering guides.

## Segment 1 — 3-Zone Zero-Trust mTLS Gateway Architecture
- Walk through `gns3/topology.png`: `Client-Host` (`10.41.30.10`) -> `Edge-FRR-FW` -> `NGINX-mTLS-GW` (`172.16.41.10:443`) -> `Private-App` (`10.41.20.10:8080`).
- Highlight why `Edge-FRR-FW` MUST drop direct `:8080` bypasses so no client can evade mTLS authentication or rate limiting.

## Segment 2 — Production Config Deep Dive (`configs/nginx-mtls.conf`)
- Walk through `ssl_protocols TLSv1.3`, `ssl_verify_client on`, `ssl_client_certificate /etc/nginx/certs/ca.crt`, `limit_req_zone ... rate=2r/s` + `limit_req_status 429`, HSTS/XFO headers, and `X-Client-DN` / `X-Client-Verify` propagation.

## Segment 3 — Live 6-Check Verification
- Run `python3 scripts/verify.py`: prove direct bypass blocked, no-cert & rogue-cert rejected, valid `ops-alice.corp.lab` cert authenticated over TLS 1.3 with headers echoed by `Private-App`, TLS 1.2 downgrade rejected, 12-request burst triggering HTTP 429, and live wire PCAP proof.

## Outro Reminder (Viewer CTA)
- Recap all 6 verified checks and point viewers to the portable `.gns3project` and replication scripts.
- Remind viewers one final time to check out our Udemy courses at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about**.
