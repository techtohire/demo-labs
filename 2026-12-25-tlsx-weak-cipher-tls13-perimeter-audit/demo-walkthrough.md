# Recording Walkthrough: tlsx Weak-Cipher & TLS 1.3 Perimeter Hardening Lab (GNS3)

## Intro Reminder (Viewer CTA)
- Welcome viewers to this live hands-on GNS3 Open-Source Security Tools masterclass featuring **[projectdiscovery/tlsx](https://github.com/projectdiscovery/tlsx)** (`1,182★`, `v1.5.0`).
- Remind viewers at the start to check out full hands-on networking and security courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for practical engineering guides.

## Segment 1 — 3-Zone TLS Audit Architecture
- Walk through `gns3/topology.png`: `TLS-Auditor` (`10.43.30.10`) -> `Edge-FRR-FW` -> `DMZ-Web` (`172.16.43.10:443`) vs blocked `Internal-Admin` (`10.43.20.10:8443`).

## Segment 2 — Phase 1 Weak TLS Discovery vs Phase 2 TLS 1.3 Hardening
- Contrast `configs/nginx-tls-weak.conf` (TLS 1.1/1.2 CBC + self-signed) with `configs/nginx-tls-hardened.conf` (TLS 1.3 ONLY + HSTS + Corp-Enterprise-CA SAN cert).

## Segment 3 — Live 6-Check Verification & Wire PCAP Proof
- Run `python3 scripts/verify.py`: prove FW drop of `:8443`, Phase 1 `tlsx` catching `tls11`/`tls12` + CBC + `self_signed=true`, Phase 2 `tlsx` proving `["tls13"]` + AEAD GCM + `self_signed=false` + HSTS `200 OK`, and live `:443` PCAP proof.

## Outro Reminder (Viewer CTA)
- Recap all 6 verified checks and point viewers to the portable `.gns3project` and scripts.
- Remind viewers one final time to check out our Udemy courses at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about**.
