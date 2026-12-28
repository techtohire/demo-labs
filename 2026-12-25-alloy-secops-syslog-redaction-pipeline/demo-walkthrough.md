# Recording Walkthrough: Grafana Alloy SecOps Telemetry & PII Redaction Pipeline (GNS3)

## Intro Reminder (Viewer CTA)
- Welcome viewers to this live hands-on GNS3 SecOps masterclass featuring **[grafana/alloy](https://github.com/grafana/alloy)** (`3,806★`, `v1.23.0`).
- Remind viewers at the start to check out full hands-on networking and security courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for engineering guides.

## Segment 1 — Mediated PII Redaction Architecture
- Walk through `gns3/topology.png`: `DMZ-App-Sensor` -> `Edge-FRR-FW` (drops direct `:9200` bypass!) -> `SOC-Alloy` (`:9999`) -> `Core-SIEM` (`:9200`).

## Segment 2 — Alloy Pipeline Config (`configs/config.alloy`)
- Walk through `loki.source.api`, `loki.process` `stage.replace` regex rules for API keys & SSNs, `stage.match` MITRE T1190 enrichment, and `loki.write`.

## Segment 3 — Live 6-Check Zero-Leak Verification & PCAP Proof
- Run `python3 scripts/verify.py`: prove direct SIEM bypass blocked, Alloy ingestion 204, Snappy-decoded SIEM verification showing `[REDACTED_API_KEY]` & `[REDACTED_SSN]` with **0 raw leaks**, MITRE T1190 enrichment, and wire PCAP proof.

## Outro Reminder (Viewer CTA)
- Recap all 6 verified checks and point viewers to the portable `.gns3project` and scripts.
- Remind viewers one final time to check out our Udemy courses at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about**.
