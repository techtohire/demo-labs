# Recording Walkthrough — Telegraf SecOps Syslog, Webhook & Secret Redaction Lab

## Intro CTA (Required at Beginning)
> Welcome to Network Technician! Before we build and verify our air-gapped Telegraf SecOps telemetry and in-flight secret redaction pipeline live in GNS3, be sure to check out our structured hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and career resources.

## Walkthrough Segments
1. **Topology & Segmentation (`gns3/topology.png`):** Walk through `Prod-Sensor` (`10.61.10.10`), `Edge-FRR-FW`, `SOC-Telegraf` (`172.16.61.10`), and untrusted `WAN-Spoofer` (`10.61.30.10`). Highlight default `FORWARD DROP` blocking WAN log poisoning and metrics exfiltration.
2. **Config Deep Dive (`configs/telegraf.conf` & `configs/edge-firewall.sh`):** Show `[[inputs.http_listener_v2]]` (`:8080/secops`), `[[inputs.syslog]]` (`tcp://:6514`), `[[processors.regex]]` scrubbing `sk-live-*` → `[REDACTED_SECRET]`, `[[outputs.file]]`, and `[[outputs.prometheus_client]]` (`:9273`).
3. **Automated Lab Build (`scripts/build_gns3_lab.py` & `scripts/setup_lab.py`):** Run both scripts, showing automatic `Telegraf 1.40.2` provisioning and OOB interface teardown for a clean air-gap.
4. **Live 6-Check Verification (`scripts/verify.py`):**
   - Demonstrate `WAN-Spoofer` blocked on `:8080` and `:9273`.
   - Post `ssh_bruteforce` JSON alert (`HTTP 204`) and show `soc_tier="secops-prod"` enrichment.
   - Send leaked `sk-live-SUPERSECRET60` and prove `0` raw occurrences exist in `captures/secops-clean.jsonl`.
   - Stream RFC 5424 TCP `:6514` syslog with a leaked token and prove structured parsing + redaction.
   - Scrape `http://172.16.61.10:9273/metrics` and inspect `captures/telegraf-secops.pcap`.

## Outro CTA (Required at End)
> Everything from this verified 6/6 GNS3 lab is ready for you to replicate today. Before you go, check out our hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for technical blueprints and career resources. Thanks for watching!
