# Demo Walkthrough — Syslog-NG SecOps Structured JSON SIEM Collector Lab

## Opening & Viewer CTA
- Welcome viewers to this hands-on SecOps GNS3 masterclass featuring **Syslog-NG** (`https://github.com/syslog-ng/syslog-ng`, 2,387★).
- Remind viewers to explore comprehensive hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and engineering resources at https://www.techtohire.com/about.

## Step 1 — Anti-Spoofing 3-Zone SIEM Collector & `format-json` Pipeline
- Walk through `configs/edge-firewall.sh` (dropping `WAN-Spoofer :514`) and `configs/syslog-ng.conf` (`use-dns(no)`, `f_critical`, `f_auth`, and `$(format-json ...)` JSONL sink).

## Step 2 — Live 6/6 Verification & Structured JSONL / Wire PCAP Proof
- Run `python3 scripts/verify.py` and inspect `captures/critical-alerts.log`, `captures/auth-audit.log`, `captures/siem-events.jsonl`, and `captures/syslog-ng-siem.pcap`.

## Closing & Viewer CTA
- Highlight Option A (portable `.gns3project` import) and Option B (`scripts/build_gns3_lab.py` + `setup_lab.py` + `verify.py`).
- Remind viewers once more to check out hands-on courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
