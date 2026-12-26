#!/usr/bin/env bash
# 4-Layer Prometheus, Alertmanager & Grafana Live-Alerting Verification Playbook
set -euo pipefail

echo "=== Running Offline Config Audit & Alertmanager Inhibition Simulator ==="
python3 "$(dirname "$0")/alert_pipeline_simulator.py" --self-test

cat <<'EOF'

=== Live 4-Layer Prometheus + Alertmanager + Grafana CLI Verification ===
# Layer 1: Validate Prometheus Config & PromQL Alerting Rules Syntax Before Reload
promtool check config scripts/prometheus/prometheus.yml
promtool check rules  scripts/prometheus/cloudprober-alerts.yml

# Layer 2: Verify Cloudprober Target Scrape Health (`up == 1`) & Raw Probe Counters
curl -s http://10.89.10.10:9313/metrics | grep -E '^(total|success|latency)\{probe='
curl -s 'http://localhost:9090/api/v1/query?query=up{job="cloudprober"}' | jq .

# Layer 3: Watch Live Prometheus Alert State Transitions (Inactive -> Pending -> Firing)
curl -s http://localhost:9090/api/v1/alerts | jq '.data.alerts[] | {alert: .labels.alertname, dst: .labels.dst, state: .state}'

# Layer 4: Inspect Alertmanager Active, Inhibited & Resolved Alerts via `amtool`
amtool --alertmanager.url=http://localhost:9093 alert query --inhibited
amtool --alertmanager.url=http://localhost:9093 config routes show
EOF
