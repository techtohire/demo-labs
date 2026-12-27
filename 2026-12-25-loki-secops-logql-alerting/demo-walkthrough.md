# Demo Walkthrough — Grafana Loki v3.7.11 SecOps LogQL & Ruler Alerting

## Opening CTA
Welcome to Network Technician! Before we ingest live routed JSON security telemetry into Grafana Loki v3.7.11 and fire MITRE-mapped LogQL Ruler alerts automatically inside GNS3, check out our hands-on courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional engineering guides and career resources.

## Walkthrough Highlights
1. Present 4-node 3-zone routed topology (`gns3/topology.png`).
2. Explain `loki-config.yml` (TSDB v13, local Ruler evaluating every 5s) and `secops-alerts.yml` (`AuthBruteForceSpike` T1110 + `SQLiProbeBurst` T1190).
3. Replay live brute-force + SQLi attacks from `WAN-Attacker`, run LogQL JSON aggregations, verify BOTH alerts firing at `/prometheus/api/v1/alerts`, and inspect wire PCAP.

## Closing CTA
Replicate this complete SecOps lab using `gns3/loki-secops-logql-alerting.gns3project` or `scripts/build_gns3_lab.py`. Explore our Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about!
