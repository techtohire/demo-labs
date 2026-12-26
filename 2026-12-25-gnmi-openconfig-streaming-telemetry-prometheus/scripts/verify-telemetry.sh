#!/usr/bin/env bash
# 4-Layer gNMI, OpenConfig, Telegraf & Prometheus Verification Script
set -euo pipefail

TARGET="${TARGET:-10.60.1.11:6030}"
CA_PATH="${CA_PATH:-/etc/telegraf/certs/ca.pem}"
PROM_URL="${PROM_URL:-http://10.60.0.30:9090}"

echo "=== [1/4] gNMI Capabilities & Supported OpenConfig Models ==="
gnmic -a "$TARGET" -u "${GNMI_USER:-telemetry}" -p "${GNMI_PASS:-changeme}" \
  --tls-ca "$CA_PATH" capabilities || true

echo "=== [2/4] One-Shot OpenConfig Interface Counters Subscription ==="
gnmic -a "$TARGET" -u "${GNMI_USER:-telemetry}" -p "${GNMI_PASS:-changeme}" \
  --tls-ca "$CA_PATH" subscribe --mode once \
  --path /interfaces/interface/state/counters || true

echo "=== [3/4] Telegraf Dry-Run Parse & Label Inspection ==="
telegraf --config "$(dirname "$0")/telegraf/telegraf.conf" --test --test-wait 15 || true

echo "=== [4/4] Prometheus Alert Syntax & Top-10 Cardinality Audit ==="
command -v promtool >/dev/null && promtool check rules "$(dirname "$0")/prometheus/network_alerts.yml" || true
curl -sS "${PROM_URL}/api/v1/status/tsdb" | jq '.data.seriesCountByMetricName[:10]' || true
