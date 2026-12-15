#!/usr/bin/env bash
set -euo pipefail

# Step 2: Fetch standard RFC MIBs, generate snmp_exporter/snmp.yml with prom/snmp-generator, and validate all configs.
cd "$(dirname "${BASH_SOURCE[0]}")/.."

show_run() {
  printf '\n$ %s\n' "$*"
  "$@"
}

show_run cat generator/generator.yml
show_run ./generator/fetch-mibs.sh
show_run ls -la generator/mibs
show_run mkdir -p snmp_exporter

printf '\n$ LOCAL_UID=$(id -u) LOCAL_GID=$(id -g) docker compose --profile tools run --rm -T snmp-generator\n'
LOCAL_UID="$(id -u)" LOCAL_GID="$(id -g)" docker compose --profile tools run --rm -T snmp-generator

show_run wc -l snmp_exporter/snmp.yml
show_run head -n 45 snmp_exporter/snmp.yml

show_run docker run --rm \
  -v "${PWD}/snmp_exporter/snmp.yml:/etc/snmp_exporter/snmp.yml:ro" \
  prom/snmp-exporter:v0.31.0 \
  --config.file=/etc/snmp_exporter/snmp.yml --dry-run

show_run docker run --rm --entrypoint promtool \
  -v "${PWD}/prometheus:/etc/prometheus:ro" \
  prom/prometheus:v3.17.0 \
  check config /etc/prometheus/prometheus.yml

show_run docker run --rm --entrypoint promtool \
  -v "${PWD}/prometheus:/etc/prometheus:ro" \
  prom/prometheus:v3.17.0 \
  check rules /etc/prometheus/rules/network-alerts.yml

show_run docker run --rm --entrypoint amtool \
  -v "${PWD}/alertmanager:/etc/alertmanager:ro" \
  prom/alertmanager:v0.35.1 \
  check-config /etc/alertmanager/alertmanager.yml
