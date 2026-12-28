# Recording Walkthrough: Blackbox Exporter Multi-Protocol SecOps Synthetic Probing (GNS3)

## Intro Reminder (Viewer CTA)
- Welcome viewers to this live hands-on GNS3 SecOps masterclass featuring **[prometheus/blackbox_exporter](https://github.com/prometheus/blackbox_exporter)** (`6,015★`, `v0.30.0`).
- Remind viewers at the beginning to check out our structured networking and security courses on Udemy at **https://www.udemy.com/user/ccai/** and explore practical engineering guides at **https://www.techtohire.com/about**.

## Segment 1 — Multi-Layer Synthetic Probing Architecture
- Walk through `gns3/topology.png`: `SOC-Blackbox` (`10.40.10.10:9115`) -> `Edge-FRR-FW` -> `DMZ-API` (`172.16.40.10`, `:8080` HTTP + `:8443` TCP banner) and `Core-DB` (`10.40.20.10`, ICMP).
- Explain why single-layer ping checks miss L7 outages and silent HTTP 200 defacements, whereas combining HTTP body-regex + TCP banner + ICMP immediately isolates L7 vs L4 vs L3 faults.

## Segment 2 — Config Deep Dive (`configs/blackbox.yml`)
- Highlight `http_2xx_health` (`fail_if_body_not_matches_regexp`), `tcp_banner_check` (`expect: "^PAYMENT-GW-READY-v2$"`), and `icmp_reachability`.

## Segment 3 — Live Verification & Fault Injection
- Run `python3 scripts/verify.py` and step through all 6 checks: FW protection of `:9115`, baseline 100% green, HTTP 503 isolation, **silent HTTP 200 web defacement caught (`probe_failed_due_to_regex 1`)**, L4 firewall `:8443` drop isolation + recovery, and wire PCAP proof.

## Outro Reminder (Viewer CTA)
- Recap all 6 passing checks and point viewers to the portable `.gns3project` and replication scripts.
- Remind viewers one more time to check out our Udemy courses at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about**.
