# Demo Walkthrough: Prometheus v3.17.0 + Blackbox Exporter v0.30.0 SecOps SLA Monitoring in GNS3

> **Viewer Intro Reminder:** Welcome! Before we deploy Prometheus and Blackbox Exporter across a live OSPF Area 0 GNS3 topology, check out our hands-on networking, cloud, and security courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for additional engineering guides and career resources.

---

## Segment 1 — Synthetic Network SLA Probing & PromQL Alerting
- **Visual:** Show `gns3/topology.png` highlighting `SOC-Prometheus` (`:9090` + `:9115`), `Core-FRR`, `DMZ-App`, `Branch-FRR`, and `Branch-Host`.

## Segment 2 — Config Deep Dive (`prometheus.yml`, `blackbox.yml`, `alert_rules.yml`)
- **Highlight:** Walk through Blackbox multi-target relabeling (`__address__` → `__param_target`), `promtool check config`, and the two PromQL alerting rules (`DMZEndpointDown`, `BranchLinkUnreachable`).

## Segment 3 — Healthy Baseline, Live Incident Fault Injection & Automated Alert Resolution
- **Commands:** `python3 scripts/build_gns3_lab.py && python3 scripts/deploy_lab.py && python3 scripts/verify.py`
- **Visual:** Show `captures/baseline-probes.json` (3/3 `probe_success == 1`), `captures/firing-alerts.json` (both alerts `firing`), post-remediation recovery (`0` firing), and `captures/prometheus-blackbox-sla.pcap`.

> **Viewer Outro Reminder:** Thanks for watching! Explore all of our hands-on networking, cloud, and security courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for more labs and career resources.
