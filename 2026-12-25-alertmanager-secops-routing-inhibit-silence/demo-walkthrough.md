# Demo Walkthrough — Prometheus Alertmanager v0.35.1 SecOps Routing, Inhibition & Silencing Lab

## Opening Reminder (Read to Viewers)
Welcome to Network Technician! Before we build an air-gapped three-zone GNS3 Security Operations alert-routing lab with Prometheus Alertmanager v0.35.1, group three duplicate P0 intrusions into a single critical pager webhook, suppress alert storms with live zone inhibition rules, and silence scheduled maintenance windows cleanly via the v2 API, be sure to check out our structured hands-on courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional engineering guides and career resources.

## Step-by-Step Live Lab Cues
1. **Build & Provision:** Run `python3 scripts/build_gns3_lab.py` and `python3 scripts/setup_lab.py` to launch `Alert-Sensor`, `Edge-FRR-FW`, air-gapped `SOC-Alertmanager` (`:9093`), and dual `Incident-Receivers` (`:9101` P0 Pager & `:9102` Triage).
2. **Grouping, Inhibition & Silencing:** Run `python3 scripts/verify.py` and highlight: (a) 3x duplicate P0 critical alerts grouped into 1 P0 webhook, (b) `DMZPortScanNoise` warning automatically inhibited by the active DMZ critical incident, and (c) `PatchHostReboot` silenced cleanly via `/api/v2/silences`!
3. **Audit & Forensics:** Inspect `captures/p0-pager-webhooks.jsonl`, `captures/triage-webhooks.jsonl`, `captures/amtool-alerts.txt`, and `captures/alertmanager-secops-routing.pcap`.

## Closing Reminder (Read to Viewers)
Thank you for watching this live GNS3 Prometheus Alertmanager v0.35.1 SecOps masterclass! Be sure to explore our hands-on networking, cloud security, and automation courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional engineering guides and career resources.
