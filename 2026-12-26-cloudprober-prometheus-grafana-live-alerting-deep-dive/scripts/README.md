# Cloudprober + Prometheus + Alertmanager + Grafana Live Alerting Lab

Companion alerting & visualization stack built directly on top of the **Cloudprober v0.14.7 Multi-Zone Active Synthetic Network Monitoring** topology (`NetMon-Cloudprober` `10.89.10.10:9313`, `Edge-FRR-FW`, `App-Service-A` `172.16.89.10:8080`, `App-Service-B` `172.16.89.20:8080`, `WAN-Scanner` `10.89.30.10`).

## Included Files
- `prometheus/prometheus.yml` — Fast `5s` scrape & evaluation config pointing at `10.89.10.10:9313/metrics` and Alertmanager (`:9093`).
- `prometheus/cloudprober-alerts.yml` — 5 PromQL alerting rules isolating L4 TCP crashes (`CloudproberTargetTcpDown`), L7 HTTP hung workers (`CloudproberTargetHttpDown`), latency spikes, dead Cloudprober scrapers, and `Edge-FRR-FW` WAN scan drops.
- `alertmanager/alertmanager.yml` — Routing tree (`PagerDuty` / `Slack` / `SecOps`), root-cause `inhibit_rules` (L4 TCP down inhibits L7 HTTP down on the same `dst`), and `send_resolved: true` auto-recovery notifications.
- `grafana/dashboards/cloudprober-live-alerting.json` — Ready-to-import Grafana dashboard showing live availability Stat cards, Outage & Recovery timeline with red/green Alert Annotations, and active Alert List panel.
- `docker-compose.yml` — Local Prometheus + Alertmanager + Grafana stack.
- `alert_pipeline_simulator.py` & `triage-alerting.sh` — Offline config auditor, Alertmanager inhibition simulator (`5/5` self-tests), and 4-layer CLI playbook.

## Quick Verification (Runs Offline)
```bash
bash scripts/triage-alerting.sh
```
