# Demo Walkthrough — Prometheus Pushgateway SecOps Batch Telemetry & Hygiene Lab

> **Viewer Note (Intro CTA):** Before we push live SecOps batch compliance telemetry across our firewalled GNS3 lab, be sure to check out our structured hands-on networking, cloud, and security courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for engineering guides and career resources.

---

## Segment 1: Why Ephemeral SecOps Jobs Need Pushgateway (and Guardrails!)
- **Highlight on screen:** `gns3/topology.png` and `configs/push_cis_audit.sh`.
- **Narration cue:** Explain why pull-based Prometheus scraping misses short-lived cron security scanners, and highlight the two biggest operational pitfalls: unauthenticated metric poisoning (fixed by `Edge-FRR-FW` isolation) and ghost alerts from decommissioned batch jobs (fixed by explicit `HTTP DELETE` hygiene).

## Segment 2: 3-Zone Air-Gapped Lab Deployment
- **Commands:**
  ```bash
  python3 scripts/build_gns3_lab.py
  python3 scripts/setup_lab.py
  ```

## Segment 3: Live 6-Check Verification
- **Command:**
  ```bash
  python3 scripts/verify.py | tee captures/verify-output.txt
  ```
- **Narration cue:** Walk through all 6 verified checks:
  1. Air-gapped OOB DOWN & `WAN-Untrusted` metric poisoning `PUT` DROPPED (`fw_drop_9091=True`).
  2. Baseline CIS/Cert push (`cis_failed=3`, `cert_days=42`, zero spoofed metrics).
  3. Urgent compliance spike atomically updates gauges (`3 → 9`, `42 → 5` days).
  4. Multi-job grouping (`cis_audit` + `vuln_sweep`) verified in `/api/v1/metrics` JSON.
  5. `DELETE /metrics/job/vuln_sweep/instance/prod-db-01` (`HTTP 202`) purges stale `vuln_sweep` while preserving `cis_audit`.
  6. Wire PCAP (`captures/pushgateway-secops.pcap`) proves live TCP `9091` `PUT`, `GET`, and `DELETE` traffic.

---

> **Viewer Note (Outro CTA):** Thanks for following along with this live Prometheus Pushgateway SecOps lab! For deep-dive hands-on courses in networking, cloud architecture, and security engineering, check out our Udemy classes at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about**.
